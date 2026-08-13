# CareerOS 合成演示（Synthetic Demo）

> 本目录全部数据为虚构（docs/adr/0006）：虚构候选人、虚构公司、虚构岗位、虚构时间线。
> 不含任何真实凭据、真实公司或生产数据；所有数字均可由任何人复现。

## 一键运行

```bash
# 重建演示数据（CSV 读模型 + Career Memory 事件日志）
python demo/build_demo.py

# 自检式演示：重新运行引擎的全部校验并口述完整闭环
python -m careeros demo

# 额外的派生分析
python -m careeros queue status --data-dir demo/dashboard
python -m careeros queue review --data-dir demo/dashboard
python -m careeros memory funnel --data-dir demo/dashboard --workspace demo/workspace
python -m careeros memory strategy --data-dir demo/dashboard --workspace demo/workspace

# Agent Evaluation（黄金集由 datasets/eval/build_datasets.py 生成）
python datasets/eval/build_datasets.py
python -m careeros eval all --datasets datasets
```

Windows 用户可直接运行 `demo/run-demo.bat`（自动切到 UTF-8 代码页）。

## 演示讲的故事（The loop）

候选人「周岚」（虚构）设置自然语言求职目标：

> AI / 大模型 / 后端开发方向，优先互联网大厂，接受北京/上海/深圳，期望月薪 15K+，2027 届校招

然后发生的事，全部记录在 `workspace/career_memory/events.jsonl`（追加只写的写模型）：

1. **goal_set → profile_confirmed**：目标被结构化为主 Job Profile（`job_profiles/main.json`），由用户确认。
2. **lead_found → jd_analyzed**：发现 4 个岗位（`jds/*.md` 为虚构 JD 原文），逐份产出结构化 JD Analysis（`artifacts/jd_analyses/`）。
3. **match_scored**：每个 JD Analysis 的每条要求都被逐条判定（met/partial/gap，附证据与理由），引擎按公开公式计算 Match Score（`artifacts/match_reports/`，分数由 `careeros match compute` 盖章，人工改数会触发校验失败）：
   - 星辉科技 AI 应用后端：**83.3 Strong** —— 建议投递
   - 蓝鲸网络 Java 后端：**66.0 Moderate** —— 建议投递（硕士优先、Kafka 缺失为非硬性差距）
   - 磐石制造 嵌入式：**10.0 No-fit** —— 专业方向与 3 年经验两条 must-have 判 gap，分数被引擎封顶，防止硬门槛被软技能稀释
   - 青柠科技 Python 后端：**75.0 Moderate** —— 建议投递
4. **review_decided（全部 actor=user）**：批量审核不是无脑海投 —— 用户按分数排序逐个决策：3 通过 / 1 拒绝。
5. **positioned**：通过审核的岗位生成 Resume Positioning（`artifacts/positionings/`），每条子弹点都带 Evidence Link，且通过 Fact Lock 校验（`careeros positioning check`）。星辉科技用 `resume_ai.md (v1)`，青柠科技用 `resume_backend.md (v1)`。
6. **Approved → Filling → AwaitingSubmit**：表单填写全自动，但**永远停在提交前的确认关口**。
7. **Confirmation Gate**：`AwaitingSubmit → Submitted` 是唯一进入 Submitted 的路径，且只有 actor=user、decision=confirmed 才合法 —— 引擎层面无法自动提交（docs/adr/0005）。
   - 青柠科技：用户确认后提交，登记 `application_log.csv`，并收到笔试跟进（`follow_up.csv`）。
   - 星辉科技：**演示在此刻等你** —— 表单已填完，停在 AwaitingSubmit。
   - 蓝鲸网络：填表触发登录/2FA，agent 按安全边界停手（`blocker_queue.csv`），用户手动登录后恢复。
8. **eval_run**：运行 Agent Evaluation（见下）。

## 目录结构

```
demo/
├── build_demo.py            # 确定性生成器：时间线 -> CSV + 事件日志
├── run-demo.bat / .sh       # 一键演示入口
├── dashboard/               # CSV 读模型（与 dashboard/server.js 展示同款）
└── workspace/
    ├── job_profiles/main.json      # 结构化 Job Profile（用户已确认）
    ├── candidate_profile.json      # 候选人画像（白名单来源）
    ├── evidence_bank.json          # 证据库（Fact Lock 的"事实"层）
    ├── materials/                  # base_resume.md + 两个方向的简历变体
    ├── jds/                        # 4 份虚构 JD 原文
    ├── artifacts/
    │   ├── jd_analyses/            # JD 结构化解析
    │   ├── match_reports/          # 可解释匹配报告（分数由引擎盖章）
    │   └── positionings/           # Resume Positioning（Fact Lock 通过）
    └── career_memory/events.jsonl  # 追加只写事件日志（写模型）
```

## 评估黄金集

`datasets/eval/` 的黄金集由演示数据自动生成（`build_datasets.py`），system 侧注入文档化的受控错误 —— 任何人运行 `python -m careeros eval all --datasets datasets` 都能得到相同数字。README 不引用任何数字作为基准声明（docs/adr/0006）。

## 安全边界（演示中的两个实例）

- **禁止绕过 2FA**：蓝鲸网络填表触发登录验证，agent 记录 Blocker 并停手，等用户手动处理 —— 不存在任何"解锁"路径。
- **禁止未经确认提交**：星辉科技停在 AwaitingSubmit，等待用户明确确认。引擎对 `AwaitingSubmit → Submitted` 强制 actor=user + decision=confirmed。
