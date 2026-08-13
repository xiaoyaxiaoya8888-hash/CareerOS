"""Schema validators: bad shapes fail loudly, good shapes pass."""

import pytest

from careeros.models import (
    Evidence,
    JDAnalysis,
    JobProfile,
    MatchReport,
    Positioning,
    ValidationError,
    Verdict,
)


def test_job_profile_requires_goal_and_role_families():
    with pytest.raises(ValidationError, match="goal_text"):
        JobProfile.from_dict({"role_families": ["x"]})
    with pytest.raises(ValidationError, match="role_families"):
        JobProfile.from_dict({"goal_text": "g"})


def test_job_profile_compensation_inversion_rejected():
    with pytest.raises(ValidationError, match="min exceeds max"):
        JobProfile.from_dict(
            {"goal_text": "g", "role_families": ["x"],
             "compensation_min": 20000, "compensation_max": 15000}
        )


def test_job_profile_bad_remote_policy_rejected():
    with pytest.raises(ValidationError, match="remote_policy"):
        JobProfile.from_dict(
            {"goal_text": "g", "role_families": ["x"], "remote_policy": "teleport"}
        )


def test_requirement_kind_and_confidence_checked():
    with pytest.raises(ValidationError, match="kind"):
        Verdict(requirement="r", kind="vibe")
    with pytest.raises(ValidationError, match="verdict"):
        Verdict(requirement="r", verdict="maybe")


def test_jd_analysis_requires_requirements_and_job_key_shape():
    with pytest.raises(ValidationError, match="requirements"):
        JDAnalysis.from_dict({"job_key": "a|b|url"})
    with pytest.raises(ValidationError, match="job_key"):
        JDAnalysis.from_dict(
            {"job_key": "nopipes",
             "requirements": [{"text": "Python"}]}
        )


def test_match_report_requires_job_key_and_verdicts():
    with pytest.raises(ValidationError, match="verdicts"):
        MatchReport.from_dict({"job_key": "a|b|c"})
    with pytest.raises(ValidationError, match="tier"):
        MatchReport.from_dict(
            {"job_key": "a|b|c", "tier": "Legendary",
             "verdicts": [{"requirement": "x"}]}
        )


def test_positioning_bullets_need_evidence_links():
    with pytest.raises(ValidationError, match="Evidence Link"):
        Positioning.from_dict(
            {"job_key": "a|b|c", "base_resume_ref": "r.md",
             "selected_experiences": [],
             "bullets": [{"section": "s", "claim": "无证据的主张"}]}
        )


def test_evidence_needs_facts():
    with pytest.raises(ValidationError, match="fact"):
        Evidence(id="e1", kind="project", title="t", facts=[])
    with pytest.raises(ValidationError, match="kind"):
        Evidence(id="e1", kind="unicorn", title="t", facts=["f"])


def test_valid_artifacts_roundtrip():
    profile = JobProfile.from_dict(
        {"goal_text": "g", "role_families": ["AI"], "confirmed_by": "user"}
    )
    assert profile.to_dict()["role_families"] == ["AI"]
    verdicts = [Verdict(requirement="Python", verdict="met")]
    report = MatchReport(job_key="a|b|c", verdicts=verdicts, score=90.0, tier="Strong")
    d = report.to_dict()
    assert MatchReport.from_dict(d).tier == "Strong"
