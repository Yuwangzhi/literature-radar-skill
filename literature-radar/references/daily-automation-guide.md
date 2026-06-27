# Literature Radar Daily Automation Guide

## Purpose

Use this guide when setting up or explaining the user's daily literature radar.
The normal daily output is:

- 7 latest eligible papers.
- 3 classic eligible papers.
- No repeats against Obsidian or prior official outputs.
- Prefer official published versions from DOI, publisher, journal, conference,
  PMLR, ACM, IEEE, Springer, Elsevier, Wiley, and similar official pages.
- Use arXiv only as a discovery clue; do not select arXiv-only, rejected,
  submitted-only, or under-review papers in the default daily report.
- Write the date folder in Obsidian and send the same digest by Gmail.

## Default Search Keywords

The default topic list is intentionally focused on the user's research area:

```text
time series forecasting graph neural network
time series large language model
temporal event prediction graph model
time series forecasting foundation model
time series forecasting large language model
time series representation learning
spatio-temporal graph forecasting
multivariate time series foundation model
```

When changing the research scope, replace only the topic list. Keep the
remaining rules unchanged unless the user explicitly changes the workflow.

## Daily Run Behavior

The daily command should use `--mode daily`. In this mode:

- The latest-paper quota defaults to `--latest-limit 7`.
- The classic-paper quota defaults to `--classic-limit 3`.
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

自动化名称：Literature Radar Daily
工作目录：<PROJECT_ROOT>
运行频率：每天早上 8:00

默认关键词：
用户指定领域的时序、通用时序、图学习、LLM/Foundation Model、预测、异常检测、数据挖掘、信息检索、机器学习、统计/运筹/目标领域期刊。

默认输出：
Obsidian = <OBSIDIAN_ROOT>\每日自动爬取\YYYY-MM-DD
output = <PROJECT_ROOT>\outputs\literature-radar
Email = me
```

## Short One-Off Prompt

Use this when the user wants to run the workflow now, not schedule it:

```text
调用 $literature-radar，按 references/executable-prompt.md 的 One-Off Run Prompt 执行一次。
默认主题使用全量范围：用户指定领域的时序、通用时序、图学习、LLM/Foundation Model、预测、异常检测、数据挖掘、信息检索、机器学习、统计/运筹/目标领域期刊。
默认 10 篇：7 latest + 3 classic。
必须是已接收、early accepted、proceedings、early-access、online-first 或已发表论文；不能选 rejected、submitted-only 或 under review。
必须包含 CCF-A 会议、非 ACM CCF-A/AI/ML 会议、CCF-A/CAS Top 期刊；不能全部来自 ACM/KDD。
每篇必须下载/读取 PDF 后写中文精读，长度至少为短版摘要的 5 倍，并用同一份 Obsidian MD 作为 Gmail 正文。
```

## Windows Task Scheduler Alternative

If Codex automation is unavailable, install a local Windows scheduled task:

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

This path can run locally, but Gmail connector delivery is better handled by a
Codex automation because connector tools are available inside Codex.

## Preflight Checklist

Before relying on the automation:

- The Obsidian output path exists.
- Gmail connector is connected to `your.email@example.com`.
- The first run is checked manually to confirm venue distribution, PDF-based
  summary depth, and email/Markdown consistency.


