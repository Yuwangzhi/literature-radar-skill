# 文献雷达报告规范

Use this file before rendering `digest.md`, Obsidian `文献雷达汇报.md`,
`文献雷达交互报告.html`, or `邮件执行摘要.md`.

## Non-Negotiable Output Rules

1. Write the report and email in Chinese.
2. Use the exact Obsidian `邮件执行摘要.md` as the Gmail body file. Keep it
   concise and structured: run overview, priority distribution, top three
   papers, and blockers. Attach the complete interactive HTML, print-friendly `文献雷达阅读版.pdf`, and canonical Markdown report.
3. Emphasize important fields with Markdown bold:
   - paper titles: `**Title**`
   - venues/journals: `**Venue**`
   - buckets: `**CCF-A**`, `**CAS Top/Q1/Q2**`, `**accepted official version**`
   - PDF links.
4. Separate every paper with `---`. Do not let papers visually merge.
5. The daily report must be readable standalone; per-paper cards are secondary.

## Research Priority

Rank eligible accepted/published papers in this order, without relaxing venue
quality or diversity rules:

1. `P0` finance x multi-agent / agentic quantitative.
2. `P1` finance / FinLLM / alpha / portfolio / risk / execution.
3. `P2` transferable general multi-agent methods.
4. `P3` financial time-series and general time-series support.

Prefer papers connecting at least two stages of the finance-agent pipeline.

## Interactive HTML and Reading PDF

`文献雷达交互报告.html` must be self-contained and work offline. Include:

- full-text search, priority/status filters, sorting, and expand/collapse
- favorites and reading states
- a per-paper comment box stored in browser local storage
- Markdown and JSON comment export
- links to official pages and local PDFs
- no external CDN or analytics dependency

Generate `文献雷达阅读版.pdf` from the same HTML with print CSS: summary-first cover, fully expanded paper sections, no controls/comment boxes, A4 pagination, and readable typography. Keep `文献批注.md` beside the HTML as the durable Obsidian note. Browser local
storage is only a convenience layer and must not be presented as durable sync.

## Required Daily Overview

The report starts with:

- `# 文献雷达汇报 - YYYY-MM-DD`
- a compact Chinese run summary
- an accepted-only note: selected papers are accepted, early accepted,
  proceedings, early-access, online-first, or published; rejected,
  submitted-only, and under-review papers are excluded
- a table with columns:
  `# | 论文 | Venue/Journal | Bucket | 年份 | PDF | 为什么入选`
- a venue distribution note:
  - CCF-A conferences used
  - non-ACM CCF-A conferences used
  - journals used
  - explicit coverage status for NIPS/NeurIPS, WWW/The Web Conference, ICML,
    ICLR, and the weekday-focus venues (for example TKDE/TNNLS on journal-focus
    days)
  - arXiv discovery-only count, if any unresolved arXiv candidates were audited
  - any unmet diversity requirement and reason

## Required Per-Paper Sections

Each paper section must use:

```markdown
---

## Paper N | **Title**

**标签**：**CCF-A** / **CAS Top/Q1/Q2** / **accepted official version**；latest/classic

### 元数据
...

### 中文摘要
...

### 核心创新
...

### 方法细节
...

### 实验设置
...

### 主要结论
...

### 局限性
...

### 对我未来工作的启发
...

### 可延伸 Future Work
...

### 和我课题的关系
...
```

## Depth Requirement

For each selected paper, read the PDF text before writing the full summary.
Inspect at minimum:

- Abstract
- Introduction
- Related Work / Background when available
- Method / Model / Framework
- Experiments / Datasets / Metrics
- Results / Ablation / Analysis
- Conclusion / Limitations / Future Work

The per-paper write-up must be at least five times more detailed than a short
metadata summary. Target 1200-2000 Chinese characters per paper when the PDF is
available. Do not use filler. Expand by explaining:

- the exact research problem and why it matters
- what the model/framework actually changes compared with prior work
- input features, architecture, training target, loss/objective, and inference
  setup when available
- datasets, markets/domains, horizons, metrics, and baselines
- main empirical takeaways and ablation findings
- limitations, assumptions, robustness concerns, and deployment caveats
- concrete future work ideas for financial time series, graph learning,
  foundation models, risk control, portfolio construction, or anomaly detection
- how the paper can inform the user's future paper/model/experiment design

If the PDF cannot be downloaded or parsed, do not pretend to have read it.
Write `未能阅读全文` and explain the blocker, then provide only metadata-level
notes plus a follow-up plan.

## Style Requirements

- Use concise but substantive paragraphs, not one-line placeholders.
- Avoid generic statements like `需要人工复核` after the PDF has been read.
- Use bullet lists only when they improve scanning; dense paragraphs are fine
  for detailed explanation.
- Keep all PDF links visible.
- Do not reuse generic method, experiment, inspiration, or future-work
  paragraphs across papers. When the PDF is readable, include paper-specific
  datasets, horizons, baselines, quantitative results, ablations, and threats
  to validity.
- Do not present arXiv-only papers as selected default report items. If an
  arXiv record is mentioned only as an unresolved lead, label it as
  `**arXiv discovery-only, not selected**`.
