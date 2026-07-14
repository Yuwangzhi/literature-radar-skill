# Daily Literature Workflow

## Purpose

Use this workflow when the user wants either latest accepted/published papers or classic
foundational papers for finance time series, financial time-series multi-agent systems,
time-series modeling/forecasting, graph models, temporal graphs, and large language models. Do not retrieve
arbitrary old papers. Prefer official DOI, publisher, journal, and conference
pages. Accepted-only is mandatory: do not select rejected, withdrawn,
submitted-only, or under-review papers. ArXiv is only a discovery clue: when an
arXiv candidate appears, first search for an accepted/published DOI or official
venue page by title/authors/DOI. Use the official version if found; otherwise
exclude it from the default daily report unless there is explicit accepted
official evidence.

Daily discovery must first load:

- `references/venue-targets.md` for the human-readable CCF-A / CAS Top source
  list.
- `references/venue_targets.toml` for the machine-readable venue filters and
  per-venue search queries.

Selection priority is `CCF-A accepted/official version -> CAS Q1/Q2 Top
accepted/published journal -> accepted arXiv-linked official version only`.
When enough candidates exist, the daily batch must cover multiple source
families rather than one publisher/conference. Follow
`references/venue-targets.md`: include non-ACM CCF-A venues such as AAAI,
IJCAI, ICDE, WWW/The Web Conference, ICML, ICLR, or NeurIPS, and include journal
papers such as TKDE, TNNLS, IEEE TBD, TPAMI, IJF, JOF, ESWA, KBS, PR, or
Information Sciences. Include current-year official online/accepted papers up
to the run date.

Default daily reports should explicitly try to cover **NeurIPS/NIPS**,
**WWW/The Web Conference**, **ICML**, and **ICLR**. If an accepted official
candidate for one of these venues is available, include it; if not, record the
exact attempted queries and shortage/access reason. Additive weekday focus is
also enabled: Monday TKDE/TNNLS/ICML; Tuesday KDD/WWW/SIGIR; Wednesday
NeurIPS/ICLR/AAAI; Thursday TKDE/TNNLS/TPAMI; Friday ICML/ICLR/NeurIPS;
Saturday WWW/KDD/ICDE; Sunday NeurIPS/WWW/ICML/ICLR/TKDE/TNNLS.

## Pipeline

1. Discover candidates with `scripts/literature_radar.py`.
   - Default topics live in `config.example.toml` under `[search]`.
   - OpenAlex is the default discovery API.
   - Build an exclusion file from Obsidian and prior outputs before
     user-facing runs, then pass it with `--exclude-file` to avoid repeats.
   - ArXiv-like records are resolved to published versions when possible.
   - ArXiv-like records are kept only as audit/follow-up records when no
     official accepted version is found; they are not selected by default.
   - Use `--mode daily` for the normal daily report: 11 newest eligible papers
     plus 4 classic eligible papers. `daily` mode automatically applies
     duplicate exclusions from Obsidian and prior official outputs.
   - Use `--mode latest` for newest papers, `--mode classic` for highly cited
     foundational papers, or `--mode balanced` for ad hoc mixed discovery.
   - All modes apply a domain relevance filter before final selection. In
     `classic` mode, high citation count alone is insufficient; the paper must
     still match finance time series, time-series forecasting/modeling, graph
     learning, temporal graphs, LLMs, or foundation models.
   - Venue targets come from `references/venue_targets.toml` by default. The
     script generates per-venue-group queries from that file before discovery.
   - In `daily` mode the script also adds weekday venue-focus queries and
     rebalances the accepted candidate pool toward NeurIPS/NIPS, WWW, ICML,
     ICLR, TKDE, and TNNLS according to the weekday focus.
   - If OpenAlex misses venue coverage, supplement with browser/Google Scholar,
     publisher search, DBLP, PMLR, ACM DL, IEEE Xplore landing pages, AAAI/IJCAI
     proceedings, or journal early-access pages. Prefer official versions over
     arXiv.
   - Keep a candidate audit trail: venue query, official URL, bucket, PDF URL,
     and why selected/rejected.
2. Build a ref-downloader Mode B project.
   - Output includes `refs_raw.json`, `candidates.json`, and `digest.md`.
3. Validate DOI metadata with `scripts/validate_refs.py`.
   - Crossref is checked first.
   - OpenAlex is used as DOI fallback when Crossref misses.
4. Download PDFs with `scripts/download_refs.py`.
   - The downloader uses headed Edge and the user's institutional browser
     session.
   - It does not bypass paywalls.
5. Copy the digest and metadata into Obsidian if `--obsidian-root` is provided.
   - Output always lands under `每日自动爬取/YYYY-MM-DD`.
   - Use the date folder name from `--obsidian-date`, or today's date by
     default.
   - Keep `文献雷达汇报.md`, `pdfs/`, and `论文卡片/` visible. Store JSON/CSV
     run files under `_运行数据/` so the reading folder stays clean.
6. Append PDF summaries after downloads.
   - Read `references/report-standard.md` first.
   - Extract and inspect PDF text from abstract through conclusion. A metadata
     snippet is not enough for the final report.
   - Write a Chinese abstract and expanded summary sections for every paper.
     Target 1200-2000 Chinese characters per paper when the PDF is available.
7. Send email if requested.
   - Prefer the Gmail connector for the user's normal self-delivery flow:
     send the exact Obsidian `邮件执行摘要.md` in one Gmail message to all
     configured recipients and attach
     `文献雷达交互报告.html`, `文献雷达阅读版.pdf`, `文献雷达汇报.md`, `candidates.json`, and available downloaded PDFs.
   - Record/check `email_manifest.json` or a SHA256 checksum before sending so
     stale email content is not sent.
   - SMTP secrets must come from environment variables, not config files.

## Commands

Dry discovery:

```powershell
python "$HOME\.codex\skills\literature-radar\scripts\literature_radar.py" `
  --mode daily `
  --days 14 `
  --latest-limit 11 `
  --classic-limit 4 `
  --auto-exclude-existing `
  --output-dir "<PROJECT_ROOT>\outputs\literature-radar"
```

Discovery plus validation and download:

```powershell
python "$HOME\.codex\skills\literature-radar\scripts\literature_radar.py" `
  --mode latest `
  --days 14 `
  --limit 10 `
  --download `
  --auto `
  --output-dir "<PROJECT_ROOT>\outputs\literature-radar"
```

Classic discovery:

```powershell
python "$HOME\.codex\skills\literature-radar\scripts\literature_radar.py" `
  --mode classic `
  --limit 10 `
  --output-dir "<PROJECT_ROOT>\outputs\literature-radar"
```

Balanced discovery:

```powershell
python "$HOME\.codex\skills\literature-radar\scripts\literature_radar.py" `
  --mode balanced `
  --days 30 `
  --limit 10 `
  --output-dir "<PROJECT_ROOT>\outputs\literature-radar"
```

Full Obsidian + Gmail-ready run with duplicate exclusions:

```powershell
python "$HOME\.codex\skills\literature-radar\scripts\literature_radar.py" `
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

Send email:

```powershell
$env:LITRADAR_SMTP_HOST = "smtp.example.edu"
$env:LITRADAR_SMTP_PORT = "587"
$env:LITRADAR_SMTP_USER = "user@example.edu"
$env:LITRADAR_SMTP_PASSWORD = "<app password>"
$env:LITRADAR_SMTP_FROM = "user@example.edu"
python "$HOME\.codex\skills\literature-radar\scripts\literature_radar.py" `
  --email-to "owner@example.edu" `
  --email-to "second@example.edu"
```

`--email-to` is repeatable and also accepts comma/semicolon-separated values.
The SMTP path sends one message with all deduplicated recipients in the `To`
header and records the full recipient list in `email_manifest.json`.

## Scheduling

Use Codex automations after the user confirms final email and output settings.
The default schedule is daily at 08:00 in timezone `Asia/Shanghai`. A reliable
scheduled command should use absolute paths and environment variables for SMTP
secrets.

Install a Windows scheduled task:

Note: Windows Task Scheduler uses the machine's local OS time. For exact China
Standard Time delivery, prefer Codex automation with timezone `Asia/Shanghai`.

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

## Report Format

- `digest.md` and Obsidian `文献雷达汇报.md` start with a compact overview table:
  title, venue, bucket, year, PDF, and why selected.
- Each paper section starts after `---` and uses `## Paper N | Title`.
- Use Markdown bold for paper titles, venues/journals, buckets, PDF links, and
  important source labels.
- Required per-paper sections are: 中文摘要、核心创新、方法细节、实验设置、
  主要结论、局限性、对我未来工作的启发、可延伸 Future Work、和我课题的关系。
- Per-paper cards remain under `论文卡片/`, but the daily report must be readable
  standalone.
- Use the Obsidian `邮件执行摘要.md` as the Gmail `body_file`. Attach
  `文献雷达交互报告.html`, `文献雷达阅读版.pdf`, `文献雷达汇报.md`, candidates JSON, and available source PDFs. The HTML is the complete interactive reading view; Markdown remains the durable
  Obsidian source.

## Operational Notes

- For Edge backend runs, close all Edge windows first. The downloader launches a
  persistent Edge profile and needs exclusive profile access.
- If a publisher shows SSO, Cloudflare, or a manual access challenge, keep the
  live browser page open, complete the login/challenge, then rerun the same
  project. Existing downloaded PDFs are skipped.
- Reference-manager collection management is outside this workflow. Keep the
  skill focused on discovery, PDF reading, Obsidian output, and Gmail delivery.
