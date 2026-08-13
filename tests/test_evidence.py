"""Fact Lock checks: entities, metrics, links — deterministic half."""

import pytest

from careeros import evidence as ev
from careeros.models import Evidence, Positioning, ValidationError

BANK = {
    "prj-1": Evidence(
        id="prj-1", kind="project", title="电商推荐系统",
        organization="星海大学", period="2025-03 ~ 2025-08", role="核心开发",
        facts=["使用 Python 和 Redis 实现推荐接口", "点击率提升 30%",
               "服务 100万 用户", "获得校创新大赛一等奖"],
        artifacts=["https://github.com/example/reco"],
    ),
    "exp-1": Evidence(
        id="exp-1", kind="internship", title="云帆智能后端实习",
        organization="云帆智能", period="2025-06 ~ 2025-09", role="后端实习生",
        facts=["参与订单服务开发", "接口 QPS 达到 5000"],
    ),
}
WHITELIST = ["Python", "Redis", "星海大学", "云帆智能"]


def _positioning(bullets):
    return Positioning(
        job_key="c|t|u", base_resume_ref="resume.md",
        selected_experiences=["prj-1"], bullets=bullets,
    )


def test_clean_positioning_passes():
    p = _positioning([
        {"section": "项目经历", "claim": "使用 Python 和 Redis 实现推荐接口，"
                                          "将点击率提升 30%",
         "evidence_ids": ["prj-1"]},
    ])
    report = ev.check(p, BANK, WHITELIST)
    assert report.ok, report.violations


def test_unknown_evidence_id_flagged():
    p = _positioning([
        {"section": "项目经历", "claim": "写了一些东西",
         "evidence_ids": ["ghost-9"]},
    ])
    report = ev.check(p, BANK, WHITELIST)
    assert any(v.code == "unknown_evidence" for v in report.violations)


def test_unverified_entity_flagged():
    p = _positioning([
        {"section": "实习经历", "claim": "在腾讯科技参与订单服务开发",
         "evidence_ids": ["exp-1"]},
    ])
    report = ev.check(p, BANK, WHITELIST)
    assert any(v.code == "unverified_entity" and v.token == "腾讯科技"
               for v in report.violations)


def test_unverified_metric_flagged():
    p = _positioning([
        {"section": "项目经历", "claim": "将点击率提升 55%",
         "evidence_ids": ["prj-1"]},
    ])
    report = ev.check(p, BANK, WHITELIST)
    assert any(v.code == "unverified_metric" and v.token == "55%"
               for v in report.violations)


def test_verified_metric_and_entity_pass():
    p = _positioning([
        {"section": "实习经历", "claim": "在云帆智能实现接口，QPS 达到 5000",
         "evidence_ids": ["exp-1"]},
    ])
    report = ev.check(p, BANK, WHITELIST)
    assert report.ok, report.violations


def test_bare_years_are_dates_not_metrics():
    p = _positioning([
        {"section": "项目经历", "claim": "2025 年参与推荐系统开发",
         "evidence_ids": ["prj-1"]},
    ])
    report = ev.check(p, BANK, WHITELIST)
    assert all(v.code != "unverified_metric" for v in report.violations)


def test_whitelisted_skill_mentions_pass():
    p = _positioning([
        {"section": "技能", "claim": "熟悉 Python 与 Redis",
         "evidence_ids": ["prj-1"]},
    ])
    assert ev.check(p, BANK, WHITELIST).ok


def test_low_support_triggers_warning_not_violation():
    p = _positioning([
        {"section": "项目经历", "claim": "这段文字与证据几乎毫无关联的词汇堆砌",
         "evidence_ids": ["prj-1"]},
    ])
    report = ev.check(p, BANK, WHITELIST)
    assert report.ok  # no entities/metrics, so no hard violation
    assert any("backed" in w for w in report.warnings)


def test_build_whitelist_reads_profile_sections():
    profile = {
        "skills": ["Go", "Kafka"],
        "education": [{"school": "星河大学"}],
        "experience": [{"company": "极点网络"}],
    }
    wl = ev.build_whitelist(profile)
    assert set(wl) == {"Go", "Kafka", "星河大学", "极点网络"}


def test_load_bank_rejects_duplicates(tmp_path):
    import json
    path = tmp_path / "bank.json"
    path.write_text(json.dumps({"evidences": [
        {"id": "x", "kind": "project", "title": "t", "facts": ["f"]},
        {"id": "x", "kind": "project", "title": "t2", "facts": ["f"]},
    ]}), encoding="utf-8")
    with pytest.raises(ValidationError, match="duplicate"):
        ev.load_bank(str(path))
