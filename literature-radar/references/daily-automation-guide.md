# 文献雷达每日自动化指南

## Purpose

Use this guide when setting up or explaining the user's daily literature radar.
The normal daily output is:

- 11 latest eligible papers.
- 4 classic eligible papers.
- No repeats against Obsidian or prior official outputs.
- Prefer official published versions from DOI, publisher, journal, conference,
  PMLR, ACM, IEEE, Springer, Elsevier, Wiley, and similar official pages.
- Hard-cover **NeurIPS/NIPS**, **WWW/The Web Conference**, **ICML**, and
  **ICLR** when accepted official candidates exist; if any is missing, the
  report must list attempted venue queries and the accepted-only/PDF-access
  reason.
- Use weekday venue focus as an additive search/selection guide:
  Monday TKDE/TNNLS/ICML; Tuesday KDD/WWW/SIGIR; Wednesday NeurIPS/ICLR/AAAI;
  Thursday TKDE/TNNLS/TPAMI; Friday ICML/ICLR/NeurIPS; Saturday WWW/KDD/ICDE;
  Sunday NeurIPS/WWW/ICML/ICLR/TKDE/TNNLS.
- Use arXiv only as a discovery clue; do not select arXiv-only, rejected,
  submitted-only, or under-review papers in the default daily report.
- Write the date folder in Obsidian; send its concise execution summary by
  Gmail with the interactive HTML, print-friendly reading PDF, canonical Markdown, candidates, and available source PDFs.
- Default automation time is **08:00 China Standard Time**, timezone
  `Asia/Shanghai`.

## Default Search Keywords

The default topic list is intentionally focused on the user's research area:

```text
financial time series forecasting graph neural network
financial time series large language model
financial time series multi-agent systems
multi-agent financial time series forecasting
LLM agents for financial time series
multi-agent stock market prediction
multi-agent reinforcement learning portfolio trading
agent-based financial market modeling time series
stock movement prediction graph model
time series forecasting foundation model
time series forecasting large language model
financial time series representation learning
spatio-temporal graph forecasting
multivariate time series foundation model
金融时序多智能体
financial large language models FinLLMs
multi-agent financial trading
LLM alpha mining factor discovery
cross-sectional quantitative trading multi-agent
risk-aware portfolio management CVaR LLM agents
memory reflection trading agents
tool-augmented multimodal financial agents
regime-aware factor selection
factor-to-execution closed-loop trading
live trading evaluation LLM agents
```

The final ten entries above are the canonical Fin-LLM agentic quantitative
configurable Fin-LLM research-line preset; see
`research-line-finllm.md` for synonym and task expansion. When changing the
research scope, replace only the topic list. Keep the remaining rules unchanged
unless the user explicitly changes the workflow.

## Daily Run Behavior

The daily command should use `--mode daily`. In this mode:

- The latest-paper quota defaults to `--latest-limit 11`.
- The classic-paper quota defaults to `--classic-limit 4`.
- The script first selects latest papers.
- The selected latest papers are added to the duplicate-exclusion set.
- The script then selects classic papers, excluding all historical records and
  the latest papers from the same run.
- `daily` mode automatically reads previous DOI/title keys from Obsidian
  and prior official outputs. Passing `--auto-exclude-existing` is
  still acceptable for readability.

Recommended manual command:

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

Replace `YYYY-MM-DD` with the actual run date. For automation prompts, ask the
agent to use the current date instead of hard-coding a stale date.

## Full Automation Prompt

Prefer `references/executable-prompt.md` for the current full prompt. The
automation prompt there includes preflight questions, venue distribution rules,
deep PDF-reading summaries, Obsidian paths, and email consistency
requirements.

Use this compact prompt only when the user has already confirmed all defaults:

```text
调用 $literature-radar，按 references/executable-prompt.md 的 Daily Automation Setup Prompt 创建每日自动文献雷达。

自动化名称：文献雷达每日任务
工作目录：<PROJECT_ROOT>
运行频率：每天中国时间早上 8:00
时区：Asia/Shanghai

默认关键词：
金融时序、金融时序多智能体、通用时序、图学习、LLM/Foundation Model、预测、异常检测、数据挖掘、信息检索、机器学习、统计/运筹/金融期刊。

默认输出：
Obsidian = <OBSIDIAN_ROOT>\每日自动爬取\YYYY-MM-DD
output = <PROJECT_ROOT>\outputs\literature-radar
Email = <PRIMARY_RECIPIENT>, <SECONDARY_RECIPIENT>（单封多收件人）
```

## Short One-Off Prompt

Use this when the user wants to run the workflow now, not schedule it:

```text
调用 $literature-radar，按 references/executable-prompt.md 的 One-Off Run Prompt 执行一次。
默认主题使用全量范围：金融时序、金融时序多智能体、通用时序、图学习、LLM/Foundation Model、预测、异常检测、数据挖掘、信息检索、机器学习、统计/运筹/金融期刊。
默认 15 篇：11 latest + 4 classic。
必须是已接收、early accepted、proceedings、early-access、online-first 或已发表论文；不能选 rejected、submitted-only 或 under review。
必须包含 CCF-A 会议、非 ACM CCF-A/AI/ML 会议、CCF-A/CAS Top 期刊；不能全部来自 ACM/KDD。
每篇必须下载/读取 PDF 后写中文精读，长度至少为短版摘要的 5 倍。Gmail 正文使用结构化 `邮件执行摘要.md`，完整内容放在自包含交互 HTML、阅读版 PDF 和 Obsidian Markdown 中；邮件必须附带 `文献雷达阅读版.pdf`。
```

## Windows Task Scheduler Alternative

If Codex automation is unavailable, install a local Windows scheduled task.
Windows Task Scheduler uses the machine's local OS time. For China-time
delivery, prefer Codex automation with timezone `Asia/Shanghai`; only use this
fallback when the Windows machine's local time is acceptable.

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

This path can run locally, but Gmail connector delivery is better handled by a
Codex automation because connector tools are available inside Codex.

## Preflight Checklist

Before relying on the automation:

- The Obsidian vault path exists.
- Gmail connector sends one message to all configured recipients; do not split
  recipients into separate messages.
- Codex automation timezone is `Asia/Shanghai`, not the local development
  machine timezone.
- The first run is checked manually to confirm venue distribution, PDF-based
  summary depth, and email/Markdown consistency.
