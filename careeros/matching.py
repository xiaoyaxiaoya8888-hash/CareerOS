"""Explainable matching: from Verdicts to a defended Match Score.

The agent judges each Requirement of a JD Analysis against the Candidate
Profile and writes a Verdict (met / partial / gap) with evidence and a
rationale. This module turns those Verdicts into the Match Score with a
fully transparent formula:

    score = 100 * sum(kind_weight * verdict_points) / sum(kind_weight)

  - verdict_points: met = 1.0, partial = 0.5, gap = 0.0
  - kind_weight: authorization 3.0, education 2.0, skill 1.5,
                 experience 1.5, other 1.0
  - hard gate: any must_have requirement judged `gap` caps the score
    below 40 and forces tier No-fit — the job is effectively closed to
    the candidate, whatever the soft skills say.

The engine also re-computes the score from a stored Match Report so a
hand-edited or stale number can never be trusted silently, and aggregates
gap verdicts across many reports into a Skill Gap ranking.

Interface:
    compute_score(verdicts) -> ScoreResult
    validate_report(report) -> ReportCheck
    aggregate_gaps(reports, top_n=10) -> GapAnalysis
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .models import MatchReport, ValidationError, Verdict, norm_key

WEIGHTS = {"skill": 1.5, "education": 2.0, "experience": 1.5,
           "authorization": 3.0, "other": 1.0}
POINTS = {"met": 1.0, "partial": 0.5, "gap": 0.0}
TIERS = [("Strong", 80.0), ("Moderate", 60.0), ("Weak", 40.0), ("No-fit", 0.0)]
MUST_GAP_CAP = 39.0
SCORE_TOLERANCE = 2.0


@dataclass
class ScoreResult:
    score: float
    tier: str
    must_have_gaps: list[str] = field(default_factory=list)
    capped: bool = False
    rationale: str = ""

    def to_dict(self) -> dict:
        return {
            "score": round(self.score, 1),
            "tier": self.tier,
            "must_have_gaps": self.must_have_gaps,
            "capped": self.capped,
            "rationale": self.rationale,
        }


def _tier_for(score: float) -> str:
    for name, floor in TIERS:
        if score >= floor:
            return name
    return "No-fit"


def compute_score(verdicts: list[Verdict]) -> ScoreResult:
    """Apply the documented formula. Pure function of the Verdicts."""
    total_w = 0.0
    earned = 0.0
    must_gaps = [
        v.requirement for v in verdicts if v.must_have and v.verdict == "gap"
    ]
    for v in verdicts:
        w = WEIGHTS.get(v.kind, 1.0)
        total_w += w
        earned += w * POINTS[v.verdict]
    if total_w == 0:
        raise ValidationError("cannot score an empty verdict list")
    score = 100.0 * earned / total_w
    capped = bool(must_gaps)
    if capped:
        score = min(score, MUST_GAP_CAP)
    tier = "No-fit" if capped else _tier_for(score)
    rationale = (
        "score computed as 100 * Σ(weight·points)/Σ(weight); "
        + ("capped below 40 because must-have requirements were judged gap: "
           + ", ".join(must_gaps)
           if capped
           else "no must-have gaps")
    )
    return ScoreResult(score=score, tier=tier, must_have_gaps=must_gaps,
                       capped=capped, rationale=rationale)


@dataclass
class ReportCheck:
    ok: bool
    computed: ScoreResult
    stated_score: float | None
    stated_tier: str
    message: str = ""


def validate_report(report: MatchReport) -> ReportCheck:
    """Recompute the score from Verdicts and compare with the stored one."""
    computed = compute_score(report.verdicts)
    problems = []
    if report.score is not None:
        if abs(report.score - computed.score) > SCORE_TOLERANCE:
            problems.append(
                f"stated score {report.score} differs from computed "
                f"{computed.score:.1f} by more than {SCORE_TOLERANCE}"
            )
    if report.tier and report.tier != computed.tier:
        problems.append(f"stated tier {report.tier!r} != computed {computed.tier!r}")
    return ReportCheck(
        ok=not problems,
        computed=computed,
        stated_score=report.score,
        stated_tier=report.tier,
        message="; ".join(problems),
    )


@dataclass
class GapEntry:
    requirement: str
    kind: str
    count: int
    severity_weight: float
    last_seen: str = ""
    suggestion: str = ""


@dataclass
class GapAnalysis:
    entries: list[GapEntry] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "gaps": [
                {
                    "requirement": e.requirement,
                    "kind": e.kind,
                    "count": e.count,
                    "severity_weight": e.severity_weight,
                    "last_seen": e.last_seen,
                    "suggestion": e.suggestion,
                }
                for e in self.entries
            ]
        }


_SUGGESTIONS = {
    "skill": "补齐该技能：通过课程或一个可展示的项目建立证据，再更新 Evidence Bank",
    "education": "评估该学历门槛是否可通过在职学历/证书满足；否则过滤此类岗位",
    "experience": "用项目经历补充该方向的可验证经验，或优先投递经验要求更低的岗位",
    "authorization": "此类硬性要求无法通过材料改善：在 Job Profile 中加入硬约束，提前过滤",
    "other": "人工评估该要求的真实门槛后，在 Job Profile 中记录约束或规避策略",
}


_norm_key = norm_key  # one canonical normalizer (careeros/models.py)


def aggregate_gaps(reports: list[MatchReport], top_n: int = 10) -> GapAnalysis:
    """Rank requirements repeatedly judged gap/partial across reports.

    Weight = count, doubled for must_have requirements, so a hard barrier
    the candidate keeps hitting outranks a soft nice-to-have.
    """
    stats: dict[str, dict] = {}
    for report in reports:
        for v in report.verdicts:
            if v.verdict not in ("gap", "partial"):
                continue
            key = _norm_key(v.requirement)
            entry = stats.setdefault(
                key,
                {"requirement": v.requirement, "kind": v.kind, "count": 0,
                 "severity": 0.0, "job_key": ""},
            )
            entry["count"] += 1
            entry["severity"] += 2.0 if v.must_have else 1.0
            entry["job_key"] = report.job_key
    ranked = sorted(stats.values(), key=lambda e: (-e["severity"], -e["count"]))
    return GapAnalysis(
        entries=[
            GapEntry(
                requirement=e["requirement"],
                kind=e["kind"],
                count=e["count"],
                severity_weight=e["severity"],
                last_seen=e["job_key"],
                suggestion=_SUGGESTIONS.get(e["kind"], _SUGGESTIONS["other"]),
            )
            for e in ranked[:top_n]
        ]
    )


def load_report(path: str) -> MatchReport:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ValidationError(f"match report not found: {path}")
    except json.JSONDecodeError as e:
        raise ValidationError(f"match report is not valid JSON ({path}): {e}")
    return MatchReport.from_dict(data)
