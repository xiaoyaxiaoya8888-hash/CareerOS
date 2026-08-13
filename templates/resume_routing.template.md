# Resume Routing Template

## Strategy

Choose one:

- Precision tailoring: apply to fewer high-fit jobs and tailor materials.
- Volume routing: use stable resume variants and prioritize speed.

Selected strategy:

If unsure, start with Volume. Promote a specific high-fit role to Precision when it is worth tailoring.

## Resume File Format

Before selecting Precision, provide an editable resume source if possible.

| Format | Best use | Tailoring support |
|---|---|---|
| DOCX | Source resume and tailored outputs | Best |
| Markdown | Source resume and agent editing | Best |
| Google Docs export | Source resume and tailored outputs | Good |
| Plain text | Rebuilding or drafting | Good |
| PDF | Uploading to applications and reviewing | Weak for direct editing |

PDF-only note:

- A PDF can be used for applications.
- A PDF can be reviewed for fit.
- A PDF is usually not the best source for precise edits.
- If only PDF is available, ask the agent to create an editable draft before tailoring.

## Fit Signals

External fit score source, if any:

- Jobright:
- Simplify:
- Other:

If no external score exists, use qualitative fit:

| Signal | Notes |
|---|---|
| Role/title match |  |
| Level and years match |  |
| Skill/keyword match |  |
| Domain/industry match |  |
| Location/work authorization feasibility |  |
| Candidate story coherence |  |
| Form complexity vs value |  |

Fit labels:

- High:
- Medium:
- Low:
- Stretch:

## Resume Variants

| Role family | Resume file path | Use for titles | Do not use for | Notes |
|---|---|---|---|---|
| Product Manager |  |  |  |  |
| AI Product / Growth |  |  |  |  |
| Product Marketing |  |  |  |  |
| Data / Analytics |  |  |  |  |
| Sales / BD / GTM |  |  |  |  |
| Design |  |  |  |  |
| Engineering |  |  |  |  |
| Operations |  |  |  |  |

## Tailoring Rules

Tailor only when:

- Fit score or qualitative fit is high.
- Company or role is high priority.
- The user explicitly asks for a custom resume.
- The application requires a custom answer or cover letter.

Do not tailor when:

- Role is low fit.
- Form is long and conversion probability is low.
- Stable resume variant is already a strong match.

## Editable Source Requirements

Preferred source format:

- DOCX:
- Markdown:
- Google Docs export:
- Plain text:

PDF-only policy:

- The agent may review and suggest edits.
- The agent may draft a new editable version if the user approves.
- The agent should not promise reliable in-place PDF editing.

Versioning rule:

- Never overwrite the source resume.
- Save tailored resumes as new versions.
- Record the tailored file path in the dashboard.

Truthfulness rule:

- Treat summary, bullets, keywords, metrics, tools, and domain framing as suggestions until the user confirms they are true.
- Reorder, emphasize, tighten, and keyword-align only after truthfulness is confirmed.
- Do not invent experience, metrics, employers, degrees, tools, dates, or authorization.

## Verification

Before submitting:

- Confirm the selected resume is the intended file.
- Confirm upload succeeded.
- Confirm the file name displayed on the site matches the selected variant.

## Resume Positioning（岗位定向改写）与 Fact Lock

对高匹配岗位（Match Score 达到 `resume_rules` 中该角色族的 `tailor_threshold`），先写一份 **Resume Positioning**（`templates/positioning.template.json`）再生成简历变体，而不是直接改简历文件：

- `strength_level` 三档，逐级增强、逐级加重约束：
  - `reorder`：只调整经历顺序、选段 —— 不动任何措辞。
  - `emphasize`：重排 + 强化/精简已有的表述 —— 不新增事实。
  - `rephrase`：在证据库事实范围内改写措辞 —— 仍然不新增事实。
- 每条 bullet（Claim）必须带 `evidence_ids`（Evidence Link），指向 `experience_bank` 导入的 Evidence Bank 条目；被 JD 提到但候选人没有证据的内容写进 `excluded_claims`，**不虚构**。
- 写完必须跑 Fact Lock 校验，全绿才算通过：

```bash
python -m careeros positioning check \
  --file workspace/artifacts/positionings/<job>.json \
  --bank workspace/evidence_bank.json \
  --profile workspace/candidate_profile.json \
  --base-resume workspace/materials/base_resume.md
```

- Fact Lock 只做确定性检查（证据链接存在、实体/指标可溯源）；改写是否改变语义由 `fact_consistency` 黄金集度量（`careeros eval`）。
- 通过校验后，把 Positioning 应用到简历变体（另存新版本，不覆盖基准简历），并把 `resume_variant`（含版本号）写回 `job_pool`。
