"""The queue state machine: legal moves, gates, review, sync."""

import pytest

from careeros import queue as q
from careeros.models import MemoryEvent
from careeros.queue import TransitionError, job_key


def test_happy_path_to_submitted():
    path = [
        ("Pending", "Review", "agent"),
        ("Review", "Approved", "user"),
        ("Approved", "Filling", "agent"),
        ("Filling", "AwaitingSubmit", "agent"),
        ("AwaitingSubmit", "Submitted", "user"),
    ]
    for i, (frm, to, actor) in enumerate(path):
        event = q.transition("c|t|u", frm, to, actor, ts=f"2026-08-14T00:00:{i:02d}+08:00",
                              decision="confirmed" if to == "Submitted" else "")
        assert isinstance(event, MemoryEvent)
        assert event.type == "stage_transition"


def test_submitted_only_from_awaiting_submit():
    with pytest.raises(TransitionError, match="illegal"):
        q.transition("k", "Filling", "Submitted", "user", ts="2026-08-14T00:00:00+08:00",
                     decision="confirmed")


def test_agent_cannot_cross_the_confirmation_gate():
    with pytest.raises(TransitionError, match="requires actor=user"):
        q.transition("k", "AwaitingSubmit", "Submitted", "agent",
                     ts="2026-08-14T00:00:00+08:00", decision="confirmed")


def test_user_confirmation_requires_explicit_decision():
    with pytest.raises(TransitionError, match="confirmed"):
        q.transition("k", "AwaitingSubmit", "Submitted", "user",
                     ts="2026-08-14T00:00:00+08:00")


def test_review_decision_is_user_only():
    with pytest.raises(TransitionError, match="actor=user"):
        q.transition("k", "Review", "Approved", "agent", ts="2026-08-14T00:00:00+08:00")
    with pytest.raises(TransitionError, match="actor=user"):
        q.decision("k", approve=True, actor="agent", ts="2026-08-14T00:00:00+08:00")


def test_skip_requires_reason():
    with pytest.raises(TransitionError, match="reason"):
        q.transition("k", "Pending", "Skipped", "agent", ts="2026-08-14T00:00:00+08:00")


def test_offer_and_rejected_are_terminal():
    with pytest.raises(TransitionError, match="illegal"):
        q.transition("k", "Offer", "Submitted", "user", ts="2026-08-14T00:00:00+08:00")


def test_blocked_can_reattach_after_fix():
    ev = q.transition("k", "Blocked", "Approved", "agent", ts="2026-08-14T00:00:00+08:00")
    assert ev.to_stage == "Approved"


def test_job_key_sanitizes_pipes():
    assert job_key("A|B", "t", "u") == "A／B|t|u"
    assert job_key("A", "t", "") == "A|t|no-url"


def test_review_batch_sorted_by_score_desc():
    rows = [
        {"company": "a", "job_title": "x", "job_url": "", "status": "Review",
         "match_score": "55", "match_tier": "Weak", "notes": ""},
        {"company": "b", "job_title": "y", "job_url": "", "status": "Review",
         "match_score": "88", "match_tier": "Strong", "notes": ""},
        {"company": "c", "job_title": "z", "job_url": "", "status": "Pending",
         "match_score": "99", "match_tier": "", "notes": ""},
    ]
    items = q.review_batch(rows)
    assert [i.company for i in items] == ["b", "a"]  # Pending row excluded


def test_decision_approve_and_reject():
    ok = q.decision("k", approve=True, actor="user", ts="2026-08-14T00:00:00+08:00")
    assert ok.to_stage == "Approved"
    rejected = q.decision("k", approve=False, actor="user",
                          ts="2026-08-14T00:00:00+08:00", note="薪资不匹配")
    assert rejected.to_stage == "Skipped" and rejected.decision == "rejected"
    with pytest.raises(TransitionError, match="reason"):
        q.decision("k", approve=False, actor="user", ts="2026-08-14T00:00:00+08:00")


def test_sync_flags_hand_edited_csv():
    rows = [{"company": "a", "job_title": "x", "job_url": "u", "status": "Submitted"}]
    events = [MemoryEvent(ts="2026-08-14T00:00:00+08:00", actor="user",
                          type="stage_transition", job_key="a|x|u",
                          from_stage="Review", to_stage="Approved")]
    conflicts = q.sync(rows, events)
    assert len(conflicts) == 1
    assert "Submitted" in conflicts[0].message
    rows[0]["status"] = "Approved"
    assert q.sync(rows, events) == []


def test_next_action_never_submits_without_gate():
    assert "STOP" in q.next_action("AwaitingSubmit")
