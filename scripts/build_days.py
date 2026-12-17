#!/usr/bin/env python3
"""Step 2: merge the en/zh raw day pages into bilingual day files.

English Wikipedia is the base; Chinese Wikipedia fills in what English lacks.
Items found in only one language are translated (translations are kept in
data/translations/MM-DD.json so the build is reproducible).

    python3 scripts/build_days.py prepare 12   # writes .cache/todo/12-DD.json (units to translate)
    # ... translate: data/translations/12-DD.part*.json  {unit_id: "text" | "=other_unit_id"}
    python3 scripts/build_days.py check 12 [DD]  # validate translations
    python3 scripts/build_days.py merge 12 [DD]  # validate, then merge parts into 12-DD.json
    python3 scripts/build_days.py build 12     # writes data/days/12-DD.json

Matching: two items (same date, same section, same year) are the same entry when
they link to the same article (via the en<->zh langlinks tables). For births and
deaths the first link (the person) must match. Whatever stays unmatched is
listed with same-year candidates from the other language, so the translator can
mark a duplicate ("=id") instead of translating it.

Translation markup: links are written [[Title|text]] where Title is the
article in the unit's source language; the translator keeps Title and
translates text. [[Title]] alone means the text is the title.
"""
import calendar
import collections
import glob
import html as htmlmod
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
TODO = os.path.join(ROOT, ".cache", "todo")
TR = os.path.join(ROOT, "data", "translations")
OUT = os.path.join(ROOT, "data", "days")
CATS = ("events", "births", "deaths", "holidays")
LL = {l: json.load(open(os.path.join(RAW, "langlinks", l + ".json"), encoding="utf-8")) for l in ("en", "zh")}
OTHER = {"en": "zh", "zh": "en"}
# Red links (pages that did not exist when fetched) are never in the langlinks
# tables; scripts/resolve_redlinks.py says where each should point instead.
_RED_P = os.path.join(RAW, "langlinks", "red.json")
RED = json.load(open(_RED_P, encoding="utf-8")) if os.path.exists(_RED_P) else {"en": {}, "zh": {}}
YEAR_NOTES = {"baptised": "受洗", "阴历金海陵王正隆六年十一月乙未日": "lunar date: Jin dynasty, Zhenglong 6, 11th month, yiwei day"}


def canon(lang, title):
    e = LL[lang].get(title, {})
    return e.get("redirect", title)


def other_title(lang, title):
    """Article in the other language, or None."""
    return LL[lang].get(title, {}).get("to")


def link_keys(link):
    """Language-neutral keys for a link: canonical en title and zh title when known."""
    lang, t = link["lang"], link["title"]
    keys = {(lang, canon(lang, t))}
    o = other_title(lang, t)
    if o:
        keys.add((OTHER[lang], canon(OTHER[lang], o) if OTHER[lang] == "zh" else o))
    return keys


def is_year_link(link):
    return bool(re.fullmatch(r"(前)?\d+年?(代)?|\d+s?( BC)?|AD \d+", link["title"]))


# ---------------------------------------------------------------- matching
def build_generic(month):
    """Keys linked from many items (countries, prizes, offices) don't identify an entry."""
    cnt = collections.Counter()
    for p in glob.glob(os.path.join(RAW, "*", f"{month:02d}-[0-9][0-9].json")):
        d = json.load(open(p, encoding="utf-8"))
        for cat in CATS:
            for it in d[cat]:
                for k in set().union(*[link_keys(l) for l in it.get("links", [])] or [set()]):
                    cnt[k] += 1
    return {k for k, n in cnt.items() if n > 25}


GENERIC = None


def item_keys(it, first_only=False):
    links = [l for l in it.get("links", []) if not l.get("missing") and not is_year_link(l)]
    if first_only:
        links = links[:1]
    ks = set()
    for l in links:
        ks |= link_keys(l)
    return ks


def score(cat, a, b):
    if cat in ("births", "deaths"):
        return 10 if item_keys(a, True) & item_keys(b, True) else 0
    shared = item_keys(a) & item_keys(b)
    if not shared:
        return 0
    specific = shared - GENERIC
    # a shared country/prize alone isn't enough for events
    return 2 * len({k[1] for k in specific}) + (1 if cat == "holidays" else 0) if specific or cat == "holidays" else 0


def match(cat, en_items, zh_items):
    """Return list of (en_idx, zh_idx) pairs."""
    cands = []
    for i, a in enumerate(en_items):
        for j, b in enumerate(zh_items):
            s = score(cat, a, b)
            if cat != "holidays" and a.get("year_num") != b.get("year_num"):
                # same person listed under a different year in the other wiki
                if cat not in ("births", "deaths"):
                    continue
                s //= 2
            if s > 0:
                cands.append((s, i, j))
    cands.sort(key=lambda x: (-x[0], x[1], x[2]))
    ue, uz, pairs = set(), set(), []
    for s, i, j in cands:
        if i not in ue and j not in uz:
            ue.add(i); uz.add(j); pairs.append((i, j))
    return pairs


def load_day(mm, dd):
    return {l: json.load(open(os.path.join(RAW, l, f"{mm}-{dd}.json"), encoding="utf-8")) for l in ("en", "zh")}


def day_pairs(day):
    """Pairs are saved in data/translations/MM-DD.pairs.json the first time, so later
    changes (more langlinks from other months) never re-pair an already translated day."""
    p = os.path.join(TR, f"{day['en']['date']}.pairs.json")
    if os.path.exists(p):
        return {cat: [tuple(x) for x in v] for cat, v in json.load(open(p, encoding="utf-8")).items()}
    pairs = {cat: match(cat, day["en"][cat], day["zh"][cat]) for cat in CATS}
    os.makedirs(TR, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(pairs, f, separators=(",", ":"))
    return pairs


# ---------------------------------------------------------------- markup
A_RE = re.compile(r'<a data-lang="(en|zh)" data-title="([^"]*)">(.*?)</a>', re.S)


def to_markup(html, src):
    """Raw html -> [[Title|text]] markup. A link to the other wiki (zh 'foreign'
    links) is written [[en:Title|text]]."""
    def rep(m):
        lang, title, text = m.group(1), htmlmod.unescape(m.group(2)), m.group(3)
        p = "" if lang == src else lang + ":"
        return f"[[{p}{title}]]" if text == htmlmod.escape(title, quote=False) else f"[[{p}{title}|{text}]]"
    return A_RE.sub(rep, html)


ML_RE = re.compile(r"\[\[(?:(en|zh):)?([^\[\]|]+)(?:\|(.*?))?\]\]", re.S)


def missing(lang, title):
    return LL[lang].get(title, {}).get("missing", False)


def wiki_url(lang, title):
    t = title.replace(" ", "_")
    from urllib.parse import quote
    q = "".join(c if ord(c) > 127 else quote(c, safe="()_,'!-.:;/") for c in t)
    return f"https://en.wikipedia.org/wiki/{q}" if lang == "en" else f"https://zh.wikipedia.org/zh-cn/{q}"


def render_link(link_lang, title, text, out_lang):
    """Link to the reader's language when that article exists, else the other one."""
    red = RED.get(link_lang, {}).get(title)
    if red is not None:
        if red.get(out_lang):
            return f'<a href="{htmlmod.escape(wiki_url(out_lang, red[out_lang]))}">{text}</a>'
        o = OTHER[out_lang]
        if red.get(o):
            return f'<a href="{htmlmod.escape(wiki_url(o, red[o]))}" class="xl" hreflang="{o}">{text}</a>'
        return text
    if link_lang == out_lang:
        if missing(link_lang, title):
            return text
        return f'<a href="{htmlmod.escape(wiki_url(link_lang, title))}">{text}</a>'
    o = other_title(link_lang, title)
    if o:
        return f'<a href="{htmlmod.escape(wiki_url(out_lang, o))}">{text}</a>'
    if missing(link_lang, title):
        return text
    return f'<a href="{htmlmod.escape(wiki_url(link_lang, title))}" class="xl" hreflang="{link_lang}">{text}</a>'


def render_markup(markup, src, out_lang):
    def rep(m):
        lang = m.group(1) or src
        text = m.group(3) if m.group(3) is not None else htmlmod.escape(m.group(2), quote=False)
        return render_link(lang, m.group(2).strip(), text, out_lang)
    return ML_RE.sub(rep, markup)


def render_raw(html, src, out_lang):
    return render_markup(to_markup(html, src), src, out_lang)


# ---------------------------------------------------------------- prepare
def uid(lang, cat, path):
    return f"{lang}.{cat}.{'.'.join(map(str, path))}"


def prepare(mm, dd):
    day = load_day(mm, dd)
    pairs = day_pairs(day)
    units, hints = [], {"en": {}, "zh": {}}

    def add(lang, cat, path, it, cands=None):
        u = {"id": uid(lang, cat, path), "text": to_markup(it["html"], lang)}
        if it.get("year_num") is not None and len(path) == 1:
            u["year"] = it["year_num"]
        if cands:
            u["dup?"] = cands
        units.append(u)
        for l in it.get("links", []):
            o = other_title(l["lang"], l["title"])
            if o:
                hints[l["lang"]][l["title"]] = o

    def add_tree(lang, cat, path, it, cands=None, with_self=True):
        if with_self:
            add(lang, cat, path, it, cands)
        for k, c in enumerate(it.get("children", [])):
            add_tree(lang, cat, path + [k], c)

    for cat in CATS:
        E, Z = day["en"][cat], day["zh"][cat]
        pe = {i for i, _ in pairs[cat]}; pz = {j for _, j in pairs[cat]}
        ue = [i for i in range(len(E)) if i not in pe]
        uzz = [j for j in range(len(Z)) if j not in pz]

        def cands_for(lang, idx):
            mine, other, oidx = (E, Z, uzz) if lang == "en" else (Z, E, ue)
            y = mine[idx].get("year_num")
            if cat == "holidays":
                return [uid(OTHER[lang], cat, [k]) for k in oidx]
            return [uid(OTHER[lang], cat, [k]) for k in oidx if other[k].get("year_num") == y]

        for i in ue:
            add_tree("en", cat, [i], E[i], cands_for("en", i))
        for j in uzz:
            add_tree("zh", cat, [j], Z[j], cands_for("zh", j))
        # matched pairs: children only on one side get translated
        for i, j in pairs[cat]:
            if E[i].get("children") and not Z[j].get("children"):
                add_tree("en", cat, [i], E[i], with_self=False)
            elif Z[j].get("children") and not E[i].get("children"):
                add_tree("zh", cat, [j], Z[j], with_self=False)
    os.makedirs(TODO, exist_ok=True)
    used = {"en": set(), "zh": set()}
    for u in units:
        src = u["id"][:2]
        for m in ML_RE.finditer(u["text"]):
            used[m.group(1) or src].add(m.group(2))
    hints = {l: {t: o for t, o in hints[l].items() if t in used[l]} for l in hints}
    out = {"date": f"{mm}-{dd}", "units": units, "hints": hints}
    with open(os.path.join(TODO, f"{mm}-{dd}.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
    return len(units)


# ---------------------------------------------------------------- build
def year_label(n, lang):
    if n is None:
        return None
    if lang == "zh":
        return f"{n}年" if n > 0 else f"前{-n}年"
    return str(n) if n > 0 else f"{-n} BC"


def era(n):
    if n is None:
        return None
    return 0 if n < 1601 else 1 if n <= 1900 else 2


def build(mm, dd):
    day = load_day(mm, dd)
    pairs = day_pairs(day)
    trp = os.path.join(TR, f"{mm}-{dd}.json")
    tr = load_parts(mm, dd)
    problems = []

    def text_of(lang, cat, path, it, out_lang):
        """html of item `it` (source `lang`) in `out_lang`."""
        if lang == out_lang:
            return render_raw(it["html"], lang, out_lang)
        t = tr.get(uid(lang, cat, path))
        if t is None or t.startswith("="):
            problems.append(uid(lang, cat, path))
            return render_raw(it["html"], lang, out_lang)
        return render_markup(t, lang, out_lang)

    def children(lang, cat, path, it, other=None, opath=None):
        """Children of `it` (and of its match `other`). Returns ("c", nodes) when one
        list serves both languages, ("split", en_nodes, zh_nodes) when each side has its own."""
        mine = it.get("children", [])
        theirs = other.get("children", []) if other else []
        if mine and theirs:
            a = [node(lang, cat, path + [k], c, only=lang) for k, c in enumerate(mine)]
            b = [node(OTHER[lang], cat, opath + [k], c, only=OTHER[lang]) for k, c in enumerate(theirs)]
            return ("split",) + ((a, b) if lang == "en" else (b, a))
        if theirs:
            lang, path, mine = OTHER[lang], opath, theirs
        if not mine:
            return None
        return ("c", [node(lang, cat, path + [k], c) for k, c in enumerate(mine)])

    def node(lang, cat, path, it, other=None, opath=None, only=None):
        n = {}
        for out in ("en", "zh"):
            if only and out != only:
                continue
            if other is not None and out != lang:
                n[out] = render_raw(other["html"], OTHER[lang], out)
            else:
                n[out] = text_of(lang, cat, path, it, out)
        ch = children(lang, cat, path, it, other, opath)
        if ch and ch[0] == "c":
            n["c"] = ch[1]
        elif ch:
            n["c_en"], n["c_zh"] = ch[1], ch[2]
        return n

    # duplicates found by the translator: "=other_id"
    dup = {}
    for k, v in tr.items():
        if isinstance(v, str) and v.startswith("="):
            dup[k] = v[1:]

    dp = os.path.join(TR, "drop.json")
    drop = json.load(open(dp, encoding="utf-8")).get(f"{mm}-{dd}", {}) if os.path.exists(dp) else {}

    out = {"date": f"{mm}-{dd}"}
    for cat in CATS:
        E, Z = day["en"][cat], day["zh"][cat]
        pr = list(pairs[cat])
        pe = {i for i, _ in pr}; pz = {j for _, j in pr}
        for a, b in dup.items():
            la, ca, *ia = a.split("."); lb, cb, *ib = b.split(".")
            if ca != cat or cb != cat or len(ia) != 1 or len(ib) != 1 or la == lb:
                continue
            i, j = (int(ia[0]), int(ib[0])) if la == "en" else (int(ib[0]), int(ia[0]))
            if i < len(E) and j < len(Z) and i not in pe and j not in pz:
                pr.append((i, j)); pe.add(i); pz.add(j)
        zh_of = dict(pr)
        rows = []
        for i, it in enumerate(E):
            if uid("en", cat, [i]) in drop and i not in zh_of:
                continue
            if i in zh_of:
                j = zh_of[i]
                n = node("en", cat, [i], it, Z[j], [j])
            else:
                n = node("en", cat, [i], it)
            y = it.get("year_num")
            rows.append((y, 0, i, n, it))
        for j, it in enumerate(Z):
            if j in pz or uid("zh", cat, [j]) in drop:
                continue
            rows.append((it.get("year_num"), 1, j, node("zh", cat, [j], it), it))
        if cat != "holidays":
            # keep en order; slot zh-only rows in by year
            en_rows = [r for r in rows if r[1] == 0]
            zh_rows = sorted([r for r in rows if r[1] == 1], key=lambda r: (r[0] is None, r[0] or 0, r[2]))
            merged, k = [], 0
            for r in en_rows:
                while k < len(zh_rows) and zh_rows[k][0] is not None and r[0] is not None and zh_rows[k][0] < r[0]:
                    merged.append(zh_rows[k]); k += 1
                merged.append(r)
            merged += zh_rows[k:]
            rows = merged
        items = []
        for y, src, idx, n, it in rows:
            if y is not None:
                n["y"] = {"en": year_label(y, "en"), "zh": year_label(y, "zh")}
                n["e"] = era(y)
            note = it.get("year_note")
            if note:
                n["note"] = {"en": YEAR_NOTES.get(note, note) if src else note,
                             "zh": note if src else YEAR_NOTES.get(note, note)}
            items.append(n)
        out[cat] = items
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"{mm}-{dd}.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    return problems


def load_parts(mm, dd):
    """Merge data/translations/MM-DD.part*.json into MM-DD.json."""
    tr = {}
    main_p = os.path.join(TR, f"{mm}-{dd}.json")
    if os.path.exists(main_p):
        tr.update(json.load(open(main_p, encoding="utf-8")))
    for p in sorted(glob.glob(os.path.join(TR, f"{mm}-{dd}.part[0-9]*.json"))):
        tr.update(json.load(open(p, encoding="utf-8")))
    return tr


def check(mm, dd, merge=False):
    """Every unit translated, link titles kept, '=' only to a same-section unit."""
    todo = json.load(open(os.path.join(TODO, f"{mm}-{dd}.json"), encoding="utf-8"))
    tr = load_parts(mm, dd)
    ids = {u["id"] for u in todo["units"]}
    errs = []
    for u in todo["units"]:
        t = tr.get(u["id"])
        if not isinstance(t, str) or not t.strip():
            errs.append(f"{u['id']}: missing"); continue
        if t.startswith("="):
            if t[1:] not in u.get("dup?", []):
                errs.append(f"{u['id']}: '=' target not among its dup? candidates")
            continue
        src = u["id"][:2]
        want = collections.Counter((m.group(1) or src, m.group(2)) for m in ML_RE.finditer(u["text"]))
        got = collections.Counter((m.group(1) or src, m.group(2)) for m in ML_RE.finditer(t))
        if want != got:
            errs.append(f"{u['id']}: link titles changed: missing {list((want-got).elements())} extra {list((got-want).elements())}")
    extra = [k for k in tr if k not in ids]
    if extra:
        print(f"   note: {len(extra)} translations not needed any more (e.g. {extra[:3]})")
    if merge and not errs:
        with open(os.path.join(TR, f"{mm}-{dd}.json"), "w", encoding="utf-8") as f:
            json.dump(dict(sorted(tr.items(), key=lambda kv: [int(x) if x.isdigit() else x for x in kv[0].split('.')])), f, ensure_ascii=False, indent=0)
        for p in glob.glob(os.path.join(TR, f"{mm}-{dd}.part[0-9]*.json")):
            os.remove(p)
    return errs


def main():
    global GENERIC
    cmd, month = sys.argv[1], int(sys.argv[2])
    days = [int(sys.argv[3])] if len(sys.argv) > 3 else range(1, calendar.monthrange(2024, month)[1] + 1)
    GENERIC = build_generic(month)
    tot = 0
    for d in days:
        mm, dd = f"{month:02d}", f"{d:02d}"
        if cmd == "prepare":
            n = prepare(mm, dd); tot += n
            print(f"{mm}-{dd}: {n} units")
        elif cmd in ("check", "merge"):
            errs = check(mm, dd, merge=cmd == "merge")
            print(f"{mm}-{dd}: {'OK' if not errs else str(len(errs)) + ' problems'}")
            for e in errs[:40]:
                print("  ", e)
        else:
            p = build(mm, dd)
            print(f"{mm}-{dd}: {len(p)} untranslated" + (f" e.g. {p[:3]}" if p else ""))
    if cmd == "prepare":
        print("total", tot)


if __name__ == "__main__":
    main()
