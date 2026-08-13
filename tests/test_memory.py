"""Career Memory: append-only log, funnel, gaps, strategy rules."""

import json

import pytest

from careeros import memory as mem
from careeros.models import MemoryEvent, ValidationError

TS = "2026-08-14T10:00:00+08:00"


def _ev(ev_type, actor="agent", job_key="", note=""):
    return MemoryEvent(ts=TS, actor=actor, type=ev_type, job_key=job_key, note=note)


def test_record_then_read_roundtrip(tmp_path):
    path = tmp_path / "events.jsonl"
    mem.record(str(path), _ev("lead_found", job_key="a|b|u", note="src"))
    mem.record(str(path), _ev("review_decided", actor="user", job_key="a|b|u"))
    events = mem.read(str(path))
    assert len(events) == 2
    assert events[0].type == "lead_found" and events[1].actor == "user"


def test_unknown_event_type_rejected(tmp_path):
    with pytest.raises(ValidationError, match="event type"):
        mem.record(str(tmp_path / "e.jsonl"), _ev("yolo"))


def test_corrupt_line_raises(tmp_path):
    path = tmp_path / "e.jsonl"
    path.write_text("{broken\n", encoding="utf-8")
    with pytest.raises(ValidationError, match="corrupt"):
        mem.read(str(path))


def test_funnel_counts_stages():
    rows = [
        {"status": "Pending", "current_stage": ""},
        {"status": "Review", "current_stage": ""},
        {"status": "Review", "current_stage": ""},
        {"status": "Approved", "current_stage": ""},
        {"status": "Submitted", "current_stage": "一面"},
        {"status": "Skipped", "current_stage": ""},
    ]
    f = mem.funnel(rows)
    assert f.discovered == 6
    assert f.reviewed == 2 and f.approved == 1 and f.submitted == 1
    assert f.in_interview == 1 and f.skipped == 1


def test_strategy_recommendations_are_rule_based(tmp_path):
    rows = [
        {"status": "AwaitingSubmit", "current_stage": "", "source": "boss"},
        {"status": "Review", "current_stage": "", "source": "boss"},
        {"status": "Skipped", "current_stage": "", "source": "官网"},
    ]
    report = mem.strategy(rows, mem.GapAnalysis())
    assert any("AwaitingSubmit" in r for r in report["recommendations"])
    assert report["funnel"]["awaiting_submit"] == 1
    sources = {s["source"]: s for s in report["sources"]}
    assert sources["boss"]["submission_rate"] == 0.0


def test_render_strategy_markdown_contains_sections():
    report = {
        "funnel": {"discovered": 3, "reviewed": 1, "approved": 1, "submitted": 1,
                   "in_interview": 1, "offer": 0},
        "conversions": {"discovered_to_reviewed": 0.33, "reviewed_to_approved": 1.0,
                        "approved_to_submitted": 1.0, "submitted_to_interview": 1.0,
                        "submitted_to_offer": 0.0},
        "sources": [{"source": "x", "leads": 3, "submitted": 1, "submission_rate": 0.33}],
        "top_gaps": ["Kafka"],
        "recommendations": ["top recurring gap: Kafka"],
    }
    md = mem.render_strategy_markdown(report)
    assert "## Funnel" in md and "## Top recurring gaps" in md
    assert "## Source effectiveness" in md and "## Recommendations" in md


def test_gap_analysis_reads_reports(tmp_path):
    report = {
        "job_key": "a|b|c",
        "verdicts": [
            {"requirement": "Kafka", "kind": "skill", "must_have": False,
             "verdict": "gap", "candidate_evidence": [], "rationale": "无"}
        ],
        "score": 40.0, "tier": "Weak",
    }
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    gaps = mem.gap_analysis([str(path)])
    assert gaps.entries and gaps.entries[0].requirement == "Kafka"
    assert "补齐" in gaps.entries[0].suggestion
