# 工作记录

- 2026-12-17：仓库改名为 MrWengKB/TIH，网站地址 https://mrwengkb.github.io/TIH/

本站的构建过程、技术方案和约定。最后更新：2026-12-17。

## 1. 项目约定

- 仓库 MrWengKB/TIH（网站地址 https://mrwengkb.github.io/TIH/），直接推送到 `main`，不建分支、不开 PR（长期授权）。
- 按月逐批推进：抓取顺序为 12 月 → 1 月 → 2 月 → … → 11 月；上一个月抓完后另开新线程抓下一个月。双语合并也按月逐批，上一个月合并完成且该月已抓好后，另开新线程合并下一个月。目的是减少上下文累积。
- 抓取维基日期页和双语合并都使用 Opus。
- 维基 API 限流时，改用 dumps.wikimedia.org 的转储数据。

## 2. 站点结构

纯静态站点，无构建步骤，可直接用 GitHub Pages 托管。

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架，含 Google Analytics（G-LVJJ4GY9FC）、PWA 元信息 |
| `style.css` | 样式 |
| `js/app.js` | 取设备本地日期或 `#MM-DD`，加载 `data/days/MM-DD.json`，渲染四个 `<details>` 栏目、前后翻页、语言切换 |
| `calendar.html`、`js/calendar.js` | 全年日历页：用 `new Date().getFullYear()` 实时计算各月第一天的星期，日期链接到 `index.html#MM-DD`；平年 2月29日显示为灰色（class off）但仍可点击，位于2月网格末尾，不影响3月排版；中英文均周日起始；已加入 sw.js 的 SHELL（缓存版本升至 tih-v3） |
| `js/i18n.js` | 界面文字（中/英），语言偏好保存在本地 |
| `js/pwa.js`、`sw.js`、`manifest.webmanifest`、`icons/` | PWA。Service worker：页面外壳 stale-while-revalidate，`data/` 下 JSON 网络优先、离线回退缓存 |
| `favicon.svg`、`apple-touch-icon.png` | 图标 |
| `version-history.md` | 版本更新记录 |

渲染要点：
- 日期用 2024 年（闰年）做前后翻页，包含 2 月 29 日。
- 历史事件、诞生、逝世按时代分组（字段 `e`），节庆不分组。
- 栏目展开状态存于内存集合 `openSecs`，默认仅 `events`。
- 某天没有数据文件时显示占位提示。

## 3. 数据流程

```
维基日期页 ──fetch_wiki_days.py──▶ data/raw/{en,zh}/MM-DD.json
所有被链接的条目 ──build_langlinks.py（转储）──▶ data/raw/langlinks/{en,zh}.json
raw + langlinks + 翻译 ──build_days.py──▶ data/days/MM-DD.json（网站读取）
```

### 3.1 第一步：抓取（`scripts/fetch_wiki_days.py`）

- 抓英文“December 1”和中文“12月1日”（简体 `zh-cn` 变体）页面，拆成 events / births / deaths / holidays 四类。
- 每个条目保留年份、正文 HTML（只留 `<a>`、`<i>`、`<b>`）、链接列表（含红链 `missing`、中文“跨语言链接”模板 `foreign`）、小标题 `group`、嵌套 `children`。
- 页面 HTML 缓存在 `.cache/`（已 git 忽略），重新解析不用联网。
- 用法：`python3 scripts/fetch_wiki_days.py 12`（整月）或 `12 1 3`（只抓 1–3 日）。
- 字段说明见 `data/raw/README.md`。

### 3.2 跨语言链接（`scripts/build_langlinks.py`）

- 维基 API 对共享 IP 限流严重，所以改用 dumps.wikimedia.org 的 SQL 转储（zh 的 page / redirect / langlinks，en 的 page / redirect），首次下载约 3.3 GB，约 5 分钟。
- 输出每个被链接的标题在另一语言的对应页面：`{"to": 标题}`、`{"to": null}`（另一语言没有，保持同语言链接）、`redirect`（链接本身是重定向）、`missing`（转储日期之后才建的页面）。
- 新月份加入时会扩充这两个表。已合并的 12 月配对已冻结（见 §3.3），后续月份的 langlinks 更新不会让已翻译的日期重新配对。

### 3.3 第二步：双语合并（`scripts/build_days.py`）

以英文维基为蓝本，中文维基补足：

1. **配对**：同一天、同一栏目、同一年份的两个条目，若链接到同一篇文章（经 langlinks 互查）就算同一条；诞生、逝世要求第一个链接（人物）一致。
2. **未配对条目**：只有一种语言的条目需要翻译成另一语言。`prepare` 会列出待翻译单元，并附上同年份的另一语言候选，以便把重复条目标成 `=单元id` 而不是重复翻译。
3. **翻译标记**：链接写成 `[[标题|文字]]`，标题保持来源语言的文章名，只翻译文字；翻译结果存入 `data/translations/MM-DD.json`（及 `.pairs.json` 保存配对），使构建可复现。
4. **输出**：`data/days/MM-DD.json`，每条为 `{"en": html, "zh": html, "y": {"en","zh"}, "e": 时代, "note", "c": 子条目}`。链接指向读者所选语言的维基，对方没有页面时回退到另一语言。

命令：

```sh
python3 scripts/build_days.py prepare 12      # 生成待翻译单元到 .cache/todo/
python3 scripts/build_days.py check 12 [DD]   # 校验翻译
python3 scripts/build_days.py merge 12 [DD]   # 校验后合并翻译分片
python3 scripts/build_days.py build 12        # 写出 data/days/12-DD.json
```

依赖：`pip install requests beautifulsoup4 lxml`。

## 4. 版本与进度

- v0.1：站点骨架（每日页面、中英切换、折叠栏目、GA）、favicon。
- v0.2.0：PWA（可安装、离线外壳）。
- v0.6.1：标题链接回到当日，移除“回到今天”链接；SW 缓存升至 tih-v5。
- v0.5.0：PWA 离线预下载（`js/pwa.js`）：按优先级缓存 `data/days/*.json`。
- v0.3.0：12 月双语日页面上线（合并、翻译、渲染）。
- v0.4.0：1 月双语日页面上线。
- v0.7.0：2 月双语日页面上线（含 2 月 29 日）。
- 数据：12 月、1 月、2 月、3 月原始抓取完成；12 月、1 月、2 月双语合并完成。
- 2 月抓取（2026-12-17）：含 2 月 29 日，共 29 天。英文 9,865 条（事件 1,446、诞生 5,622、逝世 2,622、节庆 175），中文 4,818 条（事件 928、诞生 2,708、逝世 1,078、节庆 104）。langlinks 扩充到 en 40,383 / zh 22,625 个标题，已有条目无变化。
- 3 月抓取（2026-12-17）：共 31 天。英文 11,862 条（事件 1,551、诞生 7,016、逝世 3,082、节庆 213），中文 5,266 条（事件 1,151、诞生 2,895、逝世 1,084、节庆 136）。langlinks 用最新转储重建后，与原表合并（原有条目一律保留原值，只加新标题），扩充到 en 52,897 / zh 28,608 个标题；核对原有 40,383 / 22,625 条无一改变。

- 2 月合并（2026-12-17）：29 天共 11,426 个待翻译单元，按日并行翻译（每天一个 Opus 子任务，写 `02-DD.part*.json`，各自跑 `check` 通过后再统一 `merge`、`build`）。译者标出 =重复 39 处；另在 `drop.json` 加了 2 月的 13 条：与英文子条目重复的中文节庆（2-2 法国可丽饼日、2-14 情人节两条、2-22 世界思维日），2-2 伏龙芝被中文误列入逝世，2-7 卡纳库泽重复列于 2024 年，2-10 鲍德温三世（中文链接误指二世），2-27 阿保机称汗（中文作 908 年，英文作 907 年），2-29 三段混入“诞生”的香港闰日生日条例原文。构建用的是含 3 月扩充后的 langlinks 表（2 月配对已在扩充前冻结）。
- 2 月仍保留的已知问题：2-28 中文“伊朗冲突遇刺身亡者”组内哈梅内伊等三人与英文顶层条目重复（drop 只支持顶层条目，暂保留）；部分粤语、马来西亚华人、日本人名的英文拼法为译者推测（2-20、2-27 诞生/逝世）。

## 5. 注意事项与经验

- 机器翻译只用于单语条目，且保留原维基链接，方便读者回到原文核对。
- 转储是某一日期的快照，之后新建的页面会被标成 `missing`，链接回退到同语言页面。
- 多个线程同时推送 `main`：推送前先 `git pull`，只改自己负责的文件。

## 6. PWA 预下载

`js/pwa.js` 在 service worker 就绪后按优先级逐个 fetch `data/days/MM-DD.json`（经 `sw.js` 网络优先并写入缓存 `tih-v1`）：当天 → 前后各 10 天 → 当月及前后各一月 → 全年（按与今天的距离）。已缓存的跳过；404（尚未上线的日期）跳过，下次访问再试；断网则停止；开启省流量模式时不预下载。
