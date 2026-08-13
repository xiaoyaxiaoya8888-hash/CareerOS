"""Job Profile: scaffold provenance, load/save, audit."""

import json

import pytest

from careeros import profile as profile_mod
from careeros.models import ValidationError


def test_scaffold_carries_goal_and_draft_provenance():
    p = profile_mod.scaffold("AI 方向，大厂，北京")
    assert p.goal_text == "AI 方向，大厂，北京"
    assert p.derived_from_goal and p.confirmed_by == "agent-draft"


def test_save_load_roundtrip(tmp_path):
    path = tmp_path / "profile.json"
    p = profile_mod.scaffold("目标")
    p.role_families = ["AI/大模型"]
    p.locations = ["北京"]
    p.confirmed_by = "user"
    profile_mod.save(str(path), p)
    loaded = profile_mod.load(str(path))
    assert loaded.role_families == ["AI/大模型"]
    assert loaded.confirmed_by == "user"


def test_load_missing_file_raises(tmp_path):
    with pytest.raises(ValidationError, match="not found"):
        profile_mod.load(str(tmp_path / "nope.json"))


def test_load_bad_json_raises(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValidationError, match="not valid JSON"):
        profile_mod.load(str(path))


def test_audit_flags_overlap_and_remote_conflict():
    p = profile_mod.scaffold("g")
    p.role_families = ["后端"]
    p.roles_to_avoid = ["后端"]
    p.remote_policy = "remote"
    p.locations = ["北京"]
    warnings = profile_mod.audit(p)
    assert any("avoid" in w for w in warnings)
    assert any("remote" in w for w in warnings)


def test_audit_clean_profile():
    p = profile_mod.scaffold("g")
    p.role_families = ["AI"]
    p.confirmed_by = "user"
    assert profile_mod.audit(p) == []
