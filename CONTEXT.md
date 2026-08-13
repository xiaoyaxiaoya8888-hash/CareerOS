# CareerOS

CareerOS is an AI-powered career decision & execution system: it turns a natural-language job goal into structured search targets, explainable job matching, fact-locked resume positioning, a human-gated application queue, and long-term career memory. This file is the project glossary — the single authority on domain terms. If code, docs, or UI disagree, change them, not this file.

## Language

**Job Goal**:
The candidate's natural-language statement of what they are looking for ("AI/LLM backend roles, big internet companies, Beijing/Shanghai/Shenzhen, 15K+"). The raw input to the whole system.
_Avoid_: intent, 求职意向

**Job Profile**:
The structured, versioned search target derived from a Job Goal: role families, seniority, locations, industries, compensation range, and hard constraints. Always carries provenance (the source Goal, derived_at, confirmed_by).
_Avoid_: search config, 求职画像, target settings

**Candidate Profile**:
Stable, truth-locked facts about the person: identity, education, work authorization, skills, and experience inventory. The source of truth for form filling and fact checking. Deliberately separate from Job Profile — who you are vs what you seek.
_Avoid_: profile, user info, personal details

**Job Lead**:
A discovered opening — one row in the Job Pool (job_pool.csv). A Lead exists from the moment a posting is found, before any analysis happens.
_Avoid_: job, opening, position (ambiguous)

**JD**:
The verbatim job description text captured from the official posting. Never summarized when stored — later interview prep depends on the exact wording.
_Avoid_: posting text, job spec

**JD Analysis**:
The structured extraction from a JD: responsibilities, requirements (each with kind and must_have flag), tech stack, keywords, education, and experience years. Every field carries a confidence tag; the agent produces it, the engine validates it.
_Avoid_: parse result, JD summary

**Requirement**:
One checkable demand inside a JD Analysis (a skill, a degree, a years-of-experience number). Has a kind (skill / education / experience / authorization / other) and a must_have flag.
_Avoid_: qualification, criterion, demand

**Match Report**:
The explainable comparison of a Job Profile + JD Analysis against the Candidate Profile: per-Requirement Verdicts, a Match Score, a tier, and the gap list. The decision basis for every review.
_Avoid_: matching result, score card, 匹配结果

**Requirement Verdict**:
A per-requirement judgment: met / partial / gap, each with the candidate evidence used and a one-line rationale. Verdicts come from agent reasoning; the engine only computes the score from them.
_Avoid_: judgement, evaluation, result

**Match Score**:
0–100 computed deterministically by the engine from Verdicts (kind-weighted, hard-gate capped). Tiers: Strong / Moderate / Weak / No-fit.
_Avoid_: similarity, rank, 匹配度数值

**Resume**:
The source resume material (files on disk). The ground truth for the candidate's stated background.
**Resume Variant**:
A physical resume file prepared for a role family. Multiple Variants may exist; each is a real file the user can open.
**Resume Positioning**:
The tailoring plan for one Job Lead: which experiences to feature, per-bullet Claims with Evidence Links, and a strength level. Fact-locked by design. Not a Resume Variant — a Positioning may later be materialized into one.
_Avoid_: tailored resume, optimized resume, 简历优化稿

**Claim**:
One assertion inside a Resume Positioning bullet (e.g. "optimized X, improving Y by 30%"). Every Claim must resolve to at least one Evidence Link.
_Avoid_: statement, bullet, 亮点

**Evidence**:
A verified fact about the candidate's real background: id, kind, title, period, source, and artifacts (repo links, docs). Registered in the **Evidence Bank**. Claims may rephrase Evidence; they may not exceed it.
_Avoid_: proof, source material, 素材

**Evidence Link**:
A Claim → Evidence reference (evidence id, optionally the specific fact within it). The mechanism that makes positioning auditable.
_Avoid_: citation, reference

**Fact Lock**:
The invariant that a Resume Positioning may reorder, emphasize, and rephrase — but never introduce a Claim not traceable to the Candidate Profile or Evidence Bank, and never alter identity, education, authorization, employers, dates, or metrics.
_Avoid_: anti-hallucination rule, truthfulness check (these are mechanisms; Fact Lock is the invariant they serve)

**Pipeline Stage**:
The state of a Job Lead in the Application Queue: Pending → Review → Approved → Filling → AwaitingSubmit → Submitted, with Skipped / Blocked / NeedsUser as deferral or exit routes and Offer / Rejected as post-submission outcomes. Stored in job_pool.csv's status column.
_Avoid_: status, workflow state, 状态 (the CSV column stays `status`, the concept is a Stage)

**Queue Transition**:
A legal move between Pipeline Stages, recorded with actor (agent / user), timestamp, and rationale. Illegal moves are rejected by the engine.
_Avoid_: state change, update

**Human Review**:
The checkpoint where the user approves or rejects a Match Report + Positioning before any application work starts. Batchable across many Leads. Produces a **Review Decision** (approve / reject with reason).
_Avoid_: manual check, user confirm (confirmation is the later submit gate, a different concept)

**Application Attempt**:
One submission record (application_log.csv row): resume variant used, positioning used, and confirmation evidence. Counted only when real confirmation was observed.
_Avoid_: application, submission record, 投递

**Confirmation Gate**:
The rule that AwaitingSubmit → Submitted requires explicit user consent. The agent fills the form and stops at the gate; only the user's explicit go-ahead opens it. The engine enforces and audits this transition.
_Avoid_: final check, submit approval

**Blocker**:
A recorded obstacle that stopped automation (CAPTCHA, login, 2FA, missing files). Blockers end in handoff or retry rules, never in bypass.
_Avoid_: error, failure, issue

**Career Memory**:
The accumulated record of the entire search: the append-only Event Log, the CSV projections, and the artifact files. The basis for Skill Gap Analysis and the Career Strategy Report.
_Avoid_: history, database, 档案

**Memory Event**:
One append-only record in the Event Log: timestamp, actor, type, Job Lead key, before/after Stage, decision, and artifact references. Events are never edited; corrections are new events.
_Avoid_: log entry, audit row

**Follow-up**:
Post-submission contact tracking (schedule, channel, next action, interview stage). Kept from the original workflow.
_Avoid_: reminder, task

**Skill Gap**:
A Requirement repeatedly judged `gap` across Match Reports, aggregated and ranked. The output of deterministic Gap Analysis, not of opinion.
_Avoid_: weakness, shortcoming, 短板

**Career Strategy Report**:
A deterministic report derived from Career Memory: funnel conversion, aggregated gaps, source effectiveness, and next actions.
_Avoid_: advice, suggestions, 规划

**Golden Set**:
A labeled evaluation fixture shipped with the repo (JD → expected analysis; profile pair → expected verdicts; positioning → planted violations). Synthetic by construction, honestly labeled, runnable by anyone.
_Avoid_: benchmark, test data (a Golden Set is labeled data; a benchmark is a published score claim — we do not make those)

**Agent Evaluation**:
The harness that runs Scorers over system outputs against Golden Sets and reports metrics (precision / recall / F1, tier accuracy, hallucination detection). Measures the quality of agent-produced artifacts — JD parsing, matching, fact consistency, form filling, queue legality.
_Avoid_: eval, testing (unit tests guard code; Agent Evaluation guards AI outputs)

**Automation Ladder**:
The escalation policy for browser automation: fast browser control → DOM/keyboard repair → visual control → user handoff. CAPTCHA, Cloudflare, login, and 2FA always end at handoff.
_Avoid_: fallback chain, escalation path
