"""The pipeline state machine and the batch review flow.

Pipeline Stages (stored in job_pool.csv's status column):

    Pending -> Review -> Approved -> Filling -> AwaitingSubmit -> Submitted
                                                            └-> Offer | Rejected
    Skipped / Blocked / NeedsUser are legal exits at pre-submit stages
    and can re-enter later.

The Confirmation Gate (docs/adr/0005) is enforced here: Submitted is
reachable only from AwaitingSubmit, only by actor = user, and only with
an explicit confirmation decision. The engine cannot click submit — it
can only record that the user said to.

Transitions are checked against the table; everything else is rejected.
Every legal transition returns a MemoryEvent for the caller to persist,
so enforcement and audit trail come from the same place.

Interface:
    job_key(company, job_title, job_url) -> str
    row_key(row_dict) -> str
    transition(job_key, from, to, actor, decision, note) -> MemoryEvent
    review_batch(job_pool_rows) -> list[ReviewItem]
    decision(job_key, decision, actor, note) -> MemoryEvent   # approve/reject
    sync(job_pool_rows, events) -> list[Conflict]
    next_action(stage) -> str
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import MemoryEvent, ValidationError

STAGES = [
    "Pending", "Review", "Approved", "Filling", "AwaitingSubmit",
    "Submitted", "Skipped", "Blocked", "NeedsUser", "Offer", "Rejected",
]

TRANSITIONS: dict[str, set[str]] = {
    "Pending": {"Review", "Skipped", "Blocked", "NeedsUser"},
    "Review": {"Approved", "Skipped", "NeedsUser", "Pending"},
    "Approved": {"Filling", "Skipped", "Pending", "Review"},
    "Filling": {"AwaitingSubmit", "Blocked", "NeedsUser", "Skipped", "Approved"},
    "AwaitingSubmit": {"Submitted", "Filling", "Skipped", "Blocked", "NeedsUser"},
    "Submitted": {"Offer", "Rejected", "NeedsUser"},
    "Skipped": {"Pending", "Review"},
    "Blocked": {"Pending", "Review", "Approved", "Skipped"},
    "NeedsUser": {"Pending", "Review", "Approved", "Filling", "Skipped"},
    "Offer": set(),
    "Rejected": set(),
}

# Transitions that only a human may perform.
USER_ONLY = {
    ("AwaitingSubmit", "Submitted"),  # the Confirmation Gate
    ("Review", "Approved"),
    ("Review", "Skipped"),
    ("Submitted", "Offer"),
    ("Submitted", "Rejected"),
}

_NEXT_ACTION = {
    "Pending": "run JD analysis and produce a Match Report",
    "Review": "user must approve or reject the Match Report + Positioning",
    "Approved": "agent may start filling the application form",
    "Filling": "fill form fields from the Candidate Profile; stop at blockers",
    "AwaitingSubmit": "STOP — show the summary and wait for explicit user confirmation",
    "Submitted": "record confirmation evidence; set up follow-up",
    "Skipped": "done unless reactivated",
    "Blocked": "record blocker, define retry strategy or hand off to user",
    "NeedsUser": "wait for the user to supply the missing fact or judgment",
    "Offer": "record offer details; close the loop",
    "Rejected": "record outcome; optionally note feedback for the gap analysis",
}


class TransitionError(ValidationError):
    """The requested Queue Transition is not legal."""


@dataclass
class ReviewItem:
    job_key: str
    company: str
    job_title: str
    job_url: str
    match_score: float | None
    match_tier: str
    notes: str = ""


@dataclass
class Conflict:
    job_key: str
    csv_stage: str
    event_stage: str
    message: str = ""


def job_key(company: str, job_title: str, job_url: str = "") -> str:
    """Canonical job key: company|title|url with | sanitized away."""
    def clean(s: str) -> str:
        return re.sub(r"[|｜]+", "／", str(s or "").strip())
    url = clean(job_url) or "no-url"
    return f"{clean(company)}|{clean(job_title)}|{url}"


def row_key(row: dict) -> str:
    """Job key for a job_pool.csv row dict."""
    return job_key(row.get("company", ""), row.get("job_title", ""),
                   row.get("job_url", ""))


def transition(
    key: str,
    from_stage: str,
    to_stage: str,
    actor: str,
    ts: str,
    decision: str = "",
    note: str = "",
) -> MemoryEvent:
    """Validate one Queue Transition and return the MemoryEvent for it.

    Raises TransitionError for anything outside the legal table. The
    caller persists the event (careeros/memory.py); this function never
    writes anything itself.
    """
    if from_stage not in STAGES:
        raise TransitionError(f"unknown from-stage {from_stage!r}")
    if to_stage not in STAGES:
        raise TransitionError(f"unknown to-stage {to_stage!r}")
    if to_stage not in TRANSITIONS.get(from_stage, set()):
        raise TransitionError(
            f"illegal transition {from_stage} -> {to_stage}; "
            f"legal targets: {sorted(TRANSITIONS.get(from_stage, set()))}"
        )
    if (from_stage, to_stage) in USER_ONLY and actor != "user":
        raise TransitionError(
            f"{from_stage} -> {to_stage} requires actor=user (human), "
            f"got actor={actor!r}"
        )
    if to_stage == "Submitted" and decision != "confirmed":
        raise TransitionError(
            "AwaitingSubmit -> Submitted is the Confirmation Gate: "
            "decision must be 'confirmed' by the user"
        )
    if to_stage == "Skipped" and not note.strip():
        raise TransitionError("skipping a job requires a reason in `note`")
    return MemoryEvent(
        ts=ts,
        actor=actor,
        type="stage_transition",
        job_key=key,
        from_stage=from_stage,
        to_stage=to_stage,
        decision=decision,
        note=note,
    )


def review_batch(job_pool_rows: list[dict]) -> list[ReviewItem]:
    """Collect Review-stage rows sorted by Match Score (best first)."""
    items = []
    for row in job_pool_rows:
        if row.get("status", "").strip() != "Review":
            continue
        score = None
        raw = str(row.get("match_score", "")).strip()
        if raw:
            try:
                score = float(raw)
            except ValueError:
                score = None
        items.append(
            ReviewItem(
                job_key=row_key(row),
                company=row.get("company", ""),
                job_title=row.get("job_title", ""),
                job_url=row.get("job_url", ""),
                match_score=score,
                match_tier=str(row.get("match_tier", "")).strip(),
                notes=row.get("notes", ""),
            )
        )
    items.sort(key=lambda i: (i.match_score is None, -(i.match_score or 0)))
    return items


def decision(
    key: str,
    approve: bool,
    actor: str,
    ts: str,
    note: str = "",
) -> MemoryEvent:
    """A Review Decision: approve -> Approved, reject -> Skipped(reason)."""
    if actor != "user":
        raise TransitionError("review decisions require actor=user")
    if approve:
        return MemoryEvent(
            ts=ts, actor=actor, type="review_decided", job_key=key,
            from_stage="Review", to_stage="Approved", decision="approved", note=note,
        )
    if not note.strip():
        raise TransitionError("rejecting a job requires a reason in `note`")
    return MemoryEvent(
        ts=ts, actor=actor, type="review_decided", job_key=key,
        from_stage="Review", to_stage="Skipped", decision="rejected", note=note,
    )


def sync(job_pool_rows: list[dict], events: list[MemoryEvent]) -> list[Conflict]:
    """Compare CSV stages against the latest transition per job key.

    The event log is the write model; the CSV is the read model. When a
    human hand-edits the CSV, the two can disagree — list the conflicts
    instead of silently trusting either side.
    """
    latest: dict[str, MemoryEvent] = {}
    for e in events:
        # Both stage_transition and review_decided events carry the stage
        # the job moved to — replay either, so a hand-edited CSV that
        # diverges after a review decision is surfaced too.
        if e.job_key and e.type in ("stage_transition", "review_decided"):
            latest[e.job_key] = e
    conflicts = []
    for row in job_pool_rows:
        key = row_key(row)
        csv_stage = str(row.get("status", "")).strip()
        event = latest.get(key)
        if event and csv_stage and csv_stage != event.to_stage:
            conflicts.append(
                Conflict(
                    job_key=key,
                    csv_stage=csv_stage,
                    event_stage=event.to_stage,
                    message=f"CSV says {csv_stage!r}, last recorded transition "
                            f"says {event.to_stage!r}",
                )
            )
    return conflicts


def next_action(stage: str) -> str:
    return _NEXT_ACTION.get(stage, f"unknown stage {stage!r}")
