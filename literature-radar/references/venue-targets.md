# Venue Targets for Literature Radar

本文件是文献雷达的人工可读来源清单；脚本使用同目录下的
`venue_targets.toml` 作为机器可读版本。每日自动爬取必须先加载该清单，
再按 venue group 生成检索 query，不能只靠临时关键词，也不能集中在单一
会议或期刊。

## Provenance

- CCF 官方目录：https://www.ccf.org.cn/Academic_Evaluation/By_category/
- CCF 数据库/数据挖掘/内容检索：https://www.ccf.org.cn/Academic_Evaluation/DM_CS/
- CCF 交叉/综合/新兴：https://www.ccf.org.cn/Academic_Evaluation/Cross_Compre_Emerging/
- 中科院分区表官网：https://www.fenqubiao.com/
- 2025 CAS Top 参考表只作为辅助校验，不作为唯一真值。

## Selection Policy

1. 优先级：`CCF-A accepted/official version -> CAS Q1/Q2 Top accepted/published journal -> accepted arXiv-linked official version only`。
2. accepted-only 是硬规则：不能选择 rejected、withdrawn、retracted、
   submitted-only 或 under-review 论文。候选必须有 accepted、early accepted、
   proceedings、early-access、online-first、DOI/publisher 或官方 venue 证据。
3. arXiv 只作为发现线索：若找到正式会议/期刊版本，必须替换为正式版本；
   若没有正式接收/发表证据，默认日报不选入。
4. 多样性：当候选足够时，每日 10 篇至少覆盖 4 个不同 venue/source family，
   同一 venue 最多 2 篇，同一 publisher family（例如 ACM DL/KDD）不能占满。
5. 默认 10 篇日报硬配额：
   - latest 7 篇中必须至少 2 篇 CCF-A 数据挖掘/检索/数据库会议：
     KDD、WWW/The Web Conference、SIGIR、SIGMOD、VLDB、ICDE 等。
   - latest 7 篇中必须至少 2 篇 CCF-A AI/ML/NLP 会议：
     AAAI、IJCAI、ICML、ICLR、NeurIPS/NIPS、ACL、EMNLP 等；不能只用
     ACM/KDD 系列填满。
   - latest 7 篇中必须至少 3 篇 CCF-A 或 CAS Top/Q1/Q2 期刊：
     TKDE、TNNLS、IEEE TBD、TPAMI、TAI、IJF、JOF、Information Sciences、
     ESWA、KBS、Pattern Recognition 等。
   - classic 3 篇优先覆盖 1 篇期刊、1 篇 AI/ML/NLP 会议、1 篇数据/检索/数据库会议。
6. 如果当天候选不足以满足上述配额，报告必须列出已尝试的 venue queries，
   并说明哪个 venue/category 缺口没有满足。
7. 检索必须按组运行，例如：
   - `KDD + time series`
   - `WWW/The Web Conference + temporal prediction`
   - `ICDE + time series`
   - `AAAI + multivariate time series`
   - `ICML + time-series uncertainty`
   - `ICLR + time series foundation model`
   - `NeurIPS + time series forecasting`
   - `International Journal of Forecasting + deep forecasting`
   - `TKDE + graph time series`
   - `TNNLS + multivariate time series forecasting`
   - `TPAMI + time series representation learning`
   - `IEEE TBD + time series big data`

## Current-Year Rule

Use all official papers available up to the run date. For example, on
2026-06-27, include 2026 accepted, proceedings, early-access, online-first, or
publisher-indexed papers when official metadata exists. Do not stop at 2025
unless 2026 candidates are unavailable or irrelevant.

## CCF-A Conferences

- KDD / ACM SIGKDD
- WWW / The Web Conference
- SIGIR
- SIGMOD
- VLDB
- ICDE
- ICML
- NeurIPS
- ICLR
- ACL
- EMNLP
- AAAI
- IJCAI

## CCF-A Journals

- IEEE TKDE
- ACM TOIS
- ACM TKDD
- ACM TIST
- JMLR
- IEEE TPAMI
- IEEE TNNLS
- IEEE TAI
- Artificial Intelligence
- ACM Computing Surveys

## CAS Q1/Q2 Top Journals

- ACM Computing Surveys
- IEEE TKDE
- IEEE TNNLS
- IEEE TAI
- IEEE TBD
- Information Sciences
- Expert Systems with Applications
- Knowledge-Based Systems
- Pattern Recognition
- Neural Networks
- Neurocomputing
- International Journal of Forecasting
- Journal of Forecasting
- Decision Support Systems
- European Journal of Operational Research
- Omega
- Management Science
- Operations Research

## arXiv Fallback

arXiv 只用于发现近期高相关线索。默认日报不选择 arXiv-only、
submitted-only、rejected 或 under-review 论文；只有能找到 accepted/official
venue 证据时，才可以使用对应正式版本进入日报。


