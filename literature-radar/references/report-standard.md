# Report Standard for Literature Radar

Use this file before rendering `digest.md`, Obsidian `文献雷达汇报.md`, or an
email body.

## Non-Negotiable Output Rules

1. Write the report and email in Chinese.
2. Use the exact Obsidian `文献雷达汇报.md` as the Gmail body file. The email
   body must not be a shorter rewrite.
3. Emphasize important fields with Markdown bold:
   - paper titles: `**Title**`
   - venues/journals: `**Venue**`
   - buckets: `**CCF-A**`, `**CAS Top/Q1/Q2**`, `**accepted official version**`
   - PDF links.
4. Separate every paper with `---`. Do not let papers visually merge.
5. The daily report must be readable standalone; per-paper cards are secondary.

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
- concrete future work ideas for time series, graph learning,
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
- Do not present arXiv-only papers as selected default report items. If an
  arXiv record is mentioned only as an unresolved lead, label it as
  `**arXiv discovery-only, not selected**`.


