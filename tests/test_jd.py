"""JD Analysis: keyword baseline and golden-set scoring."""

from careeros import jd as jd_mod
from careeros.models import JDAnalysis, Requirement


def _analysis(**kw):
    base = {
        "job_key": "a|b|c", "role_title": "t", "company": "a", "summary": "",
        "responsibilities": [{"text": "负责推荐系统开发", "confidence": "high"}],
        "requirements": [Requirement(text="Python", kind="skill")],
        "tech_stack": ["Python", "Redis"], "keywords": ["推荐系统"],
        "education_degree": "本科", "experience_years_min": 1,
    }
    base.update(kw)
    return JDAnalysis(**base)


def test_extract_keywords_finds_tech_and_chinese():
    text = ("负责推荐系统的 Python 后端开发，使用 Redis 做缓存，"
            "熟悉大模型微调与 RAG，参与微服务架构设计。")
    kws = jd_mod.extract_keywords(text, top_n=5)
    assert "python" in kws and "redis" in kws
    assert any("推荐" in k for k in kws)


def test_score_analysis_perfect_match_is_1():
    golden = _analysis()
    fields = jd_mod.score_analysis(_analysis(), golden)
    assert fields["requirements"]["f1"] == 1.0
    assert fields["tech_stack"]["f1"] == 1.0
    assert fields["education_degree"]["exact"] == 1.0
    assert fields["overall_f1"] == 1.0


def test_score_analysis_empty_system_is_zero_recall():
    golden = _analysis()
    system = _analysis(
        responsibilities=[], requirements=[], tech_stack=[], keywords=[],
        education_degree="", experience_years_min=None,
    )
    fields = jd_mod.score_analysis(system, golden)
    assert fields["requirements"]["recall"] == 0.0
    assert fields["requirements"]["precision"] == 0.0
    assert fields["overall_f1"] == 0.0


def test_score_analysis_extra_claims_hurt_precision():
    golden = _analysis()
    system = _analysis(
        requirements=[Requirement(text="Python", kind="skill"),
                      Requirement(text="Fortran", kind="skill")],
    )
    fields = jd_mod.score_analysis(system, golden)
    assert fields["requirements"]["precision"] == 0.5
    assert fields["requirements"]["recall"] == 1.0


def test_experience_years_scored_exactly():
    golden = _analysis(experience_years_min=3)
    assert jd_mod.score_analysis(_analysis(experience_years_min=5), golden)[
        "experience_years_min"]["exact"] == 0.0
