# Literature Radar Skill

`literature-radar` is a Codex skill for venue-balanced academic paper discovery, PDF download, Chinese paper analysis, Obsidian-compatible Markdown archival, and email delivery.

The public version is anonymized:

- no personal paths, vault names, emails, usernames, API keys, tokens, or browser secrets
- no hard-coded private research scope
- default queries use generic temporal-data examples and can be replaced by user-provided scope
- arXiv is discovery-only by default; selected papers must have accepted, early-access, proceedings, DOI/publisher, or official venue evidence

## Repository Layout

```text
literature-radar-skill/
├── README.md
├── LICENSE
└── literature-radar/
    ├── SKILL.md
    ├── config.example.toml
    ├── agents/
    ├── references/
    ├── scripts/
    └── tests/
```

## Install

Copy the skill folder into your Codex skills directory:

```powershell
Copy-Item -Recurse -Force .\literature-radar "$HOME\.codex\skills\literature-radar"
```

Then restart or reload Codex so the skill list is refreshed.

## Configure

Create a local config from the example:

```powershell
Copy-Item .\literature-radar\config.example.toml .\config.local.toml
```

Edit:

- `[search].topics` for your research scope
- `crossref.mailto` or `REF_DOWNLOADER_MAILTO` for Crossref polite-pool use
- optional institutional SSO hints if your browser session requires them
- optional SMTP environment variables if you use SMTP instead of a connector

Do not commit `config.local.toml`.

## One-Off Run

```powershell
python .\literature-radar\scripts\literature_radar.py `
  --config .\config.local.toml `
  --mode daily `
  --days 30 `
  --latest-limit 7 `
  --classic-limit 3 `
  --output-dir .\outputs\literature-radar `
  --project-name "YYYY-MM-DD" `
  --download `
  --auto
```

Add Obsidian output when desired:

```powershell
--obsidian-root "<OBSIDIAN_ROOT>" --obsidian-date "YYYY-MM-DD"
```

## Scheduling

Windows Task Scheduler helper:

```powershell
& .\literature-radar\scripts\install_daily_task.ps1 `
  -Time "08:00" `
  -OutputDir ".\outputs\literature-radar" `
  -ObsidianRoot "<OBSIDIAN_ROOT>" `
  -Mode "daily" `
  -LatestLimit 7 `
  -ClassicLimit 3 `
  -Download `
  -Auto
```

## Skill Invocation Prompt

```text
调用 $literature-radar，帮我运行或配置一个中文文献雷达。

我的 scope 是：<用一句话描述研究方向或关键词>。
默认数量 10 篇，7 latest + 3 classic；默认混合 venue；必须 accepted-only；输出到当前项目 outputs/literature-radar；如提供 Obsidian 路径，则写入 每日自动爬取/YYYY-MM-DD；如配置邮箱或连接器，则邮件正文必须使用同一份 Markdown 报告。
```

## Quality Gates

Run tests:

```powershell
pytest -q .\literature-radar\tests
python -m py_compile .\literature-radar\scripts\literature_radar.py
```

Run a basic sensitive-string scan before publishing changes:

```powershell
rg -n -i "gho_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|\\bsk-[A-Za-z0-9_-]{20,}|api[_-]?key\\s*[:=]\\s*['\\\"][^'\\\"]+|secret\\s*[:=]\\s*['\\\"][^'\\\"]+|password\\s*[:=]\\s*['\\\"][^'\\\"]+" .
```

Expected matches should be only placeholder environment-variable names or documentation examples, never real secret values.

## License

This project is released under the MIT License. Bundled ref-downloader-derived components preserve upstream MIT attribution in `literature-radar/references/ref-downloader-MIT-LICENSE.txt`.
