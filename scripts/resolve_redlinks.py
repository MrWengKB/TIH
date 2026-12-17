#!/usr/bin/env python3
"""Find where the red links of the raw day pages should point.

A red link (a link to a page that does not exist, flagged "missing" in
data/raw/<lang>/*.json) is never in the langlinks tables, so it needs its own
lookup. For every red title this asks the Wikipedia API:

  1. Does the page exist by now (created after the fetch)? Then use it.
  2. Else, if the zh "interlanguage link" template named a foreign article
     (en, ja, de ...), does that article exist, and what are its en / zh
     counterparts (its langlinks)?

    python3 scripts/resolve_redlinks.py        # writes data/raw/langlinks/red.json

Output: {"zh": {red title: {"zh": zh article|null, "en": en article|null}}, "en": {...}}
build_days.py links a red title to the reader's language when that article
exists, else to the other language, else renders plain text.
"""
import glob
import json
import os
import sys
import subprocess
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
OUT = os.path.join(RAW, "langlinks", "red.json")
UA = "TIHDataFetcher/0.1 (https://github.com/mrwengkb/TIH)"
CATS = ("events", "births", "deaths", "holidays")


def api(lang, params):
    params = dict(params, action="query", format="json", formatversion="2", maxlag="5")
    host = {"nan": "zh-min-nan", "yue": "zh-yue"}.get(lang, lang)
    url = f"https://{host}.wikipedia.org/w/api.php"
    data = urllib.parse.urlencode(params).encode()
    for k in range(8):
        try:
            # curl, not urllib: the python.org build on macOS ships without CA certs
            r = subprocess.run(["curl", "-sS", "-f", "--max-time", "60", "-A", UA, "--data-binary", "@-", url],
                               input=data, capture_output=True, check=True)
            d = json.loads(r.stdout)
            if d.get("error", {}).get("code") == "maxlag":
                raise RuntimeError("maxlag")
            return d
        except Exception as e:  # noqa: BLE001
            wait = 2 ** k
            print(f"   {lang} api retry in {wait}s: {e}", file=sys.stderr)
            time.sleep(wait)
    raise SystemExit("API keeps failing")


def lookup(lang, titles):
    """title -> {"page": existing title|None, "en": .., "zh": ..} (langlinks of the page)."""
    res = {}
    titles = sorted(set(titles))
    for i in range(0, len(titles), 50):
        chunk = titles[i:i + 50]
        p = {"titles": "|".join(chunk), "redirects": "1", "prop": "langlinks", "lllimit": "max"}
        if lang == "zh":
            p["converttitles"] = "1"
        d = api(lang, p)
        q = d.get("query", {})
        step = {}
        for key in ("normalized", "converted", "redirects"):
            for x in q.get(key, []):
                step[x["from"]] = x["to"]
        pages = {pg["title"]: pg for pg in q.get("pages", [])}
        for t in chunk:
            cur, seen = t, set()
            while cur in step and cur not in seen:
                seen.add(cur); cur = step[cur]
            pg = pages.get(cur)
            if not pg or pg.get("missing") or pg.get("invalid") or pg.get("ns", 0) != 0:
                res[t] = {"page": None}
                continue
            ll = {x["lang"]: x["title"] for x in pg.get("langlinks", [])}
            res[t] = {"page": pg["title"], "en": ll.get("en"), "zh": ll.get("zh")}
            res[t][lang] = pg["title"]
        time.sleep(0.5)
    return res


def red_links():
    """{lang: {title: set of (foreign lang, foreign title)}}"""
    red = {"en": {}, "zh": {}}

    def walk(items):
        for it in items:
            for l in it.get("links", []):
                if l.get("missing") and l["lang"] in red:
                    s = red[l["lang"]].setdefault(l["title"], set())
                    f = l.get("foreign") or {}
                    if f.get("lang") and f.get("title"):
                        s.add((f["lang"], f["title"]))
            walk(it.get("children", []))

    for lang in ("en", "zh"):
        for p in sorted(glob.glob(os.path.join(RAW, lang, "*.json"))):
            d = json.load(open(p, encoding="utf-8"))
            for cat in CATS:
                walk(d.get(cat, []))
    return red


def main():
    red = red_links()
    print({k: len(v) for k, v in red.items()}, file=sys.stderr)
    out = {"en": {}, "zh": {}}
    for lang, titles in red.items():
        if not titles:
            continue
        now = lookup(lang, titles)                      # 1. exists by now?
        foreign = {}
        for t, fs in titles.items():
            if now[t]["page"]:
                continue
            for fl, ft in sorted(fs):
                foreign.setdefault(fl, set()).add(ft)
        found = {fl: lookup(fl, fts) for fl, fts in foreign.items()}   # 2. foreign article
        for t, fs in sorted(titles.items()):
            e = {"zh": None, "en": None}
            if now[t]["page"]:
                e.update({"zh": now[t].get("zh"), "en": now[t].get("en")})
                e["now"] = True
            else:
                # prefer the en/zh foreign article, then others
                for fl, ft in sorted(fs, key=lambda x: (x[0] not in ("en", "zh"), x)):
                    r = found[fl].get(ft, {})
                    if not r.get("page"):
                        continue
                    for k in ("en", "zh"):
                        e[k] = e[k] or r.get(k)
            out[lang][t] = e
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0, sort_keys=True)
        f.write("\n")
    for lang, tab in out.items():
        n = len(tab)
        print(f"{lang}: {n} red titles, now exist {sum(1 for v in tab.values() if v.get('now'))}, "
              f"zh article {sum(1 for v in tab.values() if v['zh'])}, "
              f"en article {sum(1 for v in tab.values() if v['en'])}, "
              f"neither {sum(1 for v in tab.values() if not v['zh'] and not v['en'])}", file=sys.stderr)


if __name__ == "__main__":
    main()
