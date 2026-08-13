# Application Rules Template

## Mode

Choose one:

- Precision: fewer applications, more tailoring.
- Volume: more applications, stable resume variants.

Selected mode:

Default: Volume. Promote a specific high-fit role to Precision when it is worth tailoring.

## First Trial Boundary

Choose one:

- Lead finding only: find, screen, classify, and update dashboard. Do not open application flows or submit.
- Review before every apply: ask the user before opening each application flow.
- Limited low-risk apply: apply to 1-3 low-risk roles only after profile, resume, sponsorship, and compensation facts are complete.

Selected first trial boundary:

Default for new users: Lead finding only.

## Prioritize

Apply quickly when a job matches:

- Role families:
- Titles:
- Level:
- Freshness:
- Locations:
- Company types:
- Industries:
- Work authorization:
- Form length:

## Consider

Review before applying when:

- Stretch role:
- Location ambiguity:
- Compensation ambiguity:
- Company fit uncertain:
- Resume variant uncertain:

## Skip

Default skip when:

- Title or level:
- Required years of experience:
- Work authorization:
- Location:
- Company or industry:
- Contract, agency, internship, or part-time:
- Long custom form:
- Missing materials:
- Duplicate or already applied:
- Closed role:

## Hand Off to User

Stop and ask the user when:

- Legal, identity, work authorization, sponsorship, or compensation wording is unclear.
- A posting's sponsorship, authorization, relocation, or compensation requirement conflicts with a `TBD` profile field.
- CAPTCHA, Cloudflare, login, 2FA, or anti-bot appears.
- Resume upload cannot be verified.
- Portfolio, video, writing sample, references, or custom materials are required.
- The final submission should be manually reviewed.

Default form behavior:

- Fill clear basic fields automatically from Candidate Profile.
- Ask focused questions for high-impact missing facts instead of stopping the entire workflow.
- Leave voluntary self-ID blank or choose "Prefer not to say" when allowed unless exact answers are configured.
- Draft custom answers from Answer Bank patterns; ask the user to confirm when no pattern exists.
- Always stop before final submit with a short summary.

Low-friction applications for Volume mode / first tests:

- No new account creation.
- Avoid Workday, Oracle, and long enterprise ATS by default.
- No video, long writing sample, or mandatory portfolio.
- At most one custom question.
- Clear resume upload and confirmation path.

This is a prioritization rule, not a permanent ban. Precision roles may justify long forms or Workday/Oracle after user confirmation.

## Pipeline Stage Machine（队列状态）

岗位在 `job_pool.status` 中沿严格状态机推进（`careeros queue`，非法迁移会被引擎拒绝并写入事件日志）：

```
Pending -> Review -> Approved -> Filling -> AwaitingSubmit -> Submitted
                                                        └-> Offer | Rejected
Skipped / Blocked / NeedsUser 是提交前的合法出口，可重新进入。
```

- `Pending`：已发现，待 JD 解析与匹配评分。
- `Review`：Match Report + Positioning 就绪，等待用户批量审核 —— **只有用户能 Approved / Skipped**（`careeros queue decide`，actor=user）。
- `Approved`：用户同意投递，等待填写。
- `Filling`：表单填写中；遇到 CAPTCHA/Cloudflare/登录/2FA 立即转 `Blocked` 停手。
- `AwaitingSubmit`：表单已填完，停在确认关口，**等待用户明确确认**。
- `Submitted`：只有 `AwaitingSubmit -> Submitted` 且 actor=user、decision=confirmed 才合法 —— 引擎层面无法自动提交。
- `NeedsUser`：缺少用户持有的高影响事实（薪资/授权/落户等 `never_guess` 项）。
- `Skipped`：不投，必须带原因。

批量审核不是无脑海投：`careeros queue review` 按 Match Score 从高到低列出 Review 阶段岗位，用户逐个 approve/reject（带理由），拒绝的原因写进 `skip_reason`。

## Status Classification

（沿用上述 Pipeline Stage Machine；`job_pool.status` 只能取引擎认可的阶段值。）

## Freshness Policy

Default:

- Search jobs posted in the last 24 hours first.
- Expand to 48 hours if needed.
- Older jobs only when fit is unusually strong.

Custom policy:

## Account Policy

Use these accounts only:

- LinkedIn:
- Email:
- Job boards:

If a different account appears, stop and ask.
