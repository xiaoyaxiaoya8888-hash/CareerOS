"""LLM-driven agent steps, each validated by the deterministic engine.

ADR-0001: the agent produces drafts, the engine decides what is acceptable.
Every function here follows the same shape — build a prompt from the repo
templates, call the LLM (careeros/llm.py), parse structured JSON, and push
the result through the engine's own validators. The agent can never stamp
a score, skip a gate, or pass the Fact Lock by declaration:

  - Match Scores come from careeros/matching.py, not the model. The model
    is asked for Verdicts only; any score field it returns is discarded.
  - The Fact Lock is careeros/evidence.py; a violating draft gets exactly
    one repair round (violations fed back), then the engine verdict stands.

Each step caps itself at two LLM calls (initial + one repair) so a
stubborn model fails fast instead of looping.

Interface:
    build_job_profile(goal, client=None) -> JobProfile
    analyze_jd(jd_text, job_key, company="", role_title="", client=None) -> JDAnalysis
    judge_match(jd_analysis, candidate_profile, client=None) -> MatchReport
    build_positioning(jd_analysis, candidate_profile, bank,
                      base_resume_text="", client=None) -> (Positioning, CheckReport)
"""

from __future__ import annotations

import datetime as _dt
import json

from . import evidence as evidence_mod
from . import matching as matching_mod
from .llm import LlmClient, LlmError, get_client
from .models import (
    JDAnalysis,
    JobProfile,
    MatchReport,
    Positioning,
    ValidationError,
    norm_key,
)

MAX_LLM_ROUNDS = 2  # initial + one repair — no repair loops


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _json_instruction(schema: dict, rules: list[str]) -> str:
    return (
        "只输出一个 JSON 对象，不要输出任何其他文字、注释或 markdown 代码块。\n"
        "JSON 结构（键名必须完全一致）：\n"
        + json.dumps(schema, ensure_ascii=False, indent=2)
        + "\n\n必须遵守的规则：\n" + "\n".join(f"- {r}" for r in rules)
    )


def build_job_profile(goal: str, client: LlmClient | None = None) -> JobProfile:
    """Natural-language Job Goal -> structured Job Profile (engine-validated)."""
    if not goal.strip():
        raise ValidationError("goal must not be empty")
    client = client or get_client()
    schema: dict[str, object] = {
        "goal_text": goal, "role_families": [], "secondary_role_families": [],
        "roles_to_avoid": [], "seniority": "", "locations": [],
        "industries": [], "company_preferences": [],
        "compensation_min": None, "compensation_max": None,
        "remote_policy": "", "hard_constraints": [], "dealbreakers": [],
        "version": 1, "derived_from_goal": True, "confirmed_by": "",
        "updated_at": "",
    }
    rules = [
        f"goal_text 必须与用户原文逐字一致：{goal!r}",
        ("role_families 至少 1 项（如：AI/大模型应用开发、后端开发）；"
         "用户没提到的方向一律不填，禁止脑补"),
        "locations 只填用户明确接受的城市",
        "compensation_min/max 为整数（元/月）或 null；只从原文提取，不猜测",
        "remote_policy 只能是 onsite / hybrid / remote 或空字符串",
        "seniority、industries、company_preferences、dealbreakers 只填原文明确表达的",
        "confirmed_by 留空（待用户确认）",
    ]
    system = ("你是 CareerOS 的求职目标结构化提取器。把用户的中文求职目标 "
              "提取成结构化 Job Profile，只忠实原文，绝不虚构或补充用户未提供的信息。")
    messages = [{"role": "user", "content": _json_instruction(schema, rules)}]

    last_error = ""
    for round_no in range(1, MAX_LLM_ROUNDS + 1):
        prompt = messages[0]["content"]
        if last_error:
            prompt += f"\n\n上次输出被引擎拒绝：{last_error}\n请修正后重新输出完整 JSON。"
        try:
            data = client.complete_json(
                [{"role": "user", "content": prompt}],
                system=system, max_tokens=1200,
            )
        except LlmError as e:
            raise ValidationError(f"agent profile step failed: {e}") from e
        try:
            profile = JobProfile.from_dict(data)
        except ValidationError as e:
            last_error = str(e)
            continue
        profile.goal_text = goal  # verbatim, whatever the model returned
        profile.confirmed_by = ""  # drafts are never self-confirmed
        profile.updated_at = _now()
        profile.validate()
        return profile
    raise ValidationError(f"agent profile step failed after {MAX_LLM_ROUNDS} "
                          f"rounds: {last_error}")


def analyze_jd(jd_text: str, job_key: str, company: str = "",
               role_title: str = "", client: LlmClient | None = None) -> JDAnalysis:
    """Raw JD text -> structured JD Analysis (engine-validated)."""
    if not jd_text.strip():
        raise ValidationError("jd_text must not be empty")
    if "|" not in job_key:
        raise ValidationError(f"job_key must be company|title|url, got {job_key!r}")
    client = client or get_client()
    schema: dict[str, object] = {
        "job_key": job_key, "role_title": role_title, "company": company,
        "summary": "", "responsibilities": [],
        "requirements": [], "tech_stack": [], "keywords": [],
        "education_degree": "", "experience_years_min": None,
        "experience_years_max": None, "produced_by": "agent",
        "produced_at": _now(),
    }
    rules = [
        (f"job_key 必须原样输出：{job_key!r}；company 输出 {company!r}；"
         f"role_title 输出 {role_title!r}（JD 中无岗位名时才可留空）"),
        "summary 用一句话概括岗位做什么、招什么样的人",
        "responsibilities 忠实原文逐条提取，每条带 confidence：high/medium/low",
        ("requirements 忠实原文逐条提取，不得合并或改写；每条带 kind "
         "(skill/education/experience/authorization/other)、must_have、confidence"),
        ("must_have 只对 JD 明确写“必须/硬性/优先考虑且不可替代”的要求标 true，"
         "禁止自行推断"),
        "tech_stack 只提取 JD 中明确出现的技术栈词元",
        "keywords 提取 JD 关键信号词（如 AI 应用、RAG、校招）",
        "experience_years_min/max 为整数或 null；只从原文提取",
        "requirements 至少 1 条；JD 未提及的字段用空值，禁止脑补",
    ]
    system = ("你是 CareerOS 的 JD 结构化分析器。把招聘 JD 文本提取成结构化分析，"
              "只忠实原文：职责、要求、技术栈、关键词逐字保留，不得添油加醋。")
    messages = [{"role": "user",
                 "content": "JD 原文：\n" + jd_text[:12000] + "\n\n"
                            + _json_instruction(schema, rules)}]

    last_error = ""
    for round_no in range(1, MAX_LLM_ROUNDS + 1):
        prompt = messages[0]["content"]
        if last_error:
            prompt += f"\n\n上次输出被引擎拒绝：{last_error}\n请修正后重新输出完整 JSON。"
        try:
            data = client.complete_json(
                [{"role": "user", "content": prompt}],
                system=system, max_tokens=3000,
            )
        except LlmError as e:
            raise ValidationError(f"agent jd step failed: {e}") from e
        try:
            analysis = JDAnalysis.from_dict(data)
        except ValidationError as e:
            last_error = str(e)
            continue
        analysis.produced_at = _now()
        return analysis
    raise ValidationError(f"agent jd step failed after {MAX_LLM_ROUNDS} "
                          f"rounds: {last_error}")


def judge_match(jd_analysis: JDAnalysis, candidate_profile: dict,
                client: LlmClient | None = None) -> MatchReport:
    """Verdicts from the LLM; the score and tier from the engine. Always.

    The model never sees a target score, and any score it invents is
    discarded — matching.py recomputes from the Verdicts alone.
    """
    client = client or get_client()
    schema = {
        "verdicts": [{
            "requirement": "<与 jd_analysis.requirements 完全一致的要求原文>",
            "kind": "skill", "must_have": False,
            "verdict": "met", "candidate_evidence": ["..."], "rationale": "...",
        }],
        "notes": "投递建议与理由",
    }
    candidate_brief = json.dumps(candidate_profile, ensure_ascii=False, indent=2)
    requirements = json.dumps(
        [r.to_dict() for r in jd_analysis.requirements],
        ensure_ascii=False, indent=2,
    )
    rules = [
        ("requirements 中的每一条要求都必须有一条 verdict（requirement 逐字一致），"
         "不得遗漏，不得合并多条要求"),
        ("verdict 只能是 met / partial / gap：met=候选人有直接证据；"
         "partial=部分相关但证据弱或需迁移；gap=无证据"),
        ("candidate_evidence 填写支撑判定的证据（Evidence Bank 条目 id 或"
         "候选人画像中的具体事实），禁止编造"),
        "rationale 解释判定理由 —— 这是匹配度可解释性的来源，必须具体",
        ("禁止输出 score 或 tier 字段 —— 分数由引擎按公开公式计算，"
         "任何手写分数都会被丢弃"),
    ]
    system = ("你是 CareerOS 的岗位匹配裁判。逐条对照 JD 要求与候选人画像/证据库，"
              "给出可解释的判定。你只写判定与理由，不写分数。")
    messages = [{"role": "user",
                 "content": "候选人画像：\n" + candidate_brief[:8000]
                            + "\n\nJD 要求：\n" + requirements
                            + "\n\n" + _json_instruction(schema, rules)}]

    last_error = ""
    for round_no in range(1, MAX_LLM_ROUNDS + 1):
        prompt = messages[0]["content"]
        if last_error:
            prompt += f"\n\n上次输出被引擎拒绝：{last_error}\n请修正后重新输出完整 JSON。"
        try:
            data = client.complete_json(
                [{"role": "user", "content": prompt}],
                system=system, max_tokens=4000,
            )
        except LlmError as e:
            raise ValidationError(f"agent match step failed: {e}") from e
        # Discard any model-written score/tier before validation.
        data.pop("score", None)
        data.pop("tier", None)
        data["job_key"] = jd_analysis.job_key
        data["produced_by"] = "agent"
        data["produced_at"] = _now()
        try:
            report = MatchReport.from_dict(data)
        except ValidationError as e:
            last_error = str(e)
            continue
        # Every JD requirement must have been judged.
        missing = [
            r.text for r in jd_analysis.requirements
            if not any(norm_key(v.requirement) == norm_key(r.text)
                       for v in report.verdicts)
        ]
        if missing:
            last_error = "以下 JD 要求缺少判定：" + "；".join(missing[:5])
            continue
        # The engine stamps the score — the agent cannot.
        result = matching_mod.compute_score(report.verdicts)
        report.score = round(result.score, 1)
        report.tier = result.tier
        report.gaps = [
            {"requirement": v.requirement, "kind": v.kind,
             "must_have": v.must_have}
            for v in report.verdicts if v.verdict in ("gap", "partial")
        ]
        report.validate()
        return report
    raise ValidationError(f"agent match step failed after {MAX_LLM_ROUNDS} "
                          f"rounds: {last_error}")


def build_positioning(jd_analysis: JDAnalysis, candidate_profile: dict,
                      bank: dict, base_resume_text: str = "",
                      client: LlmClient | None = None):
    """Draft a Resume Positioning; the Fact Lock (evidence.py) is the judge.

    Returns (Positioning, CheckReport). One repair round is attempted when
    the deterministic check reports violations; after that the engine's
    verdict stands and the caller decides what to do with it.
    """
    client = client or get_client()
    schema = {
        "job_key": jd_analysis.job_key,
        "base_resume_ref": "", "selected_experiences": [],
        "strength_level": "rephrase",
        "bullets": [{
            "section": "", "claim": "", "evidence_ids": [], "note": "",
        }],
        "excluded_claims": [],
        "produced_by": "agent", "produced_at": _now(),
    }
    bank_brief = json.dumps(
        {eid: {"kind": e.kind, "title": e.title, "organization": e.organization,
               "role": e.role, "facts": e.facts}
         for eid, e in bank.items()},
        ensure_ascii=False, indent=2,
    )
    profile_brief = json.dumps(candidate_profile, ensure_ascii=False, indent=2)
    jd_brief = json.dumps({
        "role_title": jd_analysis.role_title,
        "summary": jd_analysis.summary,
        "tech_stack": jd_analysis.tech_stack,
        "keywords": jd_analysis.keywords,
        "requirements": [r.to_dict() for r in jd_analysis.requirements],
    }, ensure_ascii=False, indent=2)
    rules = [
        "evidence_ids 只能使用下面证据库中真实存在的 id —— 这是硬性约束",
        ("claim 只允许 reorder / emphasize / rephrase 证据库中的事实；"
         "不得引入证据库与候选人画像之外的任何实体、数字、公司、技能、成果"),
        ("strength_level 只能是 reorder / emphasize / rephrase "
         "（reorder < emphasize < rephrase，干预程度递增）"),
        "selected_experiences 选 2-4 个与本岗位最相关的证据 id",
        "每条 bullet 的 note 说明该改写对齐了 JD 的哪条要求",
        "excluded_claims 记录 JD 提及但候选人没有证据、因此不虚构的表述",
    ]
    system = ("你是 CareerOS 的简历定位专家（Fact Lock 约束下）。"
              "基于证据库为候选人改写简历子弹点，只做重排/强调/重写，"
              "绝不虚构证据库之外的任何事实。")
    messages = [{"role": "user",
                 "content": "JD 摘要：\n" + jd_brief
                            + "\n\n候选人画像：\n" + profile_brief[:6000]
                            + "\n\n证据库（唯一事实来源）：\n" + bank_brief
                            + ("\n\n基准简历：\n" + base_resume_text[:6000]
                               if base_resume_text else "")
                            + "\n\n" + _json_instruction(schema, rules)}]

    last_error = ""
    last_parsed: Positioning | None = None
    for round_no in range(1, MAX_LLM_ROUNDS + 1):
        prompt = messages[0]["content"]
        if last_error:
            prompt += f"\n\n上次输出被 Fact Lock 拦截：\n{last_error}\n"
            prompt += "请只引用证据库中真实存在的 id 与事实，重新输出完整 JSON。"
        try:
            data = client.complete_json(
                [{"role": "user", "content": prompt}],
                system=system, max_tokens=4000,
            )
        except LlmError as e:
            raise ValidationError(f"agent positioning step failed: {e}") from e
        data["job_key"] = jd_analysis.job_key
        data["produced_by"] = "agent"
        data["produced_at"] = _now()
        try:
            positioning = Positioning.from_dict(data)
        except ValidationError as e:
            last_error = str(e)
            continue
        if not positioning.bullets:
            # An empty draft would sail through the Fact Lock silently —
            # a positioning with zero bullets is not a draft at all.
            last_error = "bullets 为空：至少输出 1 条改写子弹点"
            continue
        last_parsed = positioning
        whitelist = evidence_mod.build_whitelist(candidate_profile)
        report = evidence_mod.check(positioning, bank, whitelist,
                                    base_resume_text)
        if report.ok:
            return positioning, report
        last_error = "\n".join(
            f"bullet[{v.bullet_index}] {v.code}: {v.message}"
            for v in report.violations[:8]
        )
    # Engine verdict stands after the repair round: the caller (and the
    # CLI) decide what to do with a still-violating draft.
    if last_parsed is None:
        raise ValidationError(f"agent positioning step failed after "
                              f"{MAX_LLM_ROUNDS} rounds: {last_error}")
    whitelist = evidence_mod.build_whitelist(candidate_profile)
    final_report = evidence_mod.check(last_parsed, bank, whitelist,
                                      base_resume_text)
    return last_parsed, final_report
