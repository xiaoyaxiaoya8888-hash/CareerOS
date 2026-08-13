"""Offline tests for careeros/agent.py — scripted LLM responses.

Verifies the agent/engine contract (ADR-0001): drafts come from the model,
the deterministic engine validates every artifact, stamps every score, and
runs the Fact Lock. No network — the client is a scripted stub.
"""

import json

import pytest

from careeros import agent
from careeros.evidence import CheckReport, Violation
from careeros.llm import LlmError
from careeros.models import (Evidence, JDAnalysis, Requirement, ValidationError)


class FakeClient:
    """Returns scripted dicts in order; records prompts. Raises LlmError
    when the scripted entry is an LlmError instance."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.prompts = []

    def complete_json(self, messages, **kwargs):
        self.prompts.append(messages[0]["content"])
        if not self.responses:
            raise AssertionError("FakeClient ran out of scripted responses")
        item = self.responses.pop(0)
        if isinstance(item, LlmError):
            raise item
        return item


def make_jd(requirements=None, job_key="星辉科技|AI 后端开发工程师|https://example.com/j/1"):
    return JDAnalysis(
        job_key=job_key,
        role_title="AI 后端开发工程师",
        company="星辉科技",
        summary="大模型应用后端",
        requirements=requirements or [
            Requirement(text="熟悉 Python", kind="skill", must_have=True),
            Requirement(text="计算机相关专业本科及以上", kind="education"),
            Requirement(text="2 年以上后端开发经验", kind="experience"),
        ],
    )


CANDIDATE = {
    "skills": ["Python", "FastAPI"],
    "education": [{"school": "示例大学", "degree": "本科", "major": "计算机科学"}],
    "experience": [{"company": "某互联网公司", "title": "后端实习生", "period": "2025"}],
}


class TestBuildJobProfile:
    def test_happy_path(self):
        c = FakeClient({
            "goal_text": "被篡改的目标",  # must be forced back to verbatim
            "role_families": ["AI/大模型应用开发", "后端开发"],
            "locations": ["北京", "上海"],
            "compensation_min": 15000,
            "remote_policy": "onsite",
            "confirmed_by": "模型自称已确认",  # must be forced to ""
        })
        p = agent.build_job_profile("AI / 大模型 / 后端方向，北京/上海，15K+", client=c)
        assert p.goal_text == "AI / 大模型 / 后端方向，北京/上海，15K+"
        assert p.role_families == ["AI/大模型应用开发", "后端开发"]
        assert p.compensation_min == 15000
        assert p.confirmed_by == ""  # drafts are never self-confirmed

    def test_repair_round(self):
        c = FakeClient(
            {"goal_text": "x", "role_families": []},  # engine rejects
            {"goal_text": "x", "role_families": ["后端开发"]},
        )
        p = agent.build_job_profile("后端方向", client=c)
        assert p.role_families == ["后端开发"]
        assert len(c.prompts) == 2
        assert "引擎拒绝" in c.prompts[1]

    def test_exhausted_rounds(self):
        c = FakeClient({"goal_text": "x", "role_families": []},
                       {"goal_text": "x", "role_families": []})
        with pytest.raises(ValidationError, match="after 2 rounds"):
            agent.build_job_profile("后端方向", client=c)

    def test_empty_goal(self):
        with pytest.raises(ValidationError, match="goal must not be empty"):
            agent.build_job_profile("   ", client=FakeClient({}))

    def test_llm_error_wrapped(self):
        c = FakeClient(LlmError("auth", "bad key"))
        with pytest.raises(ValidationError, match="auth"):
            agent.build_job_profile("后端方向", client=c)


class TestAnalyzeJd:
    def test_happy_path(self):
        c = FakeClient({
            "job_key": "星辉科技|AI 后端开发工程师|https://example.com/j/1",
            "role_title": "AI 后端开发工程师", "company": "星辉科技",
            "summary": "大模型应用后端开发",
            "responsibilities": [{"text": "负责 RAG 服务后端开发", "confidence": "high"}],
            "requirements": [{"text": "熟悉 Python", "kind": "skill",
                              "must_have": True, "confidence": "high"}],
            "tech_stack": ["Python", "FastAPI"], "keywords": ["RAG", "大模型"],
            "education_degree": "本科",
        })
        a = agent.analyze_jd("JD 原文……", "星辉科技|AI 后端开发工程师|https://example.com/j/1",
                             company="星辉科技", role_title="AI 后端开发工程师", client=c)
        assert a.job_key == "星辉科技|AI 后端开发工程师|https://example.com/j/1"
        assert len(a.requirements) == 1
        assert a.requirements[0].must_have is True

    def test_empty_text(self):
        with pytest.raises(ValidationError, match="jd_text"):
            agent.analyze_jd("  ", "a|b|https://e.com", client=FakeClient({}))

    def test_bad_job_key(self):
        with pytest.raises(ValidationError, match="job_key"):
            agent.analyze_jd("text", "no-pipes", client=FakeClient({}))

    def test_repair_round(self):
        c = FakeClient(
            {"job_key": "a|b|https://e.com", "requirements": []},
            {"job_key": "a|b|https://e.com",
             "requirements": [{"text": "熟悉 Python", "kind": "skill"}]},
        )
        a = agent.analyze_jd("text", "a|b|https://e.com", client=c)
        assert len(a.requirements) == 1
        assert len(c.prompts) == 2


class TestJudgeMatch:
    def test_engine_stamps_score(self):
        jd = make_jd()
        # The model "tries" to write its own score/tier — both discarded.
        c = FakeClient({
            "score": 100.0, "tier": "Strong",
            "verdicts": [
                {"requirement": "熟悉 Python", "kind": "skill", "must_have": True,
                 "verdict": "met",
                 "candidate_evidence": ["skills: Python"],
                 "rationale": "技能列表直接命中"},
                {"requirement": "计算机相关专业本科及以上", "kind": "education",
                 "verdict": "met",
                 "candidate_evidence": ["示例大学 计算机科学 本科"],
                 "rationale": "专业对口"},
                {"requirement": "2 年以上后端开发经验", "kind": "experience",
                 "verdict": "gap",
                 "candidate_evidence": [],
                 "rationale": "只有实习经历，不足 2 年"},
            ],
            "notes": "可以投",
        })
        report = agent.judge_match(jd, CANDIDATE, client=c)
        # skill 1.5*1.0 + education 2.0*1.0 + experience 1.5*0.0 = 3.5 / 5.0 = 70
        assert report.score == 70.0
        assert report.tier == "Moderate"
        assert report.gaps and report.gaps[0]["requirement"] == "2 年以上后端开发经验"

    def test_must_have_gap_caps_and_forces_no_fit(self):
        jd = make_jd()
        c = FakeClient({
            "verdicts": [
                {"requirement": "熟悉 Python", "kind": "skill", "must_have": True,
                 "verdict": "gap", "candidate_evidence": [], "rationale": "不会"},
                {"requirement": "计算机相关专业本科及以上", "kind": "education",
                 "verdict": "met", "candidate_evidence": ["x"], "rationale": "y"},
                {"requirement": "2 年以上后端开发经验", "kind": "experience",
                 "verdict": "met", "candidate_evidence": ["x"], "rationale": "y"},
            ],
        })
        report = agent.judge_match(jd, CANDIDATE, client=c)
        assert report.score < 40
        assert report.tier == "No-fit"

    def test_missing_verdict_repairs(self):
        jd = make_jd()
        c = FakeClient(
            {"verdicts": [
                {"requirement": "熟悉 Python", "kind": "skill", "must_have": True,
                 "verdict": "met", "candidate_evidence": ["x"], "rationale": "y"},
            ]},
            {"verdicts": [
                {"requirement": "熟悉 Python", "kind": "skill", "must_have": True,
                 "verdict": "met", "candidate_evidence": ["x"], "rationale": "y"},
                {"requirement": "计算机相关专业本科及以上", "kind": "education",
                 "verdict": "met", "candidate_evidence": ["x"], "rationale": "y"},
                {"requirement": "2 年以上后端开发经验", "kind": "experience",
                 "verdict": "partial", "candidate_evidence": ["x"], "rationale": "y"},
            ]},
        )
        report = agent.judge_match(jd, CANDIDATE, client=c)
        assert len(report.verdicts) == 3
        assert len(c.prompts) == 2
        assert "缺少判定" in c.prompts[1]


BANK = {
    "ev-1": Evidence(id="ev-1", kind="project", title="招聘平台后端项目",
                     facts=["负责招聘平台后端开发，使用 Python 与 FastAPI 构建接口",
                            "接口 QPS 从 100 提升到 500"]),
}


class TestBuildPositioning:
    def test_happy_path_fact_lock_passes(self):
        jd = make_jd()
        c = FakeClient({
            "base_resume_ref": "workspace/materials/base_resume.md",
            "selected_experiences": ["ev-1"],
            "strength_level": "rephrase",
            "bullets": [{
                "section": "项目经历",
                "claim": "负责招聘平台后端开发，使用 Python 与 FastAPI 构建接口",
                "evidence_ids": ["ev-1"],
                "note": "对齐 JD 的 Python 要求",
            }],
        })
        positioning, report = agent.build_positioning(jd, CANDIDATE, BANK,
                                                      base_resume_text="base", client=c)
        assert isinstance(report, CheckReport)
        assert report.ok
        assert positioning.strength_level == "rephrase"

    def test_violation_repairs(self):
        jd = make_jd()
        c = FakeClient(
            {  # round 1: unknown evidence id -> Fact Lock violation
                "base_resume_ref": "r.md", "selected_experiences": ["ev-1"],
                "strength_level": "emphasize",
                "bullets": [{"section": "项目经历",
                             "claim": "负责招聘平台后端开发",
                             "evidence_ids": ["fake-id"], "note": "x"}],
            },
            {  # round 2: repaired
                "base_resume_ref": "r.md", "selected_experiences": ["ev-1"],
                "strength_level": "emphasize",
                "bullets": [{"section": "项目经历",
                             "claim": "负责招聘平台后端开发，使用 Python 与 FastAPI 构建接口",
                             "evidence_ids": ["ev-1"], "note": "x"}],
            },
        )
        positioning, report = agent.build_positioning(jd, CANDIDATE, BANK,
                                                      client=c)
        assert report.ok
        assert len(c.prompts) == 2
        assert "Fact Lock 拦截" in c.prompts[1]

    def test_stubborn_violation_returns_engine_verdict(self):
        jd = make_jd()
        c = FakeClient(
            {"base_resume_ref": "r.md", "selected_experiences": ["ev-1"],
             "strength_level": "emphasize",
             "bullets": [{"section": "项目经历",
                          "claim": "负责招聘平台后端开发",
                          "evidence_ids": ["fake-id"], "note": "x"}]},
            {"base_resume_ref": "r.md", "selected_experiences": ["ev-1"],
             "strength_level": "emphasize",
             "bullets": [{"section": "项目经历",
                          "claim": "负责招聘平台后端开发",
                          "evidence_ids": ["fake-id"], "note": "x"}]},
        )
        positioning, report = agent.build_positioning(jd, CANDIDATE, BANK, client=c)
        assert not report.ok
        assert any(v.code == "unknown_evidence" for v in report.violations)
        assert len(c.prompts) == 2

    def test_invented_metric_violation(self):
        jd = make_jd()
        draft = {
            "base_resume_ref": "r.md", "selected_experiences": ["ev-1"],
            "strength_level": "rephrase",
            "bullets": [{
                "section": "项目经历",
                "claim": "接口 QPS 从 100 提升到 500，支撑 800 万日活",  # 800 万 invented
                "evidence_ids": ["ev-1"], "note": "x",
            }],
        }
        c = FakeClient(draft, draft)  # repair round gets the same violating draft
        positioning, report = agent.build_positioning(jd, CANDIDATE, BANK, client=c)
        assert not report.ok
        assert any(v.code == "unverified_metric" for v in report.violations)
        assert len(c.prompts) == 2

    def test_unparseable_both_rounds_raises(self):
        jd = make_jd()
        c = FakeClient({"not": "a positioning"}, {"still": "wrong"})
        with pytest.raises(ValidationError, match="after 2 rounds"):
            agent.build_positioning(jd, CANDIDATE, BANK, client=c)
