# Raw Wikipedia data (step 1)

Fetched from the English and Chinese (Simplified, `zh-cn` variant) Wikipedia date pages,
e.g. `December 1` / `12月1日`. Step 2 merges these into `data/days/MM-DD.json`.

## `en/MM-DD.json`, `zh/MM-DD.json`

```json
{
  "date": "12-01", "lang": "en", "source": "https://en.wikipedia.org/wiki/December_1", "fetched": "2026-12-16",
  "events":   [Item, ...],
  "births":   [Item, ...],
  "deaths":   [Item, ...],
  "holidays": [Item, ...]
}
```

Item:

| field | meaning |
|---|---|
| `year` | year label as written (`"1640"`, `"44 BC"`, `"1640年"`); absent for holidays / unknown year |
| `year_num` | year as a number, negative for BC |
| `year_note` | extra note next to the year, e.g. `baptised`, or a lunar-calendar date on zh |
| `html` | item text without the year; only `<a>`, `<i>`, `<b>`. Links look like `<a data-lang="en" data-title="Charlemagne">Charlemagne</a>` |
| `text` | same as `html`, plain text |
| `links` | `[{text, lang, title, missing, foreign?}]`. `missing` = red link (no article). `foreign` = zh "interlanguage link" template pointing at the en article |
| `group` | sub-heading on the source page (e.g. `Pre-1600`, `20世纪`, `Christian feast day`) |
| `children` | nested items (e.g. lists of saints under a feast day) |

## `langlinks/en.json`, `langlinks/zh.json`

Every article title linked from the day pages, mapped to the other language:

```json
"Feast day": {"redirect": "Calendar of saints", "to": "聖人曆"},
"Charlemagne": {"to": "查理曼"},
"Some new page": {"to": null, "missing": true}
```

`to: null` means the other Wikipedia has no article: link to the same-language article instead.
Built from the Wikimedia SQL dumps (see `scripts/build_langlinks.py`); pages created after
the dump date show as `missing`.

## Regenerating

```sh
pip install requests beautifulsoup4 lxml
python3 scripts/fetch_wiki_days.py 1      # January (pages cached in .cache/)
python3 scripts/build_langlinks.py        # downloads ~3.3 GB of dumps once, ~5 min
```
