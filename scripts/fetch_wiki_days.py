#!/usr/bin/env python3
"""Fetch English and Chinese Wikipedia date pages ("December 1" / "12月1日")
and split them into four categories: events, births, deaths, holidays.

Each list item keeps its Wikipedia links. For every linked article we also
look up whether the other-language Wikipedia has a page for it (langlinks),
which step 2 (bilingual merge) uses to pick the right link.

Usage:
    python3 scripts/fetch_wiki_days.py 12          # one month
    python3 scripts/fetch_wiki_days.py 12 1 3      # Dec 1..3 only
    python3 scripts/fetch_wiki_days.py 12 --api-langlinks   # also query langlinks via API

Cross-language links are normally built from the SQL dumps afterwards
(scripts/build_langlinks.py), because the API rate-limits shared IPs.

Output:
    data/raw/en/MM-DD.json, data/raw/zh/MM-DD.json   parsed day pages
    data/raw/langlinks/en.json                       en title -> zh title / null
    data/raw/langlinks/zh.json                       zh title -> en title / null
Raw page HTML is cached in .cache/ (git-ignored) so re-parsing needs no network.
"""
import calendar
import json
import os
import re
import sys
import time
from urllib.parse import unquote, urlparse, parse_qs

import requests
from bs4 import BeautifulSoup, NavigableString, Tag

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
CACHE = os.path.join(ROOT, ".cache")
UA = "TodayInHistoryDataFetcher/0.1 (https://github.com/mrwengkb/todayinhistory)"

SESSION = requests.Session()
SESSION.headers["User-Agent"] = UA

WIKI = {
    "en": {"host": "https://en.wikipedia.org", "page": "/wiki/", "other": "zh"},
    # /zh-cn/ gives Simplified Chinese (mainland variant) rendering
    "zh": {"host": "https://zh.wikipedia.org", "page": "/zh-cn/", "other": "en"},
}

# Section heading -> category (matched by prefix / keyword)
SECTION_MAP = {
    "en": [("events", "events"), ("births", "births"), ("deaths", "deaths"),
           ("holidays", "holidays"), ("observances", "holidays")],
    "zh": [("大事", "events"), ("事件", "events"), ("出生", "births"), ("诞生", "births"),
           ("逝世", "deaths"), ("去世", "deaths"), ("节", "holidays"), ("纪念", "holidays"),
           ("习俗", "holidays")],
}


def page_title(lang, month, day):
    if lang == "en":
        return f"{calendar.month_name[month]}_{day}"
    return f"{month}月{day}日"


def http_get(url, params=None, tries=8):
    delay = 5
    for _ in range(tries):
        try:
            r = SESSION.get(url, params=params, timeout=60)
        except requests.RequestException as e:
            print(f"  network error {e}; retry in {delay}s", file=sys.stderr)
            time.sleep(delay); delay = min(delay * 2, 300); continue
        if r.status_code == 200:
            return r
        if r.status_code in (429, 500, 502, 503, 504):
            wait = int(r.headers.get("Retry-After", delay) or delay)
            wait = max(wait, delay)
            print(f"  HTTP {r.status_code}; retry in {wait}s", file=sys.stderr)
            time.sleep(wait); delay = min(delay * 2, 300); continue
        r.raise_for_status()
    raise RuntimeError(f"giving up on {url}")


def fetch_html(lang, title):
    os.makedirs(os.path.join(CACHE, lang), exist_ok=True)
    path = os.path.join(CACHE, lang, title + ".html")
    if os.path.exists(path):
        return open(path, encoding="utf-8").read()
    w = WIKI[lang]
    html = http_get(w["host"] + w["page"] + title).text
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    time.sleep(1.5)
    return html


# ---------------------------------------------------------------- parsing

def link_title(lang, href):
    """Return (lang, title, missing) for a wiki link href, or None."""
    if not href:
        return None
    u = urlparse(href)
    host = u.netloc
    link_lang = lang
    if host:
        m = re.match(r"^(en|zh)\.wikipedia\.org$", host)
        if not m:
            return None
        link_lang = m.group(1)
    path = unquote(u.path)
    if path.startswith("/w/index.php"):
        q = parse_qs(u.query)
        if "title" not in q:
            return None
        return link_lang, q["title"][0].replace("_", " "), "redlink" in q
    m = re.match(r"^/(wiki|zh|zh-cn|zh-hans|zh-hant|zh-tw|zh-hk|zh-sg|zh-mo|zh-my)/(.+)$", path)
    if not m:
        return None
    title = m.group(2).replace("_", " ")
    if re.match(r"^(File|Category|Help|Wikipedia|Template|Special|Portal|Talk|"
                r"文件|File|Category|分类|Help|帮助|Wikipedia|维基百科|Template|模板|Special|特殊|Portal|主题):",
                title, re.I):
        return None
    if u.fragment:
        title = title + "#" + unquote(u.fragment)
    return link_lang, title, False


def clean(node):
    """Remove footnotes, edit links, hidden bits."""
    for sel in ["sup.reference", "sup.noprint", "span.mw-editsection", ".noprint:not(.ilh-comment)",
                "style", "link", "span.sortkey", ".mw-ref", "sup.Inline-Template"]:
        for x in node.select(sel):
            x.decompose()


def render(node, lang, links):
    """Convert an <li>'s inline content to minimal HTML: text, <a>, <i>, <b>.
    Each <a> carries data-lang / data-title; links are appended to `links`."""
    out = []
    for ch in node.children:
        if isinstance(ch, NavigableString):
            if ch.__class__.__name__ == "Comment":
                continue
            out.append(escape(str(ch)))
            continue
        if not isinstance(ch, Tag):
            continue
        if ch.name in ("ul", "ol", "dl"):
            continue  # nested lists handled by caller
        cls = ch.get("class") or []
        if "ilh-all" in cls:
            # zh "interlanguage link" template: local (red) link + (英语：Foreign)
            a = ch.select_one(".ilh-page a")
            text = a.get_text() if a else ch.get("data-orig-title", "")
            info = link_title(lang, a.get("href")) if a else None
            item = {
                "text": text,
                "lang": lang,
                "title": info[1] if info else ch.get("data-orig-title"),
                "missing": bool(info and info[2]),
                "foreign": {"lang": ch.get("data-lang-code"),
                            "title": (ch.get("data-foreign-title") or "").replace("_", " ")},
            }
            links.append(item)
            out.append(anchor(item))
            continue
        if ch.name == "a":
            info = link_title(lang, ch.get("href"))
            text = ch.get_text()
            if not info:
                out.append(escape(text))
                continue
            item = {"text": text, "lang": info[0], "title": info[1], "missing": info[2]}
            links.append(item)
            out.append(anchor(item))
            continue
        if ch.name in ("i", "b"):
            out.append(f"<{ch.name}>{render(ch, lang, links)}</{ch.name}>")
            continue
        if ch.name == "br":
            out.append(" ")
            continue
        out.append(render(ch, lang, links))
    return "".join(out)


def escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def anchor(item):
    t = item["title"].replace("&", "&amp;").replace('"', "&quot;")
    return f'<a data-lang="{item["lang"]}" data-title="{t}">{escape(item["text"])}</a>'


TAG_RE = re.compile(r"<[^>]+>")


def plain(html):
    return (TAG_RE.sub("", html).replace("&lt;", "<").replace("&gt;", ">")
            .replace("&quot;", '"').replace("&amp;", "&"))


YEAR_EN = re.compile(r"^\s*(?:\((?P<pre>baptised|baptized|bapt\.|b\.)\)\s*)?"
                     r"(?P<y>(?:c\.\s*)?\d{1,4}(?:\s*(?:BC|BCE|AD|CE))?|AD\s*\d{1,4})\s*[–—-]\s*")
YEAR_ZH = re.compile(r"^\s*(?P<y>(?:公元前|前)?\d{1,4}年)\s*(?:（(?P<post>[^）]*)）)?\s*[：:，,]\s*")


def year_number(label):
    if not label:
        return None
    n = int(re.search(r"\d+", label).group())
    if re.search(r"BC|BCE|前", label):
        n = -n
    return n


def split_year(lang, html):
    """Split leading year off an item's HTML. Returns (year_label, rest_html)."""
    txt = plain(html)
    rx = YEAR_EN if lang == "en" else YEAR_ZH
    m = rx.match(txt)
    if not m:
        return None, html, None
    label = m.group("y").strip()
    note = m.groupdict().get("pre") or m.groupdict().get("post")
    # remove the same prefix from the html: walk until we consumed len(m.group(0)) plain chars
    need = len(m.group(0))
    i = 0; consumed = 0
    while i < len(html) and consumed < need:
        if html[i] == "<":
            j = html.index(">", i)
            i = j + 1
            continue
        if html[i] == "&":
            j = html.index(";", i)
            i = j + 1
        else:
            i += 1
        consumed += 1
    rest = html[i:]
    # drop a dangling closing </a> left from a linked year
    rest = re.sub(r"^\s*</a>\s*", "", rest)
    rest = re.sub(r"^(\s*[–—\-：:]\s*)", "", rest)
    return label, rest.strip(), note


def parse_li(li, lang, category, inherited_year=None):
    links = []
    html = render(li, lang, links).strip()
    html = re.sub(r"\s+", " ", html)
    year = note = None
    if category != "holidays":
        year, html, note = split_year(lang, html)
        # the year link itself is not content
        if year:
            links = [l for l in links if plain(html).find(l["text"]) >= 0 or l["text"] not in year]
    item = {}
    if year or inherited_year:
        item["year"] = year or inherited_year
        item["year_num"] = year_number(item["year"])
    if note:
        item["year_note"] = note
    item["html"] = html
    item["text"] = plain(html)
    item["links"] = links
    kids = []
    for sub in li.find_all(["ul", "ol"], recursive=False):
        for sli in sub.find_all("li", recursive=False):
            kids.append(parse_li(sli, lang, category, item.get("year")))
    if kids:
        item["children"] = kids
    return item


def section_category(lang, heading):
    h = heading.lower()
    for key, cat in SECTION_MAP[lang]:
        if key in h:
            return cat
    return None


def walk(node):
    """Yield block children, descending into <section> wrappers (Parsoid output)."""
    for el in node.children:
        if not isinstance(el, Tag):
            continue
        if el.name == "section":
            yield from walk(el)
        else:
            yield el


def parse_page(lang, html):
    soup = BeautifulSoup(html, "lxml")
    content = soup.select_one("#mw-content-text > .mw-parser-output") or soup.select_one("#mw-content-text .mw-parser-output")
    clean(content)
    result = {"events": [], "births": [], "deaths": [], "holidays": []}
    cat = None
    sub = None
    for el in walk(content):
        cls = el.get("class") or []
        heading = None
        level = None
        if el.name == "div" and "mw-heading" in cls:
            h = el.find(re.compile(r"^h[2-6]$"))
            heading, level = h.get_text(" ", strip=True), int(h.name[1])
        elif re.match(r"^h[2-6]$", el.name or ""):
            heading, level = el.get_text(" ", strip=True), int(el.name[1])
        if heading is not None:
            if level == 2:
                cat = section_category(lang, heading)
                sub = None
            else:
                sub = heading
            continue
        if cat is None:
            continue
        lists = [el] if el.name in ("ul", "ol") else []
        if el.name == "div" and not lists:
            # multi-column wrappers (div-col) contain the real lists
            if any(c in cls for c in ("div-col", "columns", "multicol", "refbegin")) or not cls:
                lists = el.find_all(["ul", "ol"], recursive=False) or \
                    [u for u in el.find_all(["ul", "ol"]) if u.find_parent(["ul", "ol"]) is None]
        if el.name == "p" and cat == "holidays":
            # some zh pages describe holidays as paragraphs
            txt = el.get_text(strip=True)
            if txt:
                links = []
                h = re.sub(r"\s+", " ", render(el, lang, links).strip())
                result[cat].append({"html": h, "text": plain(h), "links": links, "group": sub})
        for ul in lists:
            for li in ul.find_all("li", recursive=False):
                it = parse_li(li, lang, cat)
                if not it["text"] and not it.get("children"):
                    continue
                if sub:
                    it["group"] = sub
                result[cat].append(it)
    return result


# ---------------------------------------------------------------- langlinks

def iter_links(items):
    for it in items:
        for l in it.get("links", []):
            yield l
        yield from iter_links(it.get("children", []))


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, obj, compact=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        if compact:
            json.dump(obj, f, ensure_ascii=False, indent=0, sort_keys=True)
        else:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")


def resolve_langlinks(lang, titles, table):
    """table: title -> {"to": other-lang title|None, "redirect": target|None, "missing": bool}"""
    w = WIKI[lang]
    other = w["other"]
    todo = sorted(t for t in titles if t not in table)
    print(f"[{lang}] langlinks: {len(todo)} new titles", file=sys.stderr)
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        params = {"action": "query", "format": "json", "formatversion": "2",
                  "prop": "langlinks", "lllang": other, "lllimit": "max",
                  "redirects": "1", "titles": "|".join(t.split("#")[0] for t in batch)}
        if lang == "zh":
            params["converttitles"] = "1"
        data = {}
        cont = {}
        while True:
            r = http_get(w["host"] + "/w/api.php", params={**params, **cont}).json()
            q = r.get("query", {})
            for k in ("normalized", "converted", "redirects"):
                for x in q.get(k, []):
                    data.setdefault("_map", {}).setdefault(k, {})[x["from"]] = x["to"]
            for p in q.get("pages", []):
                d = data.setdefault(p["title"], {"missing": "missing" in p or "invalid" in p, "to": None})
                for ll in p.get("langlinks", []):
                    d["to"] = ll["title"]
            if "continue" in r:
                cont = r["continue"]; continue
            break
        maps = data.pop("_map", {})
        for t in batch:
            base = t.split("#")[0]
            cur = base
            redirect = None
            for k in ("normalized", "converted", "redirects"):
                if cur in maps.get(k, {}):
                    nxt = maps[k][cur]
                    if k == "redirects":
                        redirect = nxt
                    cur = nxt
            info = data.get(cur, {"missing": True, "to": None})
            entry = {"to": info["to"], "missing": info["missing"]}
            if redirect:
                entry["redirect"] = redirect
            elif cur != base:
                entry["canonical"] = cur
            table[t] = entry
        time.sleep(1)
    return table


# ---------------------------------------------------------------- main

def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    skip_ll = "--api-langlinks" not in sys.argv
    month = int(args[0])
    first = int(args[1]) if len(args) > 1 else 1
    last = int(args[2]) if len(args) > 2 else calendar.monthrange(2024, month)[1]

    titles = {"en": set(), "zh": set()}
    for day in range(first, last + 1):
        key = f"{month:02d}-{day:02d}"
        for lang in ("en", "zh"):
            t = page_title(lang, month, day)
            print(f"{key} {lang} {t}", file=sys.stderr)
            parsed = parse_page(lang, fetch_html(lang, t))
            page_url = WIKI[lang]["host"] + "/wiki/" + t
            out = {"date": key, "lang": lang, "source": page_url,
                   "fetched": time.strftime("%Y-%m-%d"), **parsed}
            save_json(os.path.join(RAW, lang, key + ".json"), out)
            for cat in ("events", "births", "deaths", "holidays"):
                for l in iter_links(parsed[cat]):
                    if l["lang"] == lang and not l["missing"]:
                        titles[lang].add(l["title"])
            counts = {c: len(parsed[c]) for c in ("events", "births", "deaths", "holidays")}
            print(f"   {counts}", file=sys.stderr)

    if skip_ll:
        return
    for lang in ("en", "zh"):
        path = os.path.join(RAW, "langlinks", lang + ".json")
        table = load_json(path, {})
        try:
            resolve_langlinks(lang, titles[lang], table)
        finally:
            save_json(path, dict(sorted(table.items())))


if __name__ == "__main__":
    main()
