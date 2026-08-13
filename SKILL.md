---
name: careeros
description: "CareerOS: an AI-powered career agent that runs the full job-search loop — natural-language Job Goal to structured Job Profile, JD analysis, explainable job matching, fact-locked resume positioning, human-reviewed batch application queue, browser form filling, and career memory — with deterministic engine checks and a Confirmation Gate so nothing is ever auto-submitted. Use when a user wants to set up or run an AI-assisted job search system."
---

# CareerOS — AI-Powered Career Agent

CareerOS turns job searching into a repeatable, auditable system: the agent
produces artifacts (JD analyses, match reports, resume positionings), the
deterministic Python engine validates and scores them, the human approves and
confirms, and everything is recorded in an append-only Career Memory event log.

The engine is the source of truth for structure, scores, transitions, and the
Fact Lock — the agent cannot hand-edit a number or skip a gate. See
`CONTEXT.md` for the domain vocabulary and `docs/adr/` for the design decisions.

The agent can be any coding agent following this file, or the built-in LLM
steps `python -m careeros agent profile|jd|match|position` (any
OpenAI-compatible endpoint, env-configured — see `docs/agent-llm.md`). Both
produce the same artifacts and the engine validates them identically.

## Core Contract

Optimize for truthful, traceable, interview-generating applications, not blind
volume. **批量审核不是无脑海投**: every lead is judged against a structured
Job Profile, scored with a defended Match Score, and approved by the user one
by one. **严禁虚构**: no invented degrees, employers, dates, skills, metrics,
or authorization. **最终提交必须经过用户明确确认**: the engine enforces it.

Before searching or applying, make sure the user has:

1. A candidate profile + evidence bank.
2. A structured Job Profile (confirmed by the user).
3. A dashboard (CSV read model) + a workspace for artifacts and career memory.
4. Application screening rules.
5. A resume strategy (variants + positioning rules).
6. Clear safety boundaries for browser automation and form answers.

If any source is missing, initialize it first. Do not guess identity, legal,
work authorization, compensation, current employment, sponsorship, relocation,
or other high-impact facts.

## The Loop

```
Job Goal (NL) → Job Profile → 岗位发现 → JD 解析 → 匹配评分 → Resume
Positioning → 人工审核 → Filling → 确认关口 → Submitted → 跟进/复盘
```

Every step below names the engine command that enforces it. All writes go
through the engine so the event log stays the write model and the CSVs stay
the read model (docs/adr/0002).

### 1. Initialize the System

Read `references/setup-workflow.md` when the user is installing CareerOS for
the first time, asks to create a profile/dashboard/rules/templates, or has not
provided enough information for safe applications.

Create user-owned files from `templates/`:

- `candidate_profile.template.json` + `evidence_bank.template.json`
- `job_profile.template.json`, `jd_analysis.template.json`,
  `match_report.template.json`, `positioning.template.json`
- `application_rules.template.md`, `resume_routing.template.md`,
  `answer_bank.template.md`, `experience_bank.template.md`
- `dashboard-template/*.csv`

### 2. Job Goal → Job Profile

The user states a natural-language goal ("AI / 大模型 / 后端方向，优先大厂，
北京/上海/深圳，15K+，2027 届校招"). Turn it into a structured Job Profile:

```bash
python -m careeros profile scaffold --goal "<user goal>" \
  --out workspace/job_profiles/main.json
```

With an API key configured, `python -m careeros agent profile --goal "<user
goal>" --out workspace/job_profiles/main.json` drafts the fields via the LLM
(docs/agent-llm.md) — the draft is still engine-validated and still needs
the user's confirmation.

Fill in the draft, run `profile validate` and `profile audit`, then **ask the
user to confirm** before anything else. Record `goal_set` and
`profile_confirmed` events. Keep the goal text verbatim in `goal_text`.

### 3. Discover Leads

Work one company at a time. When a company or posting matches the Job Profile,
add it to the queue immediately — every lead must be traceable:

```bash
python -m careeros queue add-lead --company "..." --title "..." --url "..." \
  --role-family "..." --location "..." --source "..." --actor agent \
  --data-dir dashboard --workspace workspace
```

- Check whether the target recruiting cycle is actually open, not just "the
  company has a careers page." Watch for the "internship confirmed, full-time
  not confirmed" trap and the "届 label doesn't match the eligibility window"
  trap. Write the actual eligibility text into the row.
- Skip or defer roles that violate the user's rules, are clearly overleveled,
  closed, duplicates, require unsupported work authorization, or involve long
  account-heavy flows with weak fit. A skip is a decision with a reason.
- Present a short list (title, one-line fit summary, level/eligibility,
  location) and let the user pick when a company limits submissions per cycle.
- Save the JD text into `workspace/jds/` for the record.

### 4. JD Analysis

For each shortlisted lead, produce a structured JD Analysis from
`templates/jd_analysis.template.json` (responsibilities, requirements with
kind/must_have, tech stack, keywords, education/experience fields) and check it:

```bash
python -m careeros jd validate --file workspace/artifacts/jd_analyses/<job>.json
```

Use `python -m careeros jd keywords --text workspace/jds/<job>.md` as the
no-LLM keyword baseline to stay honest. Record a `jd_analyzed` event.

### 5. Match Report (explainable score)

Judge every requirement against the Candidate Profile + Evidence Bank: each
gets a Verdict (`met` / `partial` / `gap`) with candidate evidence and a
written rationale. Then let the engine stamp the score — never write it by
hand:

```bash
python -m careeros match compute --report workspace/artifacts/match_reports/<job>.json
```

The formula is public (`score = 100·Σ(weight·points)/Σ(weight)`, docs/adr +
`careeros/matching.py`); a must-have gap caps the score below 40 and forces
tier No-fit. Record the result on the lead:

```bash
python -m careeros queue set-match --company "..." --title "..." --url "..." \
  --score <from match compute> --tier Strong --move-to-review \
  --report-ref workspace/artifacts/match_reports/<job>.json \
  --jd-ref workspace/artifacts/jd_analyses/<job>.json --actor agent
```

### 6. Resume Positioning (Fact Lock)

For leads the user is likely to approve, write a Resume Positioning
(`templates/positioning.template.json`): select 2-4 experiences, pick a
strength level (`reorder` < `emphasize` < `rephrase`), and rewrite bullets —
**each bullet must carry Evidence Links and stay inside the Evidence Bank
facts**. Run the deterministic half of the Fact Lock and fix every violation:

```bash
python -m careeros positioning check \
  --file workspace/artifacts/positionings/<job>.json \
  --bank workspace/evidence_bank.json \
  --profile workspace/candidate_profile.json \
  --base-resume workspace/materials/base_resume.md
```

What heuristics can't judge (semantic drift) is measured by the
`fact_consistency` eval suite. Apply the passing positioning to a resume
variant (new file, never overwrite the base resume) and record its path +
version in the lead's `resume_variant`.

### 7. Human Review (batch, not blind)

The queue is a strict stage machine (`careeros/queue.py`); illegal transitions
are rejected. Show the user the Review batch sorted by score:

```bash
python -m careeros queue review --data-dir dashboard
```

Only the user may decide (the engine refuses actor=agent):

```bash
python -m careeros queue decide --company "..." --title "..." --url "..." \
  --decision approve|reject --note "<reason for reject>" --actor user
```

Approve = user agrees to apply; reject = Skipped with a reason. No mass-apply:
every row is an explicit decision.

### 8. Fill the Application

Read `references/application-playbook.md` before operating browser-based
applications, LinkedIn Easy Apply, Greenhouse, Lever, Ashby, Workday, or other
ATS flows.

```bash
python -m careeros queue transition --from-stage Approved --to-stage Filling \
  --company "..." --title "..." --url "..." --actor agent
```

Prefer uploading the resume first and letting the ATS auto-parse. Fill what
you confidently can from `candidate_profile.json`, `answer_bank.md`, and the
approved Positioning. Stop and ask the user (don't guess) for anything on the
`never_guess` list. **Stop or hand off for CAPTCHA, Cloudflare, anti-bot,
login or 2FA** — record the blocker and move the lead to Blocked:

```bash
python -m careeros queue transition --from-stage Filling --to-stage Blocked \
  --note "<what happened / why blocked / what the user must do>" --actor agent
```

### 9. AwaitingSubmit — the Confirmation Gate

When the form is filled, move to AwaitingSubmit and **stop**:

```bash
python -m careeros queue transition --from-stage Filling --to-stage AwaitingSubmit --actor agent
```

Show the user a summary (company, role, resume version, selected experiences,
key answers, compensation figures). A preview screen is not consent. Only the
user's explicit confirmation submits — the engine enforces both the actor and
the decision:

```bash
python -m careeros queue transition --from-stage AwaitingSubmit --to-stage Submitted \
  --decision confirmed --actor user --note "<confirmation evidence>"
```

After submitting, look for real confirmation evidence (success text,
confirmation URL, candidate ID) and record it in `application_log` before
counting anything as Submitted. Write any new fact the form surfaced back into
`candidate_profile.json`.

### 10. Follow-up & Career Memory

Record follow-ups (`follow_up.csv`), interview stages (`current_stage`), and
keep the CSVs consistent with the event log:

```bash
python -m careeros queue sync --data-dir dashboard --workspace workspace
python -m careeros memory events --workspace workspace
python -m careeros memory funnel --data-dir dashboard --workspace workspace
python -m careeros memory gaps --data-dir dashboard --workspace workspace
python -m careeros memory strategy --data-dir dashboard --workspace workspace
```

The strategy report is fully rule-based (no generated opinions, no invented
numbers): AwaitingSubmit backlog, review rates, interview conversion, top
recurring gaps.

### 11. Evaluate the Agent

Run the golden-set evaluation against the artifacts produced in this run
(golden sets ship under `datasets/eval/` and are rebuilt deterministically):

```bash
python datasets/eval/build_datasets.py
python -m careeros eval all --datasets datasets
```

Suites: `jd_parse` (field P/R/F1), `matching` (verdict/tier accuracy, score
MAE), `fact_consistency` (Fact Lock violation detection P/R/F1),
`form_filling` (field accuracy). Results are reproducible, not benchmark
claims (docs/adr/0006).

### 12. Learn From Blockers

After each run, summarize blockers and convert repeated issues into
`automation_rules.csv`. CareerOS should improve through use: dropdown
handling, resume upload checks, account/session checks, and ATS-specific
lessons belong in the dashboard and rules.

## Safety

Read `references/safety-and-boundaries.md` when the user asks about automation
limits, CAPTCHA, email verification, account login, privacy, public sharing,
or what should not be included in a repo.

Hard boundaries, enforced by design:

- **禁止伪造求职信息** — the Fact Lock (docs/adr/0004) and the eval suites
  exist to catch fabrication; never write a claim without Evidence Links.
- **禁止绕过 CAPTCHA、Cloudflare、登录验证或 2FA** — stop, record a Blocker,
  hand off to the user. There is no "unlock" path.
- **禁止未经用户确认提交申请** — `AwaitingSubmit -> Submitted` is the
  Confirmation Gate (docs/adr/0005): actor=user, decision=confirmed, enforced
  by the engine, auditable in the event log.

Do not publish or copy private resumes, phone numbers, emails, addresses,
immigration documents, application history, browser sessions, cookies, OTPs,
or user-specific secrets into a public repository.
