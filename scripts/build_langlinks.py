#!/usr/bin/env python3
"""Build cross-language link tables from Wikimedia SQL dumps.

The MediaWiki API rate-limits shared IPs heavily, so instead of one query per
50 titles we read the public dumps from dumps.wikimedia.org:

  zhwiki-latest-page.sql.gz       zh page id <-> title, redirect flag
  zhwiki-latest-redirect.sql.gz   zh redirect -> target
  zhwiki-latest-langlinks.sql.gz  zh page -> en title
  enwiki-latest-page.sql.gz       en title -> page id (only titles we need)
  enwiki-latest-redirect.sql.gz   en redirect -> target

en -> zh is the reverse of zh -> en (both come from Wikidata sitelinks).

Usage:
    python3 scripts/build_langlinks.py            # download if missing, then build
Reads every data/raw/{en,zh}/MM-DD.json, writes data/raw/langlinks/{en,zh}.json:
    { "<title as linked>": {"to": "<other-lang title>" | null,
                            "redirect": "<target title>"  (if the link is a redirect),
                            "missing": true               (if no such page) } }
"""
import glob
import gzip
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
DUMPS = os.path.join(ROOT, ".cache", "dumps")
UA = "TodayInHistoryDataFetcher/0.1 (https://github.com/mrwengkb/todayinhistory)"
FILES = ["zhwiki-latest-page.sql.gz", "zhwiki-latest-redirect.sql.gz",
         "zhwiki-latest-langlinks.sql.gz", "enwiki-latest-page.sql.gz",
         "enwiki-latest-redirect.sql.gz"]

S = r"'((?:[^'\\]|\\.)*)'"          # SQL string
PAGE_RE = re.compile(r"\((\d+),(-?\d+)," + S + r",(\d),")
REDIR_RE = re.compile(r"\((\d+),(-?\d+)," + S + r",(NULL|'(?:[^'\\]|\\.)*')")
LL_RE = re.compile(r"\((\d+)," + S + r"," + S + r"\)")
UNESC = re.compile(r"\\(.)")


def unesc(s):
    return UNESC.sub(lambda m: {"n": "\n", "t": "\t", "0": "\0"}.get(m.group(1), m.group(1)), s)


def norm(title):
    """Dump titles use underscores; our data uses spaces. Drop #fragment."""
    t = title.split("#")[0].replace("_", " ").strip()
    return t[:1].upper() + t[1:] if t else t


def ensure(fname):
    path = os.path.join(DUMPS, fname)
    if not os.path.exists(path):
        os.makedirs(DUMPS, exist_ok=True)
        wiki = fname.split("-")[0]
        url = f"https://dumps.wikimedia.org/{wiki}/latest/{fname}"
        print("downloading", url, file=sys.stderr)
        subprocess.run(["curl", "-sS", "-f", "-A", UA, "-o", path + ".part", url], check=True)
        os.rename(path + ".part", path)
    return path


def rows(fname, rx):
    with gzip.open(ensure(fname), "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            # older dumps: one huge INSERT line; newer dumps: one row per line
            if line.startswith("(") or line.startswith("INSERT INTO"):
                yield from rx.findall(line)


def needed_titles():
    need = {"en": set(), "zh": set()}

    def walk(items):
        for it in items:
            for l in it.get("links", []):
                if not l.get("missing") and l["lang"] in need:
                    need[l["lang"]].add(l["title"])
            walk(it.get("children", []))

    for lang in ("en", "zh"):
        for p in glob.glob(os.path.join(RAW, lang, "*.json")):
            d = json.load(open(p, encoding="utf-8"))
            for cat in ("events", "births", "deaths", "holidays"):
                walk(d.get(cat, []))
    return need


def main():
    need = needed_titles()
    print({k: len(v) for k, v in need.items()}, file=sys.stderr)

    # ---- zh: full ns0 tables (zh is small enough to keep in memory)
    zh_id2title, zh_title2id, zh_isredir = {}, {}, set()
    for pid, ns, title, isr in rows(FILES[0], PAGE_RE):
        if ns != "0":
            continue
        t = norm(unesc(title)); pid = int(pid)
        zh_id2title[pid] = t; zh_title2id[t] = pid
        if isr == "1":
            zh_isredir.add(pid)
    print("zh pages", len(zh_id2title), file=sys.stderr)
    zh_redir = {}
    for pid, ns, title, iw in rows(FILES[1], REDIR_RE):
        if ns == "0" and iw in ("NULL", "''") and int(pid) in zh_isredir:
            zh_redir[int(pid)] = norm(unesc(title))
    zh2en = {}
    for pid, lang, title in rows(FILES[2], LL_RE):
        if lang == "en" and int(pid) in zh_id2title:
            zh2en[zh_id2title[int(pid)]] = norm(unesc(title))
    en2zh = {}
    for z, e in zh2en.items():
        en2zh.setdefault(e, z)
    print("zh->en links", len(zh2en), file=sys.stderr)

    # ---- en: only the titles we link to
    en_want = {norm(t): t for t in need["en"]}
    en_found, en_redir_ids = {}, {}
    for pid, ns, title, isr in rows(FILES[3], PAGE_RE):
        if ns != "0":
            continue
        t = norm(unesc(title))
        if t in en_want:
            en_found[t] = int(pid)
            if isr == "1":
                en_redir_ids[int(pid)] = t
    en_redir = {}
    for pid, ns, title, iw in rows(FILES[4], REDIR_RE):
        pid = int(pid)
        if pid in en_redir_ids and ns == "0" and iw in ("NULL", "''"):
            en_redir[en_redir_ids[pid]] = norm(unesc(title))

    # ---- write tables
    def zh_entry(t):
        n = norm(t)
        if n not in zh_title2id:
            return {"to": None, "missing": True}
        pid = zh_title2id[n]
        e = {}
        if pid in zh_redir:
            n = zh_redir[pid]
            e["redirect"] = n
        e["to"] = zh2en.get(n)
        return e

    def en_entry(t):
        n = norm(t)
        if n not in en_found:
            return {"to": None, "missing": True}
        e = {}
        if n in en_redir:
            n = en_redir[n]
            e["redirect"] = n
        e["to"] = en2zh.get(n)
        return e

    out = {"en": {t: en_entry(t) for t in sorted(need["en"])},
           "zh": {t: zh_entry(t) for t in sorted(need["zh"])}}
    for lang, table in out.items():
        path = os.path.join(RAW, "langlinks", lang + ".json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(table, f, ensure_ascii=False, indent=0)
            f.write("\n")
        hit = sum(1 for v in table.values() if v["to"])
        miss = sum(1 for v in table.values() if v.get("missing"))
        print(f"{lang}: {len(table)} titles, {hit} with other-language page, {miss} not found",
              file=sys.stderr)


if __name__ == "__main__":
    main()
