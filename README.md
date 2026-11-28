# 文献雷达（Literature Radar）

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

面向研究工作的 Codex Skill：按顶会/顶刊分组发现已接收或已发表论文，优先下载官方 PDF，生成中文精读、离线交互 HTML、阅读版 PDF、Obsidian 笔记与精简邮件执行摘要。

![文献雷达交互报告](docs/literature-radar-dashboard.png)

> **适用环境**：需要 **Python 3.11+**（使用标准库 `tomllib`）。完整流程（含官方出版商 PDF 浏览器下载与 Windows 定时任务）在 **Windows + Microsoft Edge** 上验证；仅使用元数据检索、Markdown/HTML 报告和阅读版 PDF 打印时可配合 Chromium 运行。

## 核心能力

- **Accepted-only**：只纳入 accepted、proceedings、early-access、online-first 或正式发表论文；arXiv 默认仅作发现线索，不直接入选。
- **Venue 均衡检索**：按 CCF-A 数据/检索/数据库、AI/ML/NLP、CCF-A/CAS Top 期刊等 venue group 分布式生成 query，并限制单 venue 入选数量；默认优先覆盖 NeurIPS、WWW、ICML、ICLR。
- **可替换研究范围**：内置金融 × 多智能体 preset，可在 `config.local.toml` 或对话/CLI 中替换为任意研究主题。
- **基于全文 PDF 的中文精读**：读取 Abstract、Introduction、Method、Experiments、Results、Conclusion/Limitations 后输出结构化中文精读；无法获取或解析 PDF 时明确标注“未能阅读全文”及原因，不拿摘要冒充全文。
- **三层阅读产物**：`邮件执行摘要.md` 用于快速扫读；`文献雷达阅读版.pdf` 适合附件与连续阅读；`文献雷达交互报告.html` 完全离线（无 CDN），支持搜索、筛选、排序、收藏、阅读状态与逐篇批注导入导出。
- **Obsidian 归档**：日报、交互 HTML、阅读版 PDF、持久化批注文件与运行数据按日期写入同一目录。

## 安装与依赖

### 1. 安装 Skill 到 Codex

```powershell
git clone https://github.com/Yuwangzhi/literature-radar-skill.git
cd literature-radar-skill
Copy-Item -Recurse -Force .\literature-radar "$HOME\.codex\skills\literature-radar"
```

重启或刷新 Codex，使 Skill 列表重新加载（macOS/Linux 可改为 `cp -R ./literature-radar ~/.codex/skills/literature-radar`）。

### 2. 安装 Python 依赖

需要 **Python 3.11+**。安装 PDF 解析（`PyMuPDF`）与浏览器下载/打印（`playwright`）：

```powershell
python -m pip install -r .\requirements.txt
# 若用于打印阅读版 PDF（使用 Chromium）
python -m playwright install chromium
# 若在 Windows 使用本机 Edge 持久化配置下载出版商 PDF，确保本机已安装 Microsoft Edge
```

### 3. 本地配置

```powershell
Copy-Item .\literature-radar\config.example.toml .\config.local.toml
```

重点配置项：

- `[search].topics`：研究主题、任务和关键词。
- `[search].latest_limit` / `classic_limit`：默认每日 15 篇（11 latest + 4 classic）。
- `[venue_targets]`：指向 `references/venue_targets.toml` 的机器可读 venue 规则。
- `[crossref].mailto`（或环境变量 `REF_DOWNLOADER_MAILTO`）：Crossref polite pool 联系邮箱。
- `[institution]`：可选校园网/机构 SSO 跳转识别规则；纯公开网络可留空。
- SMTP 环境变量（`LITRADAR_SMTP_HOST` / `PORT` / `USER` / `PASSWORD` / `FROM`）：仅在不使用 Gmail connector 时需要。

不要将 `config.local.toml`、凭据、浏览器 profile 或个人 Obsidian 路径提交到 Git 仓库。

## 在 Codex 中使用

安装后，直接在 Codex 对话里用自然语言触发（完整模板见 [executable-prompt.md](literature-radar/references/executable-prompt.md)）：

- **一次性运行**：
  > 调用 `$literature-radar`，帮我跑一次文献雷达，研究方向是「多模态大模型的长视频理解」，默认 15 篇混合顶会顶刊，accepted-only，输出到当前目录。
- **设置每日定时任务**：
  > 调用 `$literature-radar`，按 `references/daily-automation-guide.md` 帮我配置每天中国时间 08:00 的自动文献雷达，先和我确认研究范围、输出路径和收件人。

## 手动命令行运行

也可以直接调用脚本（下载出版商 PDF 前请先关闭所有 Edge 窗口，避免 profile 锁冲突）：

```powershell
python .\literature-radar\scripts\literature_radar.py `
  --config .\config.local.toml `
  --mode daily `
  --days 1095 `
  --latest-limit 11 `
  --classic-limit 4 `
  --per-topic 120 `
  --auto-exclude-existing `
  --output-dir .\outputs\literature-radar `
  --project-name "YYYY-MM-DD" `
  --obsidian-root "<OBSIDIAN_ROOT>" `
  --obsidian-date "YYYY-MM-DD" `
  --download `
  --auto
```

支持的 4 种运行模式：

- `daily`：默认日报，按 `latest + classic` 配额选取，自动排除 Obsidian 与历史输出中的重复论文。
- `latest`：仅选近期正式论文。
- `classic`：通过主题相关性过滤的高影响基础论文。
- `balanced`：合并 latest 与 classic 候选后去重。

## 输出结构

```text
<output>/<YYYY-MM-DD>/
├── candidates.json              候选论文与官方链接
├── refs_raw.json                ref-downloader 输入
├── refs_validated.json          DOI 校验结果
├── digest.md                    精简汇总
├── download_report.csv          逐篇 PDF 下载状态
├── 文献雷达汇报.md              Obsidian 长期可检索的完整中文精读
├── 邮件执行摘要.md              邮件正文（结果概览、主题分布、Top 3 与阻塞项）
├── 文献雷达交互报告.html        自包含离线交互与批注页面
├── 文献雷达阅读版.pdf           由交互 HTML 打印生成的阅读版 PDF
├── 文献批注.md                  持久化批注入口（可合并 HTML 导出的批注）
└── pdfs/                        下载到的原始论文 PDF
```

## 邮件与自动化

推荐通过 Codex automation 每天按目标时区（默认 `Asia/Shanghai` 08:00）运行，并优先使用 Gmail connector：

1. 邮件正文直接使用本次生成的 `邮件执行摘要.md`。
2. 附件至少包含 `文献雷达交互报告.html`、`文献雷达阅读版.pdf`、`文献雷达汇报.md` 和 `candidates.json`，在附件容量允许时附带原始 PDF。
3. 多个收件人放在同一封邮件的 `To` 列表，不拆成多封；同一天只保留一个定时任务来源（Codex automation 与 Windows Task Scheduler 二选一）。

SMTP 模式支持重复传入 `--email-to`（或逗号/分号分隔）：

```powershell
python .\literature-radar\scripts\literature_radar.py `
  --email-to "owner@example.com" `
  --email-to "second@example.com"
```

纯本地 Windows 定时任务辅助脚本：

```powershell
& .\literature-radar\scripts\install_daily_task.ps1 `
  -Time "08:00" `
  -OutputDir ".\outputs\literature-radar" `
  -ObsidianRoot "<OBSIDIAN_ROOT>" `
  -Mode "daily" `
  -LatestLimit 11 `
  -ClassicLimit 4 `
  -Download `
  -Auto
```

## 报告规范

每篇全文可读的论文至少包含：中文摘要、核心创新、方法细节、实验设置、主要结论、局限性、对未来工作的启发、可延伸 Future Work 与研究课题关系。详见 [report-standard.md](literature-radar/references/report-standard.md)。

## 开发与验证

运行测试需额外安装 `pytest`（`python -m pip install pytest`）：

```powershell
python -m py_compile .\literature-radar\scripts\literature_radar.py
pytest -q .\literature-radar\tests
```

发布前应扫描个人路径、邮箱、token、API key 与密码；本仓库不包含用户凭据、浏览器 cookie 或机构访问凭证。

## 许可证

[MIT License](LICENSE)。基于 `ref-downloader` 的组件保留其 MIT 许可说明，见 [ref-downloader-MIT-LICENSE.txt](literature-radar/references/ref-downloader-MIT-LICENSE.txt)。
