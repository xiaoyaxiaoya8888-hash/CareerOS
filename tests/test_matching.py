"""The Match Score formula: weights, hard gate, tiers, gap aggregation."""

import pytest

from careeros.matching import (
    MUST_GAP_CAP,
    aggregate_gaps,
    compute_score,
    validate_report,
)
from careeros.models import MatchReport, ValidationError, Verdict


def test_all_met_scores_100_strong():
    v = [Verdict(requirement="Python", kind="skill", verdict="met")]
    r = compute_score(v)
    assert r.score == 100.0 and r.tier == "Strong" and not r.capped


def test_weighted_formula_values():
    # skill met (1.5), education gap (2.0) -> 1.5/3.5
    v = [
        Verdict(requirement="Python", kind="skill", verdict="met"),
        Verdict(requirement="硕士", kind="education", verdict="gap"),
    ]
    r = compute_score(v)
    assert r.score == pytest.approx(100 * 1.5 / 3.5, abs=0.1)


def test_partial_counts_half():
    r = compute_score([Verdict(requirement="x", kind="skill", verdict="partial")])
    assert r.score == pytest.approx(50.0, abs=0.1)
    assert r.tier == "Weak"


def test_must_have_gap_caps_and_forces_no_fit():
    v = [
        Verdict(requirement="Python", kind="skill", verdict="met", must_have=True),
        Verdict(requirement="本科以上", kind="education", verdict="gap", must_have=True),
        Verdict(requirement="Kafka", kind="skill", verdict="met"),
        Verdict(requirement="Redis", kind="skill", verdict="met"),
    ]
    r = compute_score(v)
    assert r.capped
    assert r.score <= MUST_GAP_CAP
    assert r.tier == "No-fit"
    assert "本科以上" in r.must_have_gaps


def test_empty_verdicts_rejected():
    with pytest.raises(ValidationError, match="empty"):
        compute_score([])


def test_validate_report_catches_stale_score_and_tier():
    v = [Verdict(requirement="Python", kind="skill", verdict="met")]
    good = MatchReport(job_key="a|b|c", verdicts=v, score=100.0, tier="Strong")
    assert validate_report(good).ok
    stale = MatchReport(job_key="a|b|c", verdicts=v, score=37.0, tier="Weak")
    check = validate_report(stale)
    assert not check.ok
    assert "differs" in check.message and "tier" in check.message
    # a None score (agent did not pre-fill) is fine
    unfilled = MatchReport(job_key="a|b|c", verdicts=v, score=None, tier="")
    assert validate_report(unfilled).ok


def test_aggregate_gaps_ranks_by_severity_and_weights_must_have():
    r1 = MatchReport(job_key="a|b|c", verdicts=[
        Verdict(requirement="Kafka", kind="skill", verdict="gap"),
        Verdict(requirement="硕士学历", kind="education", verdict="gap", must_have=True),
    ])
    r2 = MatchReport(job_key="d|e|f", verdicts=[
        Verdict(requirement="Kafka", kind="skill", verdict="gap"),
    ])
    gaps = aggregate_gaps([r1, r2])
    # Kafka seen twice (severity 2) vs 硕士 seen once with must_have (severity 2)
    assert gaps.entries[0].requirement in ("Kafka", "硕士学历")
    first_severity = gaps.entries[0].severity_weight
    assert all(e.severity_weight <= first_severity for e in gaps.entries[1:])
    assert gaps.entries[0].suggestion  # every gap gets a deterministic suggestion
