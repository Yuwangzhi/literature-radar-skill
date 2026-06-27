# Literature Radar Skill

`literature-radar` 是一个 Codex skill，用于按 venue 均衡发现已接收或已发表论文，下载 PDF，生成中文精读报告，归档到 Obsidian 兼容 Markdown，并在需要时发送同一份报告邮件。

本仓库是公开版，已做匿名化处理：

- 不包含个人路径、Obsidian vault 名称、邮箱、用户名、API key、token 或浏览器凭据。
- 不硬编码私有研究方向，默认检索词只提供通用时序数据示例。
- 用户应在运行时提供自己的 scope，或在本地配置文件中修改 topic。
- arXiv 默认只作为发现线索；最终入选论文必须有 accepted、early-access、proceedings、DOI/publisher 或官方 venue 证据。

## 仓库结构

```text
literature-radar-skill/
├── README.md
├── LICENSE
└── literature-radar/
    ├── SKILL.md
    ├── config.example.toml
    ├── agents/
    ├── references/
    ├── scripts/
    └── tests/
```

## 安装

把 skill 目录复制到 Codex 的 skills 目录：

```powershell
Copy-Item -Recurse -Force .\literature-radar "$HOME\.codex\skills\literature-radar"
```

然后重启或刷新 Codex，让 skill 列表重新加载。

## 本地配置

从示例配置创建一个本地配置文件：

```powershell
Copy-Item .\literature-radar\config.example.toml .\config.local.toml
```

根据自己的环境修改：

- `[search].topics`：研究范围、关键词或任务方向。
- `crossref.mailto` 或环境变量 `REF_DOWNLOADER_MAILTO`：Crossref polite pool 邮箱。
- 机构访问或 SSO 相关提示：只写本地需要的信息，不要提交。
- SMTP 环境变量：仅在不用 Gmail connector、改用 SMTP 时配置。

不要提交 `config.local.toml`。

## 一次性运行

```powershell
python .\literature-radar\scripts\literature_radar.py `
  --config .\config.local.toml `
  --mode daily `
  --days 30 `
  --latest-limit 7 `
  --classic-limit 3 `
  --output-dir .\outputs\literature-radar `
  --project-name "YYYY-MM-DD" `
  --download `
  --auto
```

如果需要写入 Obsidian，追加：

```powershell
--obsidian-root "<OBSIDIAN_ROOT>" --obsidian-date "YYYY-MM-DD"
```

## 定时运行

Windows Task Scheduler 辅助脚本：

```powershell
& .\literature-radar\scripts\install_daily_task.ps1 `
  -Time "08:00" `
  -OutputDir ".\outputs\literature-radar" `
  -ObsidianRoot "<OBSIDIAN_ROOT>" `
  -Mode "daily" `
  -LatestLimit 7 `
  -ClassicLimit 3 `
  -Download `
  -Auto
```

如果使用 Codex automation，请在 automation prompt 中明确时区，例如 `Asia/Shanghai`，并要求每次运行都生成同一份 Obsidian Markdown 和邮件正文。

## 推荐调用提示词

```text
调用 $literature-radar，帮我运行或配置一个中文文献雷达。

我的 scope 是：<用一句话描述研究方向、任务或关键词>。
默认数量 10 篇，7 latest + 3 classic；默认混合 venue；必须 accepted-only；输出到当前项目 outputs/literature-radar；如提供 Obsidian 路径，则写入 每日自动爬取/YYYY-MM-DD；如配置邮箱或连接器，则邮件正文必须使用同一份 Markdown 报告。
```

## 输出要求

日报应包含：

- 顶部中文总览表：论文、venue/journal、bucket、年份、PDF、入选原因。
- accepted-only 说明：排除 rejected、withdrawn、submitted-only、under review 和无接收证据的 arXiv-only 论文。
- venue 分布说明：CCF-A 会议、非 ACM CCF-A 会议、CCF-A/CAS Top 期刊，以及未满足多样性要求时的原因。
- 每篇论文之间用 `---` 分隔。
- 每篇论文包含中文摘要、核心创新、方法细节、实验设置、主要结论、局限性、未来工作和与用户课题的关系。

## 质量检查

运行测试：

```powershell
pytest -q .\literature-radar\tests
python -m py_compile .\literature-radar\scripts\literature_radar.py
```

发布前做一次敏感信息扫描：

```powershell
$secretPattern = @'
gho_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|\bsk-[A-Za-z0-9_-]{20,}|api[_-]?key\s*[:=]\s*['"][^'"]+|secret\s*[:=]\s*['"][^'"]+|password\s*[:=]\s*['"][^'"]+
'@
rg -n -i $secretPattern .
```

预期结果只能是环境变量名称、占位符或文档示例，不能出现真实密钥。

## 许可证

本项目使用 MIT License。仓库中基于 `ref-downloader` 的组件保留其 MIT 许可说明，见 `literature-radar/references/ref-downloader-MIT-LICENSE.txt`。
