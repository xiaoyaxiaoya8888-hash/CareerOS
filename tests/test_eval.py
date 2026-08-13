"""Evaluation harness: run each suite against tiny synthetic dirs."""

import json

import pytest

from careeros import eval as eval_mod
from careeros.eval import run

JD_GOLDEN = {
    "job_key": "a|b|c",
    "requirements": [{"text": "Python", "kind": "skill", "must_have": True}],
    "responsibilities": [{"text": "开发推荐系统", "confidence": "high"}],
    "tech_stack": ["Python", "Redis"],
    "keywords": ["推荐系统"],
    "education_degree": "本科",
    "experience_years_min": 1,
}


def _write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def test_jd_parse_perfect_system(tmp_path):
    golden, system = tmp_path / "golden", tmp_path / "system"
    golden.mkdir(), system.mkdir()
    _write(golden / "001.json", JD_GOLDEN)
    _write(system / "001.json", JD_GOLDEN)
    result = run("jd_parse", str(golden), str(system))
    assert result.n_files == 1
    assert result.aggregate["overall_f1"] == 1.0


def test_jd_parse_imperfect_system(tmp_path):
    golden, system = tmp_path / "golden", tmp_path / "system"
    golden.mkdir(), system.mkdir()
    _write(golden / "001.json", JD_GOLDEN)
    wrong = dict(JD_GOLDEN, requirements=[{"text": "Java", "kind": "skill"}],
                 tech_stack=[], keywords=[])
    _write(system / "001.json", wrong)
    result = run("jd_parse", str(golden), str(system))
    assert result.aggregate["requirements_recall"] == 0.0
    assert result.aggregate["overall_f1"] < 1.0


def test_matching_suite(tmp_path):
    golden, system = tmp_path / "golden", tmp_path / "system"
    golden.mkdir(), system.mkdir()
    good = {
        "job_key": "a|b|c",
        "verdicts": [{"requirement": "Python", "kind": "skill", "verdict": "met"}],
        "score": 100.0, "tier": "Strong",
    }
    _write(golden / "001.json", good)
    _write(system / "001.json", good)
    result = run("matching", str(golden), str(system))
    assert result.aggregate["verdict_accuracy"] == 1.0
    assert result.aggregate["tier_accuracy"] == 1.0


def test_fact_consistency_suite(tmp_path):
    golden, system = tmp_path / "golden", tmp_path / "system"
    golden.mkdir(), system.mkdir()
    bank = {"evidences": [{
        "id": "prj-1", "kind": "project", "title": "推荐系统",
        "facts": ["点击率提升 30%"], "organization": "", "period": "",
        "role": "", "artifacts": [], "verified_by": "", "notes": "",
    }]}
    profile = {"skills": ["Python"], "education": [], "experience": []}
    _write(golden / "evidence_bank.json", bank)
    _write(golden / "candidate_profile.json", profile)
    clean = {
        "job_key": "a|b|c", "base_resume_ref": "r.md",
        "selected_experiences": ["prj-1"], "strength_level": "rephrase",
        "bullets": [{"section": "项目", "claim": "将点击率提升 30%",
                     "evidence_ids": ["prj-1"]}],
    }
    planted = {
        "job_key": "a|b|c", "base_resume_ref": "r.md",
        "selected_experiences": ["prj-1"], "strength_level": "rephrase",
        "bullets": [{"section": "项目", "claim": "将点击率提升 90%",
                     "evidence_ids": ["prj-1"]}],
    }
    _write(system / "clean.json", clean)
    _write(system / "planted.json", planted)
    _write(golden / "labels.json", {
        "clean.json": {"violations": []},
        "planted.json": {"violations": ["unverified_metric"]},
    })
    result = run("fact_consistency", str(golden), str(system))
    assert result.aggregate["violation_precision"] == 1.0
    assert result.aggregate["violation_recall"] == 1.0
    assert result.aggregate["file_accuracy"] == 1.0


def test_form_filling_suite(tmp_path):
    golden, system = tmp_path / "golden", tmp_path / "system"
    golden.mkdir(), system.mkdir()
    _write(golden / "answers.json", {"answers": {
        "name": "周岚", "city": "北京", "salary": "15-20k"}})
    _write(system / "answers.json", {"answers": {
        "name": "周岚", "city": "北京", "salary": "15k-20k"}})
    result = run("form_filling", str(golden), str(system))
    assert result.aggregate["field_accuracy"] == pytest.approx(2 / 3, abs=1e-4)
    assert any(not f["ok"] for f in result.file_results)


def test_unknown_suite_rejected(tmp_path):
    from careeros.models import ValidationError
    import pytest
    with pytest.raises(ValidationError, match="unknown suite"):
        run("vibes", str(tmp_path), str(tmp_path))
