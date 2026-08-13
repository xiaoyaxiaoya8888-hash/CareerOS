"""Shared data vocabulary: artifact dataclasses and their validators.

Every artifact the agent produces or the engine consumes is represented
here with one canonical shape. The agent writes JSON that conforms to the
templates in templates/; the engine loads it through these classes so bad
shapes fail loudly instead of silently misbehaving downstream.

Nothing here performs I/O or computation — pure data + validation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


class ValidationError(Exception):
    """An artifact failed structural validation."""


_REQUIREMENT_KINDS = {"skill", "education", "experience", "authorization", "other"}
_VERDICTS = {"met", "partial", "gap"}
_CONFIDENCE = {"high", "medium", "low"}
_TIERS = {"Strong", "Moderate", "Weak", "No-fit"}
_STRENGTH_LEVELS = {"emphasize", "reorder", "rephrase"}
_EVIDENCE_KINDS = {"internship", "project", "course", "award", "certificate", "other"}


_NORM_STRIP = re.compile(r"[\s，。、；：（）()【】\[\]/\\·\-]+")


def norm_key(text: str) -> str:
    """Canonical comparison key for requirement/skill text.

    One normalizer for every place the engine compares free text from the
    agent (eval suites, gap aggregation) so the comparison rules can't drift.
    """
    return _NORM_STRIP.sub("", text).lower()


def _str(d: dict, key: str, ctx: str, default: str = "") -> str:
    v = d.get(key, default)
    if not isinstance(v, str):
        raise ValidationError(f"{ctx}.{key}: expected string, got {type(v).__name__}")
    return v


def _str_list(d: dict, key: str, ctx: str) -> list[str]:
    v = d.get(key, [])
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise ValidationError(f"{ctx}.{key}: expected list of strings")
    return list(v)


def _int_or_none(d: dict, key: str, ctx: str):
    v = d.get(key)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValidationError(f"{ctx}.{key}: expected number or null")
    return int(v)


def _datetime(value: str, ctx: str) -> str:
    if not re.match(r"^\d{4}-\d{2}-\d{2}[T ][0-9:.+-]+$", value):
        raise ValidationError(f"{ctx}: expected ISO timestamp, got {value!r}")
    return value


@dataclass
class JobProfile:
    """Structured search target derived from a natural-language Job Goal."""

    goal_text: str
    role_families: list[str]
    secondary_role_families: list[str] = field(default_factory=list)
    roles_to_avoid: list[str] = field(default_factory=list)
    seniority: str = ""
    locations: list[str] = field(default_factory=list)
    industries: list[str] = field(default_factory=list)
    company_preferences: list[str] = field(default_factory=list)
    compensation_min: int | None = None
    compensation_max: int | None = None
    remote_policy: str = ""
    hard_constraints: list[str] = field(default_factory=list)
    dealbreakers: list[str] = field(default_factory=list)
    version: int = 1
    derived_from_goal: bool = True
    confirmed_by: str = ""
    updated_at: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "JobProfile":
        ctx = "job_profile"
        try:
            goal = _str(d, "goal_text", ctx)
            p = cls(
                goal_text=goal,
                role_families=_str_list(d, "role_families", ctx),
                secondary_role_families=_str_list(d, "secondary_role_families", ctx),
                roles_to_avoid=_str_list(d, "roles_to_avoid", ctx),
                seniority=_str(d, "seniority", ctx),
                locations=_str_list(d, "locations", ctx),
                industries=_str_list(d, "industries", ctx),
                company_preferences=_str_list(d, "company_preferences", ctx),
                compensation_min=_int_or_none(d, "compensation_min", ctx),
                compensation_max=_int_or_none(d, "compensation_max", ctx),
                remote_policy=_str(d, "remote_policy", ctx),
                hard_constraints=_str_list(d, "hard_constraints", ctx),
                dealbreakers=_str_list(d, "dealbreakers", ctx),
                version=int(d.get("version", 1)),
                derived_from_goal=bool(d.get("derived_from_goal", True)),
                confirmed_by=_str(d, "confirmed_by", ctx),
                updated_at=_str(d, "updated_at", ctx),
            )
        except (TypeError, ValueError) as e:
            raise ValidationError(f"{ctx}: {e}") from e
        p.validate()
        return p

    def validate(self) -> None:
        if not self.goal_text.strip():
            raise ValidationError("job_profile.goal_text: must not be empty")
        if not self.role_families:
            raise ValidationError(
                "job_profile.role_families: at least one role family required"
            )
        if self.compensation_min is not None and self.compensation_max is not None:
            if self.compensation_min > self.compensation_max:
                raise ValidationError(
                    "job_profile.compensation: min exceeds max"
                )
        if self.remote_policy not in ("", "onsite", "hybrid", "remote"):
            raise ValidationError(
                f"job_profile.remote_policy: unknown policy {self.remote_policy!r}"
            )

    def to_dict(self) -> dict:
        return {
            "goal_text": self.goal_text,
            "role_families": self.role_families,
            "secondary_role_families": self.secondary_role_families,
            "roles_to_avoid": self.roles_to_avoid,
            "seniority": self.seniority,
            "locations": self.locations,
            "industries": self.industries,
            "company_preferences": self.company_preferences,
            "compensation_min": self.compensation_min,
            "compensation_max": self.compensation_max,
            "remote_policy": self.remote_policy,
            "hard_constraints": self.hard_constraints,
            "dealbreakers": self.dealbreakers,
            "version": self.version,
            "derived_from_goal": self.derived_from_goal,
            "confirmed_by": self.confirmed_by,
            "updated_at": self.updated_at,
        }


@dataclass
class Requirement:
    text: str
    kind: str = "skill"
    must_have: bool = False
    confidence: str = "medium"

    def __post_init__(self):
        if self.kind not in _REQUIREMENT_KINDS:
            raise ValidationError(
                f"requirement.kind: unknown kind {self.kind!r} for {self.text!r}"
            )
        if self.confidence not in _CONFIDENCE:
            raise ValidationError(
                f"requirement.confidence: unknown value {self.confidence!r}"
            )
        if not self.text.strip():
            raise ValidationError("requirement.text: must not be empty")

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "kind": self.kind,
            "must_have": self.must_have,
            "confidence": self.confidence,
        }


@dataclass
class JDAnalysis:
    """Structured extraction from one JD. Produced by the agent, validated here."""

    job_key: str = ""
    role_title: str = ""
    company: str = ""
    summary: str = ""
    responsibilities: list[dict] = field(default_factory=list)
    requirements: list[Requirement] = field(default_factory=list)
    tech_stack: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    education_degree: str = ""
    experience_years_min: int | None = None
    experience_years_max: int | None = None
    produced_by: str = "agent"
    produced_at: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "JDAnalysis":
        ctx = "jd_analysis"
        try:
            reqs = [
                Requirement(
                    text=str(r.get("text", "")).strip(),
                    kind=str(r.get("kind", "skill")),
                    must_have=bool(r.get("must_have", False)),
                    confidence=str(r.get("confidence", "medium")),
                )
                for r in d.get("requirements", [])
            ]
            resp = []
            for r in d.get("responsibilities", []):
                if not isinstance(r, dict) or not str(r.get("text", "")).strip():
                    raise ValidationError(f"{ctx}.responsibilities: bad entry {r!r}")
                conf = str(r.get("confidence", "medium"))
                if conf not in _CONFIDENCE:
                    raise ValidationError(f"{ctx}.responsibilities: confidence {conf!r}")
                resp.append({"text": str(r["text"]).strip(), "confidence": conf})
            a = cls(
                job_key=_str(d, "job_key", ctx),
                role_title=_str(d, "role_title", ctx),
                company=_str(d, "company", ctx),
                summary=_str(d, "summary", ctx),
                responsibilities=resp,
                requirements=reqs,
                tech_stack=[s.strip() for s in _str_list(d, "tech_stack", ctx)],
                keywords=[k.strip() for k in _str_list(d, "keywords", ctx)],
                education_degree=_str(d, "education_degree", ctx),
                experience_years_min=_int_or_none(d, "experience_years_min", ctx),
                experience_years_max=_int_or_none(d, "experience_years_max", ctx),
                produced_by=_str(d, "produced_by", ctx, default="agent"),
                produced_at=_str(d, "produced_at", ctx),
            )
        except (TypeError, ValueError, KeyError) as e:
            raise ValidationError(f"{ctx}: {e}") from e
        a.validate()
        return a

    def validate(self) -> None:
        if self.job_key and "|" not in self.job_key:
            raise ValidationError("jd_analysis.job_key: expected company|title|url")
        if not self.requirements:
            raise ValidationError("jd_analysis.requirements: must not be empty")
        if self.experience_years_min is not None and self.experience_years_max is not None:
            if self.experience_years_min > self.experience_years_max:
                raise ValidationError("jd_analysis.experience_years: min exceeds max")

    def to_dict(self) -> dict:
        return {
            "job_key": self.job_key,
            "role_title": self.role_title,
            "company": self.company,
            "summary": self.summary,
            "responsibilities": self.responsibilities,
            "requirements": [r.to_dict() for r in self.requirements],
            "tech_stack": self.tech_stack,
            "keywords": self.keywords,
            "education_degree": self.education_degree,
            "experience_years_min": self.experience_years_min,
            "experience_years_max": self.experience_years_max,
            "produced_by": self.produced_by,
            "produced_at": self.produced_at,
        }


@dataclass
class Verdict:
    requirement: str
    kind: str = "skill"
    must_have: bool = False
    verdict: str = "gap"
    candidate_evidence: list[str] = field(default_factory=list)
    rationale: str = ""

    def __post_init__(self):
        if self.kind not in _REQUIREMENT_KINDS:
            raise ValidationError(f"verdict.kind: unknown kind {self.kind!r}")
        if self.verdict not in _VERDICTS:
            raise ValidationError(
                f"verdict.verdict: {self.verdict!r} for {self.requirement!r}"
            )
        if not self.requirement.strip():
            raise ValidationError("verdict.requirement: must not be empty")

    def to_dict(self) -> dict:
        return {
            "requirement": self.requirement,
            "kind": self.kind,
            "must_have": self.must_have,
            "verdict": self.verdict,
            "candidate_evidence": self.candidate_evidence,
            "rationale": self.rationale,
        }


@dataclass
class MatchReport:
    """Explainable comparison: Verdicts + engine-computed score and tier."""

    job_key: str
    verdicts: list[Verdict]
    score: float | None = None
    tier: str = ""
    gaps: list[dict] = field(default_factory=list)
    notes: str = ""
    produced_by: str = "agent"
    produced_at: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "MatchReport":
        ctx = "match_report"
        try:
            verdicts = [
                Verdict(
                    requirement=str(v.get("requirement", "")).strip(),
                    kind=str(v.get("kind", "skill")),
                    must_have=bool(v.get("must_have", False)),
                    verdict=str(v.get("verdict", "gap")),
                    candidate_evidence=list(v.get("candidate_evidence", [])),
                    rationale=str(v.get("rationale", "")),
                )
                for v in d.get("verdicts", [])
            ]
            score = d.get("score")
            if score is not None:
                if isinstance(score, bool) or not isinstance(score, (int, float)):
                    raise ValidationError(f"{ctx}.score: expected number or null")
                score = float(score)
            tier = str(d.get("tier", ""))
            if tier and tier not in _TIERS:
                raise ValidationError(f"{ctx}.tier: unknown tier {tier!r}")
            m = cls(
                job_key=_str(d, "job_key", ctx),
                verdicts=verdicts,
                score=score,
                tier=tier,
                gaps=list(d.get("gaps", [])),
                notes=_str(d, "notes", ctx),
                produced_by=_str(d, "produced_by", ctx, default="agent"),
                produced_at=_str(d, "produced_at", ctx),
            )
        except (TypeError, ValueError, KeyError) as e:
            raise ValidationError(f"{ctx}: {e}") from e
        m.validate()
        return m

    def validate(self) -> None:
        if not self.job_key or "|" not in self.job_key:
            raise ValidationError("match_report.job_key: expected company|title|url")
        if not self.verdicts:
            raise ValidationError("match_report.verdicts: must not be empty")

    def to_dict(self) -> dict:
        return {
            "job_key": self.job_key,
            "verdicts": [v.to_dict() for v in self.verdicts],
            "score": self.score,
            "tier": self.tier,
            "gaps": self.gaps,
            "notes": self.notes,
            "produced_by": self.produced_by,
            "produced_at": self.produced_at,
        }


@dataclass
class Claim:
    section: str
    claim: str
    evidence_ids: list[str]
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "section": self.section,
            "claim": self.claim,
            "evidence_ids": self.evidence_ids,
            "note": self.note,
        }


@dataclass
class Positioning:
    """Fact-locked tailoring plan for one Job Lead."""

    job_key: str
    base_resume_ref: str
    selected_experiences: list[str]
    strength_level: str = "rephrase"
    bullets: list[Claim] = field(default_factory=list)
    excluded_claims: list[dict] = field(default_factory=list)
    produced_by: str = "agent"
    produced_at: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "Positioning":
        ctx = "positioning"
        try:
            level = _str(d, "strength_level", ctx, default="rephrase")
            if level not in _STRENGTH_LEVELS:
                raise ValidationError(
                    f"{ctx}.strength_level: unknown level {level!r}"
                )
            bullets = [
                Claim(
                    section=str(b.get("section", "")),
                    claim=str(b.get("claim", "")),
                    evidence_ids=list(b.get("evidence_ids", [])),
                    note=str(b.get("note", "")),
                )
                for b in d.get("bullets", [])
            ]
            p = cls(
                job_key=_str(d, "job_key", ctx),
                base_resume_ref=_str(d, "base_resume_ref", ctx),
                selected_experiences=_str_list(d, "selected_experiences", ctx),
                strength_level=level,
                bullets=bullets,
                excluded_claims=list(d.get("excluded_claims", [])),
                produced_by=_str(d, "produced_by", ctx, default="agent"),
                produced_at=_str(d, "produced_at", ctx),
            )
        except (TypeError, ValueError, KeyError) as e:
            raise ValidationError(f"{ctx}: {e}") from e
        p.validate()
        return p

    def __post_init__(self):
        # Accept either Claim objects (programmatic use) or the dict shape
        # from JSON (templates, tests) — coerce once, at the seam.
        coerced = []
        for b in self.bullets:
            if isinstance(b, Claim):
                coerced.append(b)
            elif isinstance(b, dict):
                coerced.append(Claim(
                    section=str(b.get("section", "")),
                    claim=str(b.get("claim", "")),
                    evidence_ids=[str(e) for e in b.get("evidence_ids", [])],
                    note=str(b.get("note", "")),
                ))
            else:
                raise ValidationError(
                    f"positioning.bullets: expected Claim or dict, got {type(b).__name__}"
                )
        self.bullets = coerced

    def validate(self) -> None:
        if not self.job_key or "|" not in self.job_key:
            raise ValidationError("positioning.job_key: expected company|title|url")
        for i, b in enumerate(self.bullets):
            if not b.claim.strip():
                raise ValidationError(f"positioning.bullets[{i}].claim: empty")
            if not b.evidence_ids:
                raise ValidationError(
                    f"positioning.bullets[{i}].evidence_ids: "
                    f"claim {b.claim[:20]!r} has no Evidence Link"
                )

    def to_dict(self) -> dict:
        return {
            "job_key": self.job_key,
            "base_resume_ref": self.base_resume_ref,
            "selected_experiences": self.selected_experiences,
            "strength_level": self.strength_level,
            "bullets": [b.to_dict() for b in self.bullets],
            "excluded_claims": self.excluded_claims,
            "produced_by": self.produced_by,
            "produced_at": self.produced_at,
        }


@dataclass
class Evidence:
    id: str
    kind: str
    title: str
    organization: str = ""
    period: str = ""
    role: str = ""
    facts: list[str] = field(default_factory=list)
    artifacts: list[str] = field(default_factory=list)
    verified_by: str = ""
    notes: str = ""

    def __post_init__(self):
        if self.kind not in _EVIDENCE_KINDS:
            raise ValidationError(f"evidence {self.id}: unknown kind {self.kind!r}")
        if not self.id.strip() or not self.title.strip():
            raise ValidationError("evidence: id and title are required")
        if not self.facts:
            raise ValidationError(
                f"evidence {self.id}: at least one fact is required — "
                "facts are what Claims may rephrase"
            )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "organization": self.organization,
            "period": self.period,
            "role": self.role,
            "facts": self.facts,
            "artifacts": self.artifacts,
            "verified_by": self.verified_by,
            "notes": self.notes,
        }


@dataclass
class MemoryEvent:
    ts: str
    actor: str
    type: str
    job_key: str = ""
    from_stage: str = ""
    to_stage: str = ""
    decision: str = ""
    artifact: str = ""
    note: str = ""

    def __post_init__(self):
        if self.actor not in ("agent", "user"):
            raise ValidationError(f"event.actor: unknown actor {self.actor!r}")
        _datetime(self.ts, "event.ts")

    def to_dict(self) -> dict:
        return {
            "ts": self.ts,
            "actor": self.actor,
            "type": self.type,
            "job_key": self.job_key,
            "from_stage": self.from_stage,
            "to_stage": self.to_stage,
            "decision": self.decision,
            "artifact": self.artifact,
            "note": self.note,
        }
