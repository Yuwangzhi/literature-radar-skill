# Executable Prompt for Literature Radar

Use this prompt when the user wants to run or schedule the literature radar
from any project folder. The prompt must not hard-code the research domain.
The user supplies a broad scope; the agent expands related keywords and venue
queries from that scope.

## Universal Invocation Prompt

```text
调用 $literature-radar，帮我运行或配置一个中文文献雷达。这个 prompt 可以在任意项目目录调用；不要假设当前项目主题就是固定领域，也不要把主题写死成某一个方向。

如果我已经给出 scope、发送时间、发送频率、数量、venue 偏好、输出目录或邮箱，就直接使用；如果缺少关键信息，请先用中文给我 2-3 套具体方案让我选择，尽量少让我输入数字和长文本。

必须先确认或采用默认值的信息：
1. 领域 scope：让我用一句话给出大概方向；你需要自动扩展相近关键词、同义表达、任务类型、数据类型和方法关键词，再按 venue group 生成检索 query。
2. 运行方式：一次性运行，还是创建/更新定时任务。
3. 发送时间与频率：默认每天中国时间 08:00（时区 `Asia/Shanghai`）；也可以改成工作日、每周或指定时区/频率。
4. 文献数量：默认每天 15 篇，即 11 篇 latest + 4 篇 classic；如果我要求其他数量，你需要给出合理的 latest/classic 拆分。
5. venue 偏好：默认混合；给我可选方案：
   - 混合均衡：CCF-A 会议 + 非 ACM AI/ML/NLP 会议 + CCF-A/CAS Top 期刊。
   - 会议优先：更多 CCF-A 会议，仍保留至少若干期刊。
   - 期刊优先：更多 CAS Top/Q1/Q2 或 CCF-A 期刊，仍保留高质量会议。
6. 候选来源清单：必须读取 skill 的 references/venue-targets.md 和 references/venue_targets.toml，并向我简要展示可选来源组：CCF-A 数据/检索/数据库会议、CCF-A AI/ML/NLP 会议、CCF-A 期刊、CAS Top/Q1/Q2 期刊、arXiv 发现线索。
7. 输出位置：Obsidian 默认写入 `<OBSIDIAN_ROOT>/每日自动爬取/YYYY-MM-DD`；output 默认写入当前项目下的 `outputs/literature-radar`，除非我指定其他路径。
8. Email：默认用 Gmail 单封发送给所有已配置收件人。邮件正文使用本次生成的精简 `邮件执行摘要.md`，附件包含 `文献雷达交互报告.html`、`文献雷达阅读版.pdf`、`文献雷达汇报.md`、`candidates.json` 及容量允许范围内的原始 PDF。多个收件人不能拆成多封。

执行硬规则：
1. 必须使用 literature-radar skill；先读取 SKILL.md、references/daily-literature-workflow.md、references/venue-targets.md、references/venue_targets.toml、references/report-standard.md。
2. 只选择已接收、early accepted、proceedings、early-access、online-first 或已发表论文。不要选择 rejected、withdrawn、retracted、submitted-only、under review 或只停留在 arXiv 且没有接收证据的论文。
3. 检索必须按 venue group 分布式执行，不能只用一个宽泛 query，不能只集中在 ACM/KDD，也不能漏掉非 ACM CCF-A 会议和期刊组。
4. 默认优先级：CCF-A accepted/official version -> CAS Top/Q1/Q2 accepted/published journal -> accepted arXiv-linked official version only。
5. 默认 15 篇分布（11 latest + 4 classic）：
   - 优先覆盖 **NeurIPS/NIPS**、**WWW/The Web Conference**、**ICML**、**ICLR**（有 accepted/official 候选时至少各 1 篇），并结合工作日 venue 轮换权重，同时包含非 ACM CCF-A 会议与期刊来源，单个 venue 默认不超过 2 篇。
   - 如果候选不足以满足分布，报告必须列出尝试过的 venue queries 和不足原因，不要默默用同一 venue 填满。
6. 下载或获取每篇论文 PDF。能下载则阅读全文；不能下载则保留 DOI/官方链接并标注“未能阅读全文”。
7. 每篇论文必须基于 PDF 正文写中文精读，不允许只用元数据。至少阅读 Abstract、Introduction、Method、Experiments、Results、Conclusion/Limitations。
8. 每篇论文至少包含：中文摘要、核心创新、方法细节、实验设置、主要结论、局限性、对我未来工作的启发、可延伸 Future Work、和我课题的关系。
9. PDF 可读时，每篇目标 1200-2000 中文字（不少于短版摘要的 5 倍）；不要写空泛模板。
10. Markdown、HTML、PDF 与邮件格式要求：
    - 论文标题、venue/journal、bucket、PDF 链接用 Markdown 加粗；每篇论文之间用 `---` 分隔。
    - 顶部有总览表、accepted-only 说明和 venue 分布说明。
    - 同步生成离线自包含 `文献雷达交互报告.html`、打印版 `文献雷达阅读版.pdf`、Obsidian `文献雷达汇报.md`、`文献批注.md` 与 `邮件执行摘要.md`。
    - 邮件正文使用同一份 `邮件执行摘要.md`，不发送过时内容。
11. 完成后用中文报告：Obsidian 汇报路径、output 项目目录、PDF 数量、Gmail message id、venue 分布是否满足要求、哪些论文未能阅读全文及原因。
```

## One-Off Run Shortcut

```text
调用 $literature-radar，按 references/executable-prompt.md 的 Universal Invocation Prompt 执行一次。

我的 scope 是：<用一句话描述研究方向、任务或关键词>。
默认数量 15 篇（11 latest + 4 classic），默认混合 venue，必须 accepted-only，输出到当前项目 outputs/literature-radar，并写入 Obsidian 每日自动爬取/YYYY-MM-DD；用 Gmail 单封发给所有已配置收件人（正文用邮件执行摘要，附交互 HTML、阅读版 PDF、汇报 Markdown、candidates.json 与可用 PDF）。
```

## Daily Automation Shortcut

```text
调用 $literature-radar，按 references/executable-prompt.md 的 Universal Invocation Prompt 创建或更新每日自动文献雷达。

请先和我确认：
- scope：我给一个大方向，你扩展关键词。
- 时间：默认每天中国时间 08:00，时区 `Asia/Shanghai`。
- 频率：默认每天。
- 数量：默认 15 篇（11 latest + 4 classic）。
- venue 偏好：混合均衡 / 会议优先 / 期刊优先。
- 输出：Obsidian `<OBSIDIAN_ROOT>/每日自动爬取/YYYY-MM-DD`，output 默认当前项目 `outputs/literature-radar`。
- Email：默认单封发给所有已配置收件人（正文使用 `邮件执行摘要.md`，附交互 HTML、阅读版 PDF、完整 Markdown 与可用 PDF）。

确认后再创建/更新定时任务。
```
