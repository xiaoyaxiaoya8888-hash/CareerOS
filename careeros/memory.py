"""Career Memory: the append-only event log and everything derived from it.

Events are never edited (docs/adr/0002); corrections are new events. From
the log plus the CSV read models this module derives the funnel, the Skill
Gap ranking, and the Career Strategy Report — all deterministic, no LLM.

Interface:
    record(path, event) -> None
    read(path) -> list[MemoryEvent]
    stage_counts(job_pool_rows) -> dict[str, int]
    funnel(job_pool_rows) -> FunnelStats
    gap_analysis(report_paths: list[str]) -> GapAnalysis
    strategy(job_pool_rows, gaps) -> dict
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from .matching import GapAnalysis, aggregate_gaps, load_report
from .models import MemoryEvent, ValidationError
from .queue import job_key

_EVENT_TYPES = {
    "goal_set", "profile_confirmed", "lead_found", "jd_captured",
    "jd_analyzed", "match_scored", "positioned", "review_decided",
    "stage_transition", "attempt_recorded", "follow_up_added",
    "blocker_recorded", "eval_run",
}


def record(path: str, event: MemoryEvent) -> None:
    if event.type not in _EVENT_TYPES:
        raise ValidationError(f"unknown event type {event.type!r}")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")


def read(path: str) -> list[MemoryEvent]:
    if not os.path.exists(path):
        return []
    events = []
    with open(path, "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
                events.append(MemoryEvent(
                    ts=str(data.get("ts") or ""),
                    actor=str(data.get("actor") or ""),
                    type=str(data.get("type") or ""),
                    job_key=str(data.get("job_key") or ""),
                    from_stage=str(data.get("from_stage") or ""),
                    to_stage=str(data.get("to_stage") or ""),
                    decision=str(data.get("decision") or ""),
                    artifact=str(data.get("artifact") or ""),
                    note=str(data.get("note") or ""),
                ))
            except (json.JSONDecodeError, ValidationError) as e:
                raise ValidationError(f"events line {line_no} is corrupt: {e}") from e
    return events


@dataclass
class FunnelStats:
    discovered: int = 0
    reviewed: int = 0
    approved: int = 0
    filled: int = 0
    awaiting_submit: int = 0
    submitted: int = 0
    in_interview: int = 0
    offer: int = 0
    rejected: int = 0
    skipped: int = 0
    blocked: int = 0

    def to_dict(self) -> dict:
        return self.__dict__

    def conversions(self) -> dict:
        def rate(num: int, den: int) -> float:
            return round(num / den, 4) if den else 0.0
        return {
            "discovered_to_reviewed": rate(self.reviewed, self.discovered),
            "reviewed_to_approved": rate(self.approved, self.reviewed),
            "approved_to_submitted": rate(self.submitted, self.approved),
            "submitted_to_interview": rate(self.in_interview, self.submitted),
            "submitted_to_offer": rate(self.offer, self.submitted),
        }


def stage_counts(job_pool_rows: list[dict]) -> dict[str, int]:
    """Count job_pool rows per pipeline stage (status column)."""
    counts: dict[str, int] = {}
    for row in job_pool_rows:
        stage = str(row.get("status", "")).strip()
        if stage:
            counts[stage] = counts.get(stage, 0) + 1
    return counts


def funnel(job_pool_rows: list[dict]) -> FunnelStats:
    """Count jobs at each stage. Current state comes from the job_pool read
    model; `in_interview` additionally honors the free-text current_stage."""
    stats = FunnelStats()
    stage_counts_ = stage_counts(job_pool_rows)
    for row in job_pool_rows:
        if str(row.get("current_stage", "")).strip():
            stats.in_interview += 1
    stats.reviewed = stage_counts_.get("Review", 0)
    stats.approved = stage_counts_.get("Approved", 0)
    stats.filled = stage_counts_.get("Filling", 0)
    stats.awaiting_submit = stage_counts_.get("AwaitingSubmit", 0)
    stats.submitted = stage_counts_.get("Submitted", 0)
    stats.offer = stage_counts_.get("Offer", 0)
    stats.rejected = stage_counts_.get("Rejected", 0)
    stats.skipped = stage_counts_.get("Skipped", 0)
    stats.blocked = stage_counts_.get("Blocked", 0)
    stats.discovered = sum(stage_counts_.values())
    return stats


def gap_analysis(report_paths: list[str], top_n: int = 10) -> GapAnalysis:
    reports = [load_report(p) for p in report_paths]
    return aggregate_gaps(reports, top_n)


def strategy(job_pool_rows: list[dict], gaps: GapAnalysis) -> dict:
    """Career Strategy Report: funnel + gaps + source effectiveness + rules.

    Every recommendation below is a deterministic rule over recorded data
    — the report contains no generated opinions and no invented numbers.
    """
    f = funnel(job_pool_rows)
    by_source: dict[str, dict] = {}
    for row in job_pool_rows:
        source = str(row.get("source", "")).strip() or "unknown"
        entry = by_source.setdefault(source, {"leads": 0, "submitted": 0})
        entry["leads"] += 1
        if row.get("status", "").strip() == "Submitted":
            entry["submitted"] += 1
    sources = [
        {
            "source": s,
            "leads": v["leads"],
            "submitted": v["submitted"],
            "submission_rate": round(v["submitted"] / v["leads"], 4) if v["leads"] else 0.0,
        }
        for s, v in sorted(by_source.items(), key=lambda kv: -kv[1]["leads"])
    ]
    recommendations: list[str] = []
    if f.awaiting_submit > 0:
        recommendations.append(
            f"{f.awaiting_submit} job(s) sit at AwaitingSubmit — review the "
            "summaries and confirm or edit; nothing is submitted without you"
        )
    if f.approved > 3:
        recommendations.append(
            f"{f.approved} approved jobs are waiting to be filled — run the "
            "filling stage in batches of 2-3 to keep quality high"
        )
    if f.discovered and f.reviewed / f.discovered < 0.5:
        recommendations.append(
            "less than half of discovered jobs reached review — tighten the "
            "Job Profile or screening rules to cut low-fit leads earlier"
        )
    if f.submitted and f.in_interview / f.submitted < 0.3:
        recommendations.append(
            "interview conversion is below 30% — revisit positionings and "
            "evidence strength for the roles actually applied to"
        )
    if gaps.entries:
        top = gaps.entries[0]
        recommendations.append(
            f"top recurring gap: {top.requirement!r} (seen {top.count}x, "
            f"severity {top.severity_weight:.0f}) — {top.suggestion}"
        )
    if not recommendations:
        recommendations.append(
            "not enough history for rule-based recommendations yet — keep "
            "running the loop; every event strengthens the memory"
        )
    return {
        "funnel": f.to_dict(),
        "conversions": f.conversions(),
        "sources": sources,
        "top_gaps": [e.requirement for e in gaps.entries[:5]],
        "recommendations": recommendations,
    }


def render_strategy_markdown(report: dict) -> str:
    lines = ["# Career Strategy Report", ""]
    f = report["funnel"]
    conv = report["conversions"]
    lines.append("## Funnel")
    lines.append("")
    lines.append("| Stage | Count | Conversion |")
    lines.append("|---|---|---|")
    rows = [
        ("Discovered", f["discovered"], ""),
        ("Reviewed", f["reviewed"], f"{conv['discovered_to_reviewed']:.0%}"),
        ("Approved", f["approved"], f"{conv['reviewed_to_approved']:.0%}"),
        ("Submitted", f["submitted"], f"{conv['approved_to_submitted']:.0%}"),
        ("In interview", f["in_interview"], f"{conv['submitted_to_interview']:.0%}"),
        ("Offer", f["offer"], f"{conv['submitted_to_offer']:.0%}"),
    ]
    for name, count, rate in rows:
        lines.append(f"| {name} | {count} | {rate} |")
    lines.append("")
    lines.append("## Top recurring gaps")
    lines.append("")
    for g in report["top_gaps"]:
        lines.append(f"- {g}")
    lines.append("")
    lines.append("## Source effectiveness")
    lines.append("")
    lines.append("| Source | Leads | Submitted | Rate |")
    lines.append("|---|---|---|---|")
    for s in report["sources"]:
        lines.append(
            f"| {s['source']} | {s['leads']} | {s['submitted']} | {s['submission_rate']:.0%} |"
        )
    lines.append("")
    lines.append("## Recommendations")
    lines.append("")
    for r in report["recommendations"]:
        lines.append(f"- {r}")
    lines.append("")
    return "\n".join(lines)
