# CareerOS — AI-Powered Career Agent

**面向求职者的 AI 驱动职业决策与智能求职 Agent。** · *An AI-powered career decision and job search agent with human-in-the-loop execution.*

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/dependencies-zero-brightgreen" alt="Zero dependencies">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT">
  <img src="https://img.shields.io/badge/data-synthetic%20only-orange" alt="Synthetic data only">
</p>

---

## 项目简介 / Introduction

**English.** CareerOS turns job searching into a repeatable, auditable system. A natural-language Job Goal becomes a structured Job Profile; postings are discovered, analyzed, and scored against the candidate with a **public, explainable match formula**; resumes are repositioned per posting under a **Fact Lock that makes fabrication a test failure**; applications move through a **strict pipeline state machine** whose final step is a **Confirmation Gate — nothing is ever auto-submitted**. Every decision is recorded in an append-only Career Memory event log, and the agent's own output is measured by four golden-set evaluation suites.

**中文.** CareerOS 把求职变成一套可重复、可审计的系统：自然语言求职目标 → 结构化 Job Profile；岗位发现、JD 分析后，用**公开可解释的匹配公式**对候选人逐条打分；简历按岗位重写定位，受 **Fact Lock（事实锁）**约束——虚构学历/经历/技能/成果会直接触发校验失败；申请在**严格的流水线状态机**中流转，最后一步是**确认关口——AI 永远不会替你自动提交**。每一步决策都写入只追加的 Career Memory 事件日志，Agent 自身产出还有 4 套黄金集评估兜底。

## 项目定位 / Project Overview

**English.** CareerOS is an **agent-native job search system**: a coding agent (or the built-in LLM steps) does the research, writing, and form-filling; a deterministic, zero-dependency Python engine validates every artifact, stamps every score, enforces every state transition, and audits everything. The agent brings flexibility; the engine brings trust.

**中文.** CareerOS 是 **Agent 原生的求职系统**：由编码 Agent（或内置的 LLM 步骤）完成调研、写作与表单填写；确定性、零依赖的 Python 引擎校验每一份产物、计算每一个分数、强制每一次状态流转、审计每一条记录。Agent 负责灵活性，引擎负责可信度。

## 核心功能 / Key Features

| Feature 功能 | Description 说明 |
|---|---|
| 自然语言目标解析 / NL Goal → Job Profile | 求职目标结构化：目标方向、城市、薪资、硬性约束，待用户确认后生效 |
| JD 分析 / JD Analysis | 职责、要求（kind/must-have）、技术栈、关键词、学历与经验要求的结构化提取 |
| 岗位匹配 / Job Matching | 逐条要求给 Verdict + 证据 + 理由，引擎按公开公式计算分数与档位 |
| 简历定位 / Resume Positioning | 按 JD 选经历、定强度（reorder < emphasize < rephrase）、重写子弹点 |
| 证据校验 / Evidence Validation | Fact Lock：每条改写必须链接证据库；实体/数字必须可溯源 |
| 人工审核 / Human Review | 批量审阅（按分数排序），逐条 approve / reject，**禁止无脑海投** |
| 申请队列 / Application Queue | Pending → Review → Approved → Filling → AwaitingSubmit → Submitted 严格状态机 |
| 最终确认关口 / Confirmation Gate | Submitted 只能由用户在 AwaitingSubmit 显式确认，引擎强制执行 |
| 求职记忆 / Career Memory | 只追加事件日志：漏斗、转化率、阻塞复盘、策略报告 |
| 技能差距分析 / Skill Gap Analysis | 跨报告聚合 gap 判定，给出可执行的补强建议 |
| Agent 评估 / Evaluation | jd_parse / matching / fact_consistency / form_filling 四套黄金集，可复现 |
| LLM 客户端 / LLM Client | OpenAI 兼容客户端：超时、重试硬上限、错误分类、密钥脱敏（可选启用） |

## 系统架构 / Architecture

**English.** Two layers behind one contract. `SKILL.md` is the workflow contract; the engine is its enforcer. The agent produces *artifacts*; the engine validates them, stamps scores, runs the stage machine, and keeps the write model. The agent **cannot hand-edit a number or skip a gate** — the engine refuses ([ADR-0001](docs/adr/0001-agent-native-orchestration-with-validation-engine.md)).

**中文.** 一份契约、两层实现：`SKILL.md` 是工作流契约，引擎是执行者。Agent 产出*工件*，引擎校验工件、盖算分数、驱动状态机、维护写模型。Agent **无法手改数字、无法跳过关口**——引擎会拒绝。

```
┌────────────────────────────────────────────────────────────┐
│                        the agent                           │
│  编码 Agent 按 SKILL.md 执行  /  python -m careeros agent   │
│  reads SKILL.md · writes artifacts · asks the user when    │
│  it must not guess (identity, visa, salary, …)             │
└──────────────┬──────────────────────────────▲──────────────┘
               │ artifacts                    │ audit / gates
┌──────────────▼──────────────────────────────┴──────────────┐
│      deterministic engine (careeros, Python 3.11+)         │
│  validate · score · Fact Lock · stage machine · eval       │
└──────┬──────────────────────────────┬──────────────────────┘
       │ engine writes                │ engine reads back
┌──────▼───────────────┐   ┌──────────▼───────────────────────┐
│ CSV read model       │   │ append-only JSONL event log      │
│ dashboard/*.csv      │   │ workspace/career_memory/events   │
└──────────────────────┘   └──────────────────────────────────┘
```

Six architecture decisions, each written up with trade-offs in [docs/adr/](docs/adr/):

| # | Decision 决策 | What it buys 换来什么 |
|---|---|---|
| [0001](docs/adr/0001-agent-native-orchestration-with-validation-engine.md) | **Agent-native orchestration 智能体原生编排.** `SKILL.md` 是工作流契约；确定性引擎校验并强制它 | Agent 的灵活性（读任意网页、填真实表单），且不信任它的算术与自律 |
| [0002](docs/adr/0002-csv-read-model-with-append-only-event-log.md) | **CSV 读模型 + JSONL 事件日志.** CSV 保持人可读（Excel/看板）；日志是写模型 | 可审计；`careeros queue sync` 能暴露两者间的任何分歧 |
| [0003](docs/adr/0003-stdlib-only-engine.md) | **Stdlib-only Python 3.11+ 引擎.** 零第三方依赖 | 无供应链风险，任何环境可跑，CI 零成本 |
| [0004](docs/adr/0004-fact-lock-deterministic-checks-plus-golden-sets.md) | **Fact Lock 事实锁.** 每条定位子弹点必须带证据链接；确定性检查（证据 ID、实体/数字白名单）+ 黄金集评估语义残差 | 禁止虚构学历、经历、技能、公司、项目成果或其他事实——**强制执行，不是口头承诺** |
| [0005](docs/adr/0005-strict-stage-machine-and-confirmation-gate.md) | **严格流水线 + 确认关口.** `Submitted` 只能从 `AwaitingSubmit` 经 `actor=user, decision=confirmed` 到达 | AI 可自动完成分析、匹配、优化和填表；**最终提交必须经过用户明确确认**——机械强制 |
| [0006](docs/adr/0006-synthetic-data-policy.md) | **合成数据政策.** 所有演示/评估数据均为虚构；不做 benchmark 声明 | 仓库自带完整可跑演示，不含任何真人数据 |

## AI Agent Workflow

```
Job Goal (NL) → Job Profile → 岗位发现 Discover → JD 分析 → 匹配评分 Match
→ 简历定位 Positioning → 人工审核 Review → Filling → 确认关口 Confirmation Gate
→ Submitted → 跟进 Follow-up → 求职记忆 Memory → 评估 Evaluate → 复盘 Learn
```

**English.** The agent runs this loop end-to-end; the engine enforces each step by name. Two agent implementations are interchangeable: any coding agent that reads files (Claude Code, Codex CLI, Cursor) following `SKILL.md`, or the built-in LLM steps — `python -m careeros agent profile|jd|match|position` — backed by any OpenAI-compatible endpoint. Both produce the same artifacts; the engine validates them identically.

**中文.** Agent 端到端跑完整个闭环，引擎按步骤名强制每一环。两种 Agent 实现可互换：读文件的编码 Agent（Claude Code、Codex CLI、Cursor）按 `SKILL.md` 执行；或内置 LLM 步骤 `python -m careeros agent profile|jd|match|position`（对接任意 OpenAI 兼容端点）。两者产出同样的工件，引擎校验完全相同。

**每一步的引擎命令 / engine command per step**（详见 [SKILL.md](SKILL.md)）：

| Step | Engine command |
|---|---|
| 1. 初始化 / Initialize | Agent 按 `references/setup-workflow.md` 从 `templates/` 复制模板并创建看板（无独立引擎命令） |
| 2. 目标 → Profile | `careeros profile scaffold --goal "…"` → `profile validate` |
| 3. 岗位发现 / Discover | `careeros queue add-lead --actor agent …` |
| 4. JD 分析 | `careeros jd validate`（`jd keywords` 为无 LLM 基线） |
| 5. 匹配评分 / Match | `careeros match compute`（引擎盖章分数） |
| 6. 简历定位 / Positioning | `careeros positioning`（Fact Lock 检查） |
| 7. 人工审核 / Review | `careeros queue review` → `queue decide --actor user` |
| 8. 填写表单 / Filling | `careeros queue transition --from-stage Approved --to-stage Filling --actor agent` |
| 9. 确认关口 / Gate | `queue transition --from-stage AwaitingSubmit --to-stage Submitted --decision confirmed --actor user` |
| 10. 跟进与记忆 / Follow-up | `queue sync`、`memory events/funnel/strategy` |
| 11. 评估 / Evaluate | `careeros eval all` |
| 12. 复盘 / Learn | `memory gaps` → 更新 automation_rules.csv |

## 核心技术 / Core Technologies

| Layer | Tech | Why |
|---|---|---|
| 引擎 / Engine | Python 3.11+，**纯标准库** | 零依赖、可审计、跨平台（ADR-0003） |
| Agent 协议 | `SKILL.md` + 确定性校验 | Agent 原生编排（ADR-0001） |
| LLM 客户端 | `careeros/llm.py`，OpenAI 兼容（urllib 实现） | 超时、重试硬上限、8 类错误、密钥脱敏；默认 DeepSeek，可换任意端点 |
| 存储 / Storage | CSV（QUOTE_ALL + CRLF）+ JSONL 事件日志 | 人可读读模型 + 只追加写模型（ADR-0002） |
| 看板 / Dashboard | Node.js 原生 HTTP 服务，零 npm 依赖 | 本地可跑，`CAREEROS_DATA_DIR` 切换数据目录 |
| 匹配 / Matching | 加权可解释公式 + must-have 硬门槛 | 同一个报告永远算出同一个分数 |
| 事实锁 / Fact Lock | 证据链接 + 实体/数字白名单 + 黄金集 | 伪造可被测试捕获（ADR-0004） |
| 评估 / Eval | 黄金集 P/R/F1 + MAE | 可复现，非 benchmark（ADR-0006） |

## Human-in-the-loop / 人在环路

**English.** AI may complete analysis, matching, optimization, and form-filling automatically. **Final submission always requires the user's explicit confirmation.** Review is a batch process, not blind mass-applying: every lead is decided one by one (`queue decide`), the engine refuses `actor=agent` on user-only transitions, and `Submitted` is only reachable from `AwaitingSubmit` with `actor=user, decision=confirmed`. A preview screen is not consent — the event log records who confirmed and when.

**中文.** AI 可以自动完成岗位分析、匹配、简历优化和表单填写；**最终提交必须经过用户明确确认**。审核是批量审阅而非无脑海投：每个岗位逐条裁决（`queue decide`），引擎拒绝 Agent 冒充用户执行只有用户能做的流转，`Submitted` 只能从 `AwaitingSubmit` 经 `actor=user, decision=confirmed` 到达。预览界面不算同意——事件日志会记录是谁、在何时确认的。

## Job Matching / 岗位匹配

**English.** Every JD requirement gets a Verdict (`met` / `partial` / `gap`) with candidate evidence and a written rationale. The engine stamps the score — the agent never writes one by hand (`agent match` discards any model-written score).

**中文.** JD 的每条要求都得到一条 Verdict（`met`/`partial`/`gap`）+ 候选人证据 + 书面理由。分数由引擎盖章——Agent 从不手写（`agent match` 会丢弃模型自写的任何分数）。

```
score = 100 · Σ(kind_weight · points) / Σ(kind_weight)

kind_weight:  skill 1.5 · education 2.0 · experience 1.5 · authorization 3.0 · other 1.0
points:       met 1.0 · partial 0.5 · gap 0.0
tiers:        Strong ≥ 80 · Moderate ≥ 60 · Weak ≥ 40 · No-fit below

must-have 要求判 gap → 分数封顶 40 以下并强制 No-fit：
硬性要求不满足，软性条件再好也补不回来。
A gap on a must-have caps the score below 40 and forces No-fit.
```

Weighted, explainable, deterministic — the same report always yields the same score ([careeros/matching.py](careeros/matching.py)).

## Resume Positioning / 简历定位

**English.** For each approved lead, the agent selects 2–4 experiences from the Evidence Bank and rewrites bullets at one of three intervention levels (`reorder` < `emphasize` < `rephrase`). Positioning is always written into a **new resume variant** — the base resume is never overwritten.

**中文.** 对每个进入投递流程的岗位，Agent 从证据库选 2–4 段经历，按三档干预强度（`reorder` < `emphasize` < `rephrase`）重写子弹点。定位结果永远写入**新的简历变体**——基准简历绝不被覆盖。

## Evidence Validation / 证据校验（Fact Lock）

**English.** Every rewritten bullet must carry Evidence Links into a structured Evidence Bank. The deterministic half of the Fact Lock proves what a machine can prove: linked IDs exist, and every name-like or quantified token appears in the linked evidence or the candidate whitelist. The semantic remainder ("does this rephrase change the meaning?") is measured by the `fact_consistency` eval suite — fabrication is a **test failure**, not a code-review concern.

**中文.** 每条改写必须链接结构化证据库（Evidence Link）。Fact Lock 的确定性部分证明机器能证明的事：链接的 ID 必须存在，每个名字样/量化 token 必须出现在所链接证据或候选人白名单中。语义残差（"这次改写是否改变了原意？"）由 `fact_consistency` 评估套件度量——虚构是**测试失败**，不只是代码评审意见。

## Career Memory / 求职记忆

**English.** An append-only JSONL event log is the write model (ADR-0002). From it, the engine derives the funnel (discovered → reviewed → approved → submitted → interview → offer), conversion rates, blocker retrospectives, and a fully rule-based strategy report — no generated opinions, no invented numbers.

**中文.** 只追加的 JSONL 事件日志是写模型（ADR-0002）。引擎从日志推导漏斗（发现 → 审核 → 通过 → 投递 → 面试 → offer）、转化率、阻塞复盘，以及完全规则化的策略报告——没有生成式的"观点"，没有编造的数字。

## Skill Gap Analysis / 技能差距分析

**English.** Gap verdicts are aggregated across all match reports into a weighted ranking (severity × frequency). Each recurring gap comes with a concrete suggestion — e.g. the three leads you keep losing on the same skill — so the loop improves the candidate, not just the applications.

**中文.** 所有匹配报告中的 gap 判定被聚合为加权排行（严重度 × 出现次数）。每个高频差距附带具体补强建议——比如你在三个岗位上反复输给同一个技能——让闭环既优化投递，也优化候选人本身。

## Evaluation / Agent 评估

**English.** Four golden-set suites measure the agent's output quality. Datasets are rebuilt deterministically from demo artifacts plus documented, planted deviations (`python datasets/eval/build_datasets.py`); runs are reproducible (`python -m careeros eval all`). **These are internal quality gates on synthetic data — not benchmarks** (ADR-0006).

**中文.** 四套黄金集评估 Agent 产出质量。数据集由演示工件 + 文档化的植入偏差确定性重建（`python datasets/eval/build_datasets.py`），运行可复现（`python -m careeros eval all`）。**这是合成数据上的内部质量闸门，不是 benchmark**（ADR-0006）。

| Suite | Metric | Result (synthetic set) |
|---|---|---|
| jd_parse | per-field P/R/F1, overall F1 | **0.981** |
| matching | verdict accuracy / tier accuracy / score MAE | **0.958** / **0.750** / **2.08** |
| fact_consistency | violation detection P/R/F1 | **1.0** / **1.0** / **1.0** |
| form_filling | field accuracy | **0.833** |

## Quick Start / 快速开始

**Prereqs 前置条件:** Python 3.11+（引擎，零依赖）· Node.js 18+（仅看板，零依赖，无需 `npm install`）。

### 1. 五分钟跑通演示 / See the whole system in five minutes

```bash
python demo/build_demo.py            # 确定性演示：4 个岗位、32 条审计事件
python -m careeros demo              # 校验每个工件、分数与关口
python -m careeros eval all          # 黄金集评估，4 个套件

# Windows (Git Bash):
CAREEROS_DATA_DIR=demo/dashboard node dashboard/server.js
# → http://localhost:8420/dashboard.html  （岗位看板 + 匹配分数）
```

The demo runs one fictional candidate through the whole loop: a Strong match awaiting the user's confirmation, a Moderate match mid-filling after a 2FA blocker was handed off, a No-fit lead correctly skipped, and one user-confirmed submission. Nothing is real — see ADR-0006. / 演示用虚构候选人跑完全流程：一个 Strong 匹配等待用户确认、一个 Moderate 匹配因 2FA 阻塞转交用户、一个 No-fit 岗位正确跳过、一个用户已确认的投递。全部为合成数据。

### 2. 真实使用 / Run it for real

```bash
pip install -e .                     # 安装 careeros 引擎
python -m careeros profile scaffold --goal "AI / 大模型 / 后端方向，优先大厂，北京/上海/深圳，15K+"
# → workspace/job_profiles/main.json （补全后）
python -m careeros profile validate --file workspace/job_profiles/main.json
```

Then open a session with any coding agent in this folder and say: **"Use SKILL.md to initialize my job search workflow."** The agent walks the 12-step loop; the engine enforces it. Put real materials in `my-materials/` (already in `.gitignore`). / 随后在本目录启动任意编码 Agent 并说：**"按 SKILL.md 初始化我的求职工作流。"** Agent 执行 12 步闭环，引擎强制执行每一环。真实材料放 `my-materials/`（已在 `.gitignore`）。

## Installation / 安装

```bash
git clone https://github.com/xiaoyaxiaoya8888-hash/CareerOS.git
cd CareerOS
pip install -e .        # Python 3.11+，零依赖；安装 careeros 命令
# 看板无需安装：node dashboard/server.js（Node.js 18+）
```

## Configuration / 配置

**Engine 引擎**

| 配置项 | 说明 |
|---|---|
| `--data-dir` | CSV 读模型目录（默认 `dashboard/`） |
| `--workspace` | 工件 + 求职记忆目录（默认 `workspace/`） |
| `my-materials/` | 个人真实材料目录（gitignore 保护，永不进仓库） |

**LLM agent（可选）**

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `CAREOS_LLM_API_KEY` | 必填 | 供应商 API Key；只从环境读取，不落文件、不进日志、不发给看板 |
| `CAREOS_LLM_BASE_URL` | `https://api.deepseek.com` | 任意 OpenAI 兼容端点 |
| `CAREOS_LLM_MODEL` | `deepseek-chat` | 模型名 |
| `CAREOS_LLM_TIMEOUT` | `60` | 单次请求超时（秒） |
| `CAREOS_LLM_MAX_RETRIES` | `3` | 重试硬上限——不存在无限重试路径 |

**Dashboard 看板**

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `CAREEROS_DATA_DIR` | `dashboard/` | 看板读取的 CSV 目录 |
| `PORT` | `8420` | 监听端口 |

## Usage / 使用

| 命令 | 作用 |
|---|---|
| `careeros profile scaffold/validate/audit` | Job Profile 脚手架 / 校验 / 审计 |
| `careeros agent profile|jd|match|position` | LLM Agent 步骤（引擎校验产出） |
| `careeros jd validate` / `jd keywords` | JD 分析校验 / 无 LLM 关键词基线 |
| `careeros match compute` / `match validate` | 引擎盖章分数 / 报告一致性校验 |
| `careeros positioning --file … --bank …` | Fact Lock 检查 |
| `careeros evidence bank-check/whitelist` | 证据库校验 / 白名单生成 |
| `careeros queue status/add-lead/review/set-match/decide/transition/sync` | 队列状态机全集 |
| `careeros memory events/funnel/gaps/strategy` | 求职记忆与策略报告 |
| `careeros eval jd_parse|matching|fact_consistency|form_filling|all` | 黄金集评估 |
| `careeros demo` | 演示工件全量校验 |
| `node dashboard/server.js` | 启动看板 |

## Project Structure / 项目结构

```
SKILL.md                     Agent 工作流契约 + 安全边界——从这里开始
careeros/                    The deterministic engine (stdlib-only, Python 3.11+)
  llm.py                     OpenAI 兼容客户端：超时/重试上限/错误分类/脱敏
  agent.py                   LLM Agent 步骤（引擎校验：profile/jd/match/position）
  matching.py                explainable Match Score
  positioning.py             Fact Lock (evidence links, whitelists, support ratios)
  queue.py                   pipeline state machine + Confirmation Gate
  memory.py                  career memory: funnel, gap analysis, strategy reports
  eval.py                    golden-set evaluation (4 suites)
tests/                       123 tests (pytest) covering every module
dashboard/                   Local zero-dependency dashboard (Node.js)
  server.js                  static + CSV server, CAREEROS_DATA_DIR-aware
  dashboard.html             queue board, match score chips, interview stages, calendar
demo/                        Fully synthetic, deterministic demo (see demo/README.md)
  build_demo.py              rebuilds the demo workspace from scratch
  workspace/                 4 leads through the whole loop, 32 audit events
datasets/eval/               Golden sets + planted-deviation generator (reproducible)
docs/adr/                    The six architecture decisions
docs/agent-llm.md            LLM client + agent step reference
templates/                   JSON/MD/CSV templates the agent fills in per user
references/                  SOPs: setup workflow, application playbook, safety
CONTEXT.md                   Domain glossary 领域词汇表
```

## Security & Safety / 安全边界

三条硬边界，由设计强制（非约定）/ Three hard boundaries, enforced by design:

- **禁止伪造求职信息 / No fabrication.** The Fact Lock (ADR-0004) and the eval suites catch invented education, experience, skills, companies, or achievements — never write a claim without Evidence Links.
- **禁止绕过 CAPTCHA、Cloudflare、登录验证或 2FA / No bypassing protections.** Stop, record a Blocker, hand off to the user. There is no "unlock" path.
- **禁止未经用户确认提交申请 / No unconfirmed submissions.** `AwaitingSubmit → Submitted` requires `actor=user, decision=confirmed` — mechanically enforced and auditable in the event log (ADR-0005).

**Privacy 隐私:** the repository ships synthetic data only. Real resumes, contact details, cookies, OTPs, browser sessions, or credentials must live in `my-materials/` or `workspace/` (both gitignored). The LLM API key is environment-only and never reaches the dashboard or any log.

## 项目来源与署名 / Project Origin & Attribution

CareerOS 基于 [JobHuntBot](https://github.com/DanielPan12/JobHuntBot) 二次开发（JobHuntBot 本身改编自 Yvonne He 的 *ApplyPilot* 工作流）。三者划分如下：

| | Project 项目 | License 许可 |
|---|---|---|
| **Original Project 原项目** | *ApplyPilot* by Yvonne He — the agent-led application workflow | MIT |
| **Original Project 原项目** | *JobHuntBot* by DanielPan12 — skill-driven adaptation, CSV dashboard, safety references | MIT |
| **This repo 本仓库** | *CareerOS* — product-grade evolution | MIT |

**What CareerOS keeps 保留自 JobHuntBot：** the skill-driven agent workflow (`SKILL.md`), CSV dashboard (extended), templates, safety/application references, and the original git history.

**Modifications 修改：** dashboard UX (match score chips, NeedsUser stage, calendar, Submitted-only updates), CSV dialect hardened, templates aligned with the engine schema.

**New in CareerOS 新增：** the deterministic engine (`careeros/`), explainable Match Score, Fact Lock + Evidence Bank, strict stage machine + Confirmation Gate, append-only Career Memory, Skill Gap Analysis, 4-suite evaluation harness, LLM agent steps (`careeros/llm.py` + `careeros/agent.py`), CI workflow, and the synthetic demo. 所有第三方代码均保留原署名与许可，未声明为原创。All upstream code keeps its original attribution and license — nothing third-party is presented as original work.

## Roadmap / 路线图

规划想法（非承诺，无时间表）/ Planned ideas, no commitments, no dates:

- **`tests/ai_api/`** — real-provider E2E harness gated behind `CAREOS_LLM_API_KEY` (error matrix: bad key, timeout, network, malformed JSON, concurrency).
- **Dashboard 访问控制** — read-only auth mode for public hosting.
- **存储扩展** — CSV → SQLite behind the `csvio` seam if a user's funnel outgrows CSVs (engine interface unchanged).
- **更多黄金集** — positioning semantic-drift human-rating harness; form-filling sets for more ATSes.
- **看板 i18n** — full EN/CN toggle.

## Contributing / 贡献指南

See [CONTRIBUTING.md](CONTRIBUTING.md). 硬性规则：引擎保持确定性且零依赖；只用合成数据；不做 benchmark 声明；三条安全边界不可协商。Ground rules: deterministic zero-dependency engine, synthetic data only, no benchmark claims, non-negotiable safety boundaries.

## License / 许可证

[MIT](LICENSE) © 2026 Yvonne He (original ApplyPilot) · DanielPan12 (JobHuntBot adaptation) · CareerOS contributors (product-grade evolution).
