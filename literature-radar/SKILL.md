---
name: literature-radar
description: Venue-balanced accepted-paper discovery, official PDF download, deep Chinese analysis, interactive HTML and reading-PDF rendering, Obsidian archival, and email delivery. Includes a configurable finance/multi-agent preset and supports user-provided scopes. Use when the user wants recent finance/multi-agent, FinLLM, alpha/portfolio, or supporting time-series papers from official sources; wants PDF-based summaries, interactive comments, Obsidian notes, email delivery, or a daily 08:00 Asia/Shanghai literature radar.
---

# 文献雷达

This skill is forked from `ref-downloader` and extended for
daily literature discovery. It must be treated as the source of truth; do not
depend on the upstream GitHub repository for normal operation.

## Core Rules

- Research-topic priority is fixed and separate from venue prestige:
  `P0 finance x multi-agent / agentic quantitative -> P1 finance / FinLLM /
  alpha / portfolio / risk / execution -> P2 transferable general multi-agent
  methods -> P3 financial time-series and general time-series support`.
  Prefer papers joining at least two stages of the finance-agent pipeline.
- Daily discovery must load the canonical venue target list before searching:
  `references/venue-targets.md` is the human-readable source list, and
  `references/venue_targets.toml` is the machine-readable source of truth.
  Do not run a daily crawl from ad hoc keywords alone, and do not concentrate
  the batch in a single venue or journal.
- Source priority is fixed: `CCF-A accepted/official version -> CAS Q1/Q2 Top
  accepted/published journal -> accepted arXiv-linked official version only`.
  The daily selector should cover at least 3 distinct venues and no more than 2
  papers from the same venue when enough candidates exist.
- Daily selection must be venue-balanced, not ACM-only. When enough candidates
  exist, include at least one non-ACM CCF-A conference source such as AAAI,
  IJCAI, ICDE, WWW/The Web Conference, ICML, ICLR, or NeurIPS, and at least one
  journal source such as TKDE, TNNLS, IEEE TBD, TPAMI, IJF, JOF, ESWA, KBS, PR,
  or Information Sciences. If this cannot be satisfied, report the attempted
  venue queries and the shortage reason.
- Default daily hard-coverage targets are **NeurIPS/NIPS**, **WWW/The Web
  Conference**, **ICML**, and **ICLR**: when accepted official candidates exist,
  the 15-paper report should contain at least one paper from each. Do not
  silently omit these venues; if a venue cannot be filled, list the exact
  venue queries tried and the accepted-only/PDF-access reason.
- Daily discovery also has additive weekday venue focus so coverage rotates
  across the week instead of overfitting to one source: Monday TKDE/TNNLS/ICML;
  Tuesday KDD/WWW/SIGIR; Wednesday NeurIPS/ICLR/AAAI; Thursday
  TKDE/TNNLS/TPAMI; Friday ICML/ICLR/NeurIPS; Saturday WWW/KDD/ICDE; Sunday
  NeurIPS/WWW/ICML/ICLR/TKDE/TNNLS. Weekday focus never relaxes accepted-only
  or official-version requirements.
- Include online-first/current-year papers up to the run date. For a 2026 run,
  2026 published/accepted/online papers are valid when the official venue page
  or DOI/publisher record exists.
- Accepted-only is mandatory. Do not select rejected, withdrawn, retracted,
  submitted-only, or under-review papers. A candidate must have accepted,
  early-accepted, proceedings, early-access, online-first, DOI/publisher, or
  official venue evidence before it can enter the final daily report.
- Prefer published versions: DOI, publisher, journal, conference, PMLR, ACM,
  IEEE, Springer, Elsevier, Wiley, and similar official pages.
- Do not return arbitrary old papers. The radar should select either genuinely
  recent accepted/published papers or domain-recognized classic/foundational
  papers.
- Support three selection modes:
  - `daily`: the default daily report shape, exactly 11 latest papers plus 4
    classic papers when enough eligible non-duplicate candidates exist.
  - `latest`: recent accepted/published papers, sorted by publication date.
  - `classic`: high-impact foundational papers, sorted by citation count after
    passing the finance time-series / time-series / graph-model / LLM relevance
    filter.
  - `balanced`: query both latest and classic pools, then deduplicate.
- High citation count alone is not enough. All modes must pass domain relevance
  checks for finance time series, time-series forecasting/modeling, graph
  learning, temporal graphs, large language models, or foundation models.
- Avoid repeats. `daily` mode automatically reads DOI/title keys from Obsidian
  and prior official outputs before selecting papers. For other modes, pass
  `--auto-exclude-existing` or an explicit `--exclude-file`.
- ArXiv is not a default final source. If a candidate is found through arXiv,
  first search for an official accepted/published version by title/authors/DOI.
  Use the official version when it exists. Do not select arXiv-only,
  submitted-only, rejected, or under-review papers for the default daily report.
- Use the user's institutional browser access only through normal browser pages
  and authenticated sessions. Do not read cookies, passwords, or browser profile
  secrets, and do not bypass access controls.
- This skill does not manage reference-manager collections. Do not create
  collections, import bibliographic records, or use reference-manager UI automation as part of the
  literature radar run.
- Final Markdown, interactive HTML, and email must be Chinese, formatted, and reader-friendly:
  emphasize paper titles, venues, buckets, and PDF links with Markdown bold; use
  `---` between papers; never send a stale email summary or HTML attachment.
- Do not write metadata-only summaries as if they were full paper summaries.
  Read the PDF text first. Each paper must include a Chinese abstract and
  expanded sections for innovation, method details, experiments, conclusions,
  limitations, future work, and relevance to the user's research. If the PDF
  cannot be read, mark it clearly as `未能阅读全文` and explain why.
- Email is an executive summary, not the full report. Generate
  `邮件执行摘要.md` with the run overview, topic distribution, top three papers,
  and blockers. Attach the self-contained `文献雷达交互报告.html`, the print-friendly `文献雷达阅读版.pdf`, the canonical Markdown report, candidate JSON, and available source PDFs.
- The interactive HTML must work offline without CDN dependencies. It provides
  search, topic/status filters, sorting, expand/collapse, favorites, reading
  state, per-paper comments, and Markdown/JSON comment export. Browser comments
  are not the durable source of truth: keep `文献批注.md` in the Obsidian date
  folder for persistent notes.

## Primary Workflow

For daily discovery, use:

```powershell
python "<SKILL_DIR>\scripts\literature_radar.py" --mode daily --days 14 --per-topic 120
```

For classics:

```powershell
python "<SKILL_DIR>\scripts\literature_radar.py" --mode classic --limit 10
```

For a mixed digest:

```powershell
python "<SKILL_DIR>\scripts\literature_radar.py" --mode balanced --days 30 --limit 10
```

For the normal full workflow, generate the batch, copy it into the
Obsidian daily-crawl date folder, and use the Obsidian report as the single
source for Gmail:

```powershell
python "<SKILL_DIR>\scripts\literature_radar.py" `
  --mode daily `
  --days 1095 `
  --latest-limit 11 `
  --classic-limit 4 `
  --per-topic 120 `
  --auto-exclude-existing `
  --output-dir "<PROJECT_ROOT>\outputs\literature-radar" `
  --project-name "YYYY-MM-DD" `
  --obsidian-root "<OBSIDIAN_ROOT>" `
  --obsidian-date "YYYY-MM-DD" `
  --download `
  --auto
```

The Obsidian target is always:
`<OBSIDIAN_ROOT>\每日自动爬取\YYYY-MM-DD\`.
After the script succeeds, send the exact same
`邮件执行摘要.md` file with the Gmail connector in one message to all configured
recipients, attaching
`文献雷达交互报告.html`, `文献雷达阅读版.pdf`, `文献雷达汇报.md`, `candidates.json`, and available downloaded PDFs. Record or check the body and attachment checksums before sending stale
content.

For discovery plus publisher PDF download:

```powershell
python "<SKILL_DIR>\scripts\literature_radar.py" --mode latest --days 14 --limit 10 --download --auto
```

Use absolute paths in scheduled runs:

```powershell
python "$HOME\.codex\skills\literature-radar\scripts\literature_radar.py" `
  --mode daily `
  --output-dir "<PROJECT_ROOT>\outputs\literature-radar" `
  --days 1095 `
  --latest-limit 11 `
  --classic-limit 4 `
  --per-topic 120 `
  --auto-exclude-existing `
  --obsidian-root "<OBSIDIAN_ROOT>" `
  --download `
  --auto
```

To install a Windows Task Scheduler job at 08:00:

Note: Codex automations must use `Asia/Shanghai` / 中国时间. Windows Task
Scheduler uses the machine's local OS time; if the Windows machine is not set
to China time, prefer Codex automation for the daily Gmail workflow.

```powershell
& "$HOME\.codex\skills\literature-radar\scripts\install_daily_task.ps1" `
  -Time "08:00" `
  -OutputDir "<PROJECT_ROOT>\outputs\literature-radar" `
  -ObsidianRoot "<OBSIDIAN_ROOT>" `
  -Mode "daily" `
  -LatestLimit 11 `
  -ClassicLimit 4 `
  -PerTopic 120 `
  -Download `
  -Auto
```

The command writes:

- `candidates.json` - discovered paper candidates and official URLs
- `refs_raw.json` - ref-downloader Mode B input
- `refs_validated.json` - DOI metadata after validation
- `digest.md` - daily summary
- `邮件执行摘要.md` - concise email body
- `文献雷达交互报告.html` - self-contained interactive full report
- `文献雷达阅读版.pdf` - print-friendly summary-first reading report
- `文献批注.md` - durable Obsidian comment entry
- Obsidian date folder copy when `--obsidian-root` is provided
- `email_manifest.json` with body path/checksum when SMTP email is sent
- `download_report.csv` - per-paper download status, when download runs

## Manual Mode B Download

When the user already gives DOIs or a candidate list, build `refs_raw.json` or
run `literature_radar.py` with `--topic` arguments, then call:

```powershell
python "<SKILL_DIR>\scripts\validate_refs.py" "<PROJECT_DIR>"
python "<SKILL_DIR>\scripts\download_refs.py" "<PROJECT_DIR>" --auto
```

Read `references/ref-downloader-runbook.md` when debugging Mode A/Mode B
download behavior. Read `references/supported-publishers.md` before adding or
modifying publisher-specific rules.

## Email

`literature_radar.py` sends email only when `--email-to` is provided. Repeat
`--email-to` or pass comma/semicolon-separated addresses to send one message to
multiple recipients; recipients are deduplicated case-insensitively. SMTP
secrets must come from environment variables:

- `LITRADAR_SMTP_HOST`
- `LITRADAR_SMTP_PORT`
- `LITRADAR_SMTP_USER`
- `LITRADAR_SMTP_PASSWORD`
- `LITRADAR_SMTP_FROM`

When the Gmail connector is available, prefer Gmail delivery instead of SMTP:
send one message to all configured recipients using the Obsidian `邮件执行摘要.md`
as the body, and attach the interactive HTML, print-friendly `文献雷达阅读版.pdf`,
canonical Markdown report, `candidates.json`, and available source PDFs. A
successful multi-recipient send counts as one delivery; never send one copy per
recipient.

## References

- Read `references/daily-literature-workflow.md` for the full daily workflow,
  scheduling notes, and command examples.
- Read `references/research-line-finllm.md` whenever the scope includes FinLLMs,
  LLM financial agents, alpha mining, quantitative trading, portfolio agents,
  or factor-to-execution systems; use its canonical keywords and expansions.
- Read `references/daily-automation-guide.md` when the user asks how to set up
  the daily 08:00 Asia/Shanghai automation, wants a reusable prompt, or wants to change the
  default search keywords.
- Read `references/venue-targets.md` and use `references/venue_targets.toml`
  before any daily crawl or CCF-A/CAS Top request.
- Read `references/report-standard.md` before rendering or emailing a report.
- Read `references/executable-prompt.md` when the user asks for a reusable
  prompt, a daily automation prompt, or wants to run the skill with custom
  keywords/time/count/venue constraints.
- Read `references/supported-publishers.md` before extending publisher support.
- The bundled `ref-downloader` code is MIT licensed; attribution is kept in
  `references/ref-downloader-MIT-LICENSE.txt`.
