# Profile maintenance

水蓝 × Miku 绿，明暗双主题。简介文字与项目配置在 `profile.json` 和 `scripts/profile.py` 中；README 由脚本生成，修改正文时请同时修改模板。

2026-12-11：移除 Steam 与 Trakt 区域及外部域名配置；项目区更新为 PixAP、Taleqube、Web-Dev-Beginner 与 MiruEX；动漫与书架扩展至各 4 张卡片；联系区升级为本地双主题 SVG 徽章胶囊；等高对齐 GitHub 双统计卡并优化桌面与移动端双端响应式布局。

## Sources and credits

- GitHub cards: [GitHub Stats Extended](https://github.com/stats-organization/github-stats-extended), MIT. This repository installs `@stats-organization/github-readme-stats-core@2.2.0`, the maintained renderer used by its official Action. A single Node process generates every theme and card, and equalizes the heights of the `stats` and `languages` cards.
- AniList: official GraphQL API, user ID **5123998**. Anime and books show the 4 most recently updated list entries across all statuses, sorted by `UPDATED_TIME_DESC`. Only titles and covers are published; progress counts, statuses and timestamps are not published. Favorite characters follow the source account. Cover art and portraits are embedded directly in the generated SVGs.
- Hero decoration: **AI-generated fan art**, using the built-in image generation tool; Hatsune Miku and Tamako Kitashirakawa are owned by their respective rights holders. Original transparent PNG: `assets/art/miku-tamako.png` (prompt in `docs/ART-PROMPT.md`).

## Automated updates

The `Refresh profile cards` workflow runs at **09:23 Asia/Shanghai** daily and can be triggered manually from Actions. It uses Node 24, Python 3.13, a pinned npm core version and pinned Action SHAs.

GitHub data uses the automatically issued `GITHUB_TOKEN`; no external secrets are required. Public repository language statistics continue to exclude Python.

Each module is fully generated and validated before replacing its last healthy snapshot. Obsolete SVGs in `assets/design`, `assets/github`, and `assets/anilist` are automatically pruned after a healthy publish.

README images use explicit `raw.githubusercontent.com` URLs with a short SHA-256 query parameter for cache busting.

## Local commands

```sh
npm ci --ignore-scripts
python -m unittest discover -s tests -v
# Set GITHUB_TOKEN in the environment, then:
node scripts/github.mjs
python scripts/profile.py publish-github
python scripts/profile.py interests
python scripts/profile.py design
python scripts/profile.py validate
```

To stop scheduled updates temporarily, disable `Refresh profile cards` in Actions.
