# Translating one day of the bilingual "Today in History" site

Repo: /Users/kaibinmacmini/GitHub-repos/TIH. You translate ONE day (MM-DD). Do not touch any other file, do not git commit/push.

Input: `/Users/kaibinmacmini/GitHub-repos/TIH/.cache/todo/MM-DD.json` → `{"units":[{"id","text","year"?,"dup?"?}], "hints":{"en":{EnTitle: ZhTitle}, "zh":{ZhTitle: EnTitle}}}`

- Unit id `en.<section>.<idx>[.<child>]` = item only on English Wikipedia → translate into Simplified Chinese.
- Unit id `zh.<section>.<idx>[.<child>]` = item only on Chinese Wikipedia → translate into English.
- Sections: events, births, deaths, holidays.

Output: write `/Users/kaibinmacmini/GitHub-repos/TIH/data/translations/MM-DD.part1.json`, a JSON object `{unit_id: translated_text}` covering EVERY unit id. Write it with a Python script (json.dump, ensure_ascii=False) to avoid escaping mistakes; you may split into part1, part2, ... files if convenient.

## Link markup (checked by script — must be exact)
Links look like `[[Title|text]]`, `[[Title]]`, or `[[en:Title|text]]` / `[[zh:Title|text]]`.
- Keep every link, with the identical prefix+Title, the same number of times. Only translate the display text: `[[Roman Republic]]` → `[[Roman Republic|罗马共和国]]`.
- `hints` gives the other-language article title for many links: use it as the preferred translated name (convert to Simplified Chinese for zh output; strip disambiguation like " (耶路撒冷)" when natural). For zh→en use the English article title (without parenthetical disambiguation) as display text.
- Do not add or remove links. Wording may be reordered freely around links.

## Duplicates
If a unit has `dup?` candidates (ids from the other language, same section/year), check whether one of them describes the SAME event/person. If so, the value is `"=<that id>"` (e.g. `"=zh.events.41"`) instead of a translation. Only use ids listed in that unit's own `dup?`. When unsure, translate. To compare, read the candidate unit's text in the same todo file.

## Style (match existing months, e.g. data/translations/02-10.json)
- en→zh: fluent Simplified Chinese, Chinese punctuation（，。：；）. Births/deaths: `[[X|姓名]]，国籍+身份（1529年逝世）` / `（1071年出生）`; keep `[[1181]]`-style year links as e.g. `[[1181|1181年]]`. Use standard Chinese transliterations (Xinhua style) for names.
- zh→en: natural Wikipedia "On this day" English. Births/deaths: `[[X|Name]], nationality + role (died [[1227年|1227]])` / `(born ...)`. Use established English names (pinyin for mainland names, Wade-Giles/Cantonese/Hepburn romanisation as appropriate for Taiwan/HK/Japan names; use the hint's English title when given).
- Holidays: translate the observance name; parent lines ending with ":" keep a colon (中文用“：”).
- Translate faithfully; do not add facts. Keep <i>, <b> tags if present.

## Validate
Run `cd /Users/kaibinmacmini/GitHub-repos/TIH && python3 scripts/build_days.py check M DD` (M without leading zero, e.g. `check 3 07`). Fix until it prints `OK`. Do NOT run `merge` or `build`.

Reply with one line: day, number of units, number of `=` duplicates, and "check OK" (or the remaining problems).
