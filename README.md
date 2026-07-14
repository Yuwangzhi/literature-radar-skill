# 文献雷达（Literature Radar）

面向研究工作的 Codex Skill：按 venue 分组发现已接收或已发表论文，优先获取官方 PDF，生成中文精读、离线交互 HTML、阅读版 PDF、Obsidian 笔记与邮件执行摘要。

![文献雷达交互报告](docs/literature-radar-dashboard.png)

## 核心能力

- **Accepted-only**：只纳入 accepted、proceedings、early-access、online-first 或正式发表论文；arXiv 默认仅作发现线索。
- **Venue 均衡检索**：按 CCF-A 数据/检索/数据库、AI/ML/NLP、CCF-A/CAS Top 期刊等 venue group 分布式生成 query，并限制同一 venue 的入选数量。
- **研究优先级**：内置可配置的金融 × 多智能体 preset，也支持在 `config.local.toml` 或 CLI 中替换为任意研究 scope。
- **PDF 深度阅读**：围绕 Abstract、Introduction、Method、Experiments、Results、Conclusion/Limitations 生成结构化中文精读。
- **三层阅读产物**：邮件执行摘要适合快速扫读；PDF 适合连续阅读和打印；HTML 适合检索、筛选、批注与研究管理。
- **Obsidian 归档**：日报、论文卡片、交互 HTML、阅读版 PDF、批注模板和运行数据写入同一日期目录。
- **离线交互**：HTML 不依赖 CDN，支持全文搜索、优先级/阅读状态筛选、排序、展开折叠、收藏、阅读状态、逐篇批注、Markdown/JSON 导入导出。

## 输出结构

```text
<output>/<YYYY-MM-DD>/
├── candidates.json
├── refs_raw.json
├── refs_validated.json
├── digest.md
├── download_report.csv
├── 文献雷达汇报.md
├── 邮件执行摘要.md
├── 文献雷达交互报告.html
├── 文献雷达阅读版.pdf
├── 文献批注.md
└── pdfs/
```

其中：

- `邮件执行摘要.md`：邮件正文，包含本次结果、主题分布、最值得阅读论文和阻塞项。
- `文献雷达交互报告.html`：完整离线阅读与批注界面。
- `文献雷达阅读版.pdf`：由同一份 HTML 的打印样式生成，适合附件、平板阅读和打印。
- `文献雷达汇报.md`：Obsidian 中长期可检索的完整正文。
- `文献批注.md`：持久化批注入口；HTML 中的浏览器批注可导出后合并到这里。

## 安装

```powershell
Copy-Item -Recurse -Force .\literature-radar "$HOME\.codex\skills\literature-radar"
```

重启或刷新 Codex，使 Skill 列表重新加载。

阅读版 PDF 通过 Playwright 调用本机 Chromium/Edge 打印生成；如环境尚未安装 Python Playwright：

```powershell
python -m pip install playwright
python -m playwright install chromium
```

## 配置

```powershell
Copy-Item .\literature-radar\config.example.toml .\config.local.toml
```

重点配置：

- `[search].topics`：研究主题、任务和关键词。
- `[search].latest_limit` / `classic_limit`：最新论文和经典论文数量。
- `[venue_targets]`：venue group 的机器可读规则。
- `crossref.mailto` 或 `REF_DOWNLOADER_MAILTO`：Crossref polite pool 联系邮箱。
- SMTP 环境变量：仅在不使用 Gmail connector 时需要。

`config.local.toml`、凭据、浏览器 profile 和个人 Obsidian 路径不应提交到仓库。

## 一次性运行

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

模式：

- `daily`：默认日报，按 latest + classic 配额选取并自动去重。
- `latest`：近期正式论文。
- `classic`：通过主题相关性过滤后的高影响基础论文。
- `balanced`：合并 latest 与 classic 候选后去重。

## 邮件与自动化

推荐让 Codex automation 每天在目标时区运行一次，并优先使用 Gmail connector：

1. 邮件正文使用同一份 `邮件执行摘要.md`。
2. 至少附带 `文献雷达交互报告.html`、`文献雷达阅读版.pdf`、`文献雷达汇报.md` 和 `candidates.json`。
3. 在 Gmail 附件容量允许时继续附带论文原始 PDF。
4. 多个收件人使用同一封邮件的 `To` 列表，不要为每个收件人分别发送。
5. 同一日期只保留一个活动任务和一封主邮件，避免 Windows Task Scheduler 与 Codex automation 重复触发。

SMTP 路径支持重复传入 `--email-to`，也支持逗号或分号分隔：

```powershell
python .\literature-radar\scripts\literature_radar.py `
  --email-to "owner@example.com" `
  --email-to "second@example.com"
```

Windows Task Scheduler 辅助脚本仍可用于纯本地场景：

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

每篇论文至少包含：

- 中文摘要
- 核心创新
- 方法细节
- 实验设置
- 主要结论
- 局限性
- 对未来工作的启发
- 可延伸 Future Work
- 与研究课题的关系

PDF 无法获取或解析时，必须明确写出“未能阅读全文”及原因，不能把 metadata 摘要伪装成全文精读。

## 开发与验证

```powershell
python -m py_compile .\literature-radar\scripts\literature_radar.py
pytest -q .\literature-radar\tests
```

发布前应扫描个人路径、邮箱、token、API key 和密码；本仓库不包含用户凭据、浏览器 cookie 或机构访问凭证。

## 许可证

MIT License。基于 `ref-downloader` 的组件保留其 MIT 许可说明，见 `literature-radar/references/ref-downloader-MIT-LICENSE.txt`。
