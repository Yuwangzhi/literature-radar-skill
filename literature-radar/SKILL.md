---
name: literature-radar
description: Daily accepted-paper discovery, PDF download, deep Chinese analysis, Obsidian archival, and email delivery workflow for user-provided research topics. Use when the user wants to find recent accepted/published papers from official journal/conference/publisher pages; download/read PDFs; summarize papers into Obsidian-compatible Markdown; email the same report; or set up a daily literature radar.
---

# Literature Radar

This skill is forked from `ref-downloader` and extended for venue-balanced
daily literature discovery. Treat this folder as the source of truth; do not
depend on the upstream GitHub repository for normal operation.

## Core Rules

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
  - `daily`: the default daily report shape, exactly 7 latest papers plus 3
    classic papers when enough eligible non-duplicate candidates exist.
  - `latest`: recent accepted/published papers, sorted by publication date.
  - `classic`: high-impact foundational papers, sorted by citation count after
    passing the configured-scope / time-series / graph-model / LLM relevance
    filter.
  - `balanced`: query both latest and classic pools, then deduplicate.
- High citation count alone is not enough. All modes must pass domain relevance
  checks for the configured user scope, time-series forecasting/modeling, graph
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
- Final Markdown and email must be Chinese, formatted, and reader-friendly:
  emphasize paper titles, venues, buckets, and PDF links with Markdown bold; use
  `---` between papers; never send a stale or shortened email body that differs
  from the Obsidian report.
- Do not write metadata-only summaries as if they were full paper summaries.
  Read the PDF text first. Each paper must include a Chinese abstract and
  expanded sections for innovation, method details, experiments, conclusions,
  limitations, future work, and relevance to the user's research. If the PDF
  cannot be read, mark it clearly as `未能阅读全文` and explain why.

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
  --latest-limit 7 `
  --classic-limit 3 `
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
`文献雷达汇报.md` file with the Gmail connector to `me`, attaching that Markdown
file, `candidates.json`, and any downloaded PDFs. Record or check the report
checksum before sending stale content.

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
  --latest-limit 7 `
  --classic-limit 3 `
  --per-topic 120 `
  --auto-exclude-existing `
  --obsidian-root "<OBSIDIAN_ROOT>" `
  --download `
  --auto
```

To install a Windows Task Scheduler job at 08:00:

```powershell
& "$HOME\.codex\skills\literature-radar\scripts\install_daily_task.ps1" `
  -Time "08:00" `
  -OutputDir "<PROJECT_ROOT>\outputs\literature-radar" `
  -ObsidianRoot "<OBSIDIAN_ROOT>" `
  -Mode "daily" `
  -LatestLimit 7 `
  -ClassicLimit 3 `
  -PerTopic 120 `
  -Download `
  -Auto
```

The command writes:

- `candidates.json` - discovered paper candidates and official URLs
- `refs_raw.json` - ref-downloader Mode B input
- `refs_validated.json` - DOI metadata after validation
- `digest.md` - daily summary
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

`literature_radar.py` sends email only when `--email-to` is provided. SMTP
secrets must come from environment variables:

- `LITRADAR_SMTP_HOST`
- `LITRADAR_SMTP_PORT`
- `LITRADAR_SMTP_USER`
- `LITRADAR_SMTP_PASSWORD`
- `LITRADAR_SMTP_FROM`

When a Gmail connector is available, prefer connector delivery instead of SMTP:
send the Obsidian `文献雷达汇报.md` to the configured recipient and attach the
same Markdown report, `candidates.json`, and available PDFs.

## References

- Read `references/daily-literature-workflow.md` for the full daily workflow,
  scheduling notes, and command examples.
- Read `references/daily-automation-guide.md` when the user asks how to set up
  the daily 08:00 automation, wants a reusable prompt, or wants to change the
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


