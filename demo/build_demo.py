"""Deterministic generator for the synthetic demo workspace.

Everything in demo/ is fictional (docs/adr/0006): a made-up candidate,
made-up companies, made-up postings. This script builds the CSVs and the
Career Memory event log from the fixed timeline below, so the demo data
is reproducible by anyone:

    python demo/build_demo.py

It writes only demo/dashboard/*.csv and demo/workspace/career_memory/
events.jsonl — the authored artifacts (JD analyses, match reports,
positionings) live next to it and are not touched.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from careeros import csvio
from careeros import memory as memory_mod
from careeros import queue as queue_mod
from careeros.models import MemoryEvent

DEMO = os.path.dirname(os.path.abspath(__file__))
DASH = os.path.join(DEMO, "dashboard")
WS = os.path.join(DEMO, "workspace")

JOB_POOL_HEADER = [
    "date_found", "company", "job_title", "role_family", "level", "location",
    "remote_policy", "source", "job_url", "posted_date", "priority", "status",
    "resume_variant", "skip_reason", "blocker", "next_action", "notes",
    "cohort_match_status", "current_stage",
    "match_score", "match_tier", "review_decision", "match_report_ref", "jd_analysis_ref",
]

LEADS = {
    "lh1": {"company": "星辉科技", "title": "AI 应用后端开发工程师（校招）",
            "role_family": "AI/大模型应用开发", "location": "北京", "source": "校招官网",
            "url": "https://careers.xinghui-demo.example/jobs/1001", "priority": "高"},
    "lh2": {"company": "蓝鲸网络", "title": "Java 后端开发工程师（校招）",
            "role_family": "后端开发", "location": "上海", "source": "校招官网",
            "url": "https://careers.lanjing-demo.example/jobs/2007", "priority": "中"},
    "lh3": {"company": "磐石制造", "title": "嵌入式软件开发工程师",
            "role_family": "嵌入式", "location": "苏州", "source": "招聘平台",
            "url": "https://jobs.panshi-demo.example/embedded/77", "priority": "低"},
    "lh4": {"company": "青柠科技", "title": "Python 后端开发工程师（校招）",
            "role_family": "后端开发", "location": "深圳", "source": "招聘平台",
            "url": "https://jobs.qingning-demo.example/python/12", "priority": "中"},
}

# Engine-computed match results per lead (stamped into job_pool.csv). The
# numbers come from running `careeros match compute` on the match reports
# in workspace/artifacts/match_reports/ — never hand-authored.
MATCH = {
    "lh1": {"match_score": "83.3", "match_tier": "Strong", "review_decision": "approved",
            "match_report_ref": "workspace/artifacts/match_reports/01-xinghui-ai-backend.json",
            "jd_analysis_ref": "workspace/artifacts/jd_analyses/01-xinghui-ai-backend.json"},
    "lh2": {"match_score": "66", "match_tier": "Moderate", "review_decision": "approved",
            "match_report_ref": "workspace/artifacts/match_reports/02-lanjing-java-backend.json",
            "jd_analysis_ref": "workspace/artifacts/jd_analyses/02-lanjing-java-backend.json"},
    "lh3": {"match_score": "10", "match_tier": "No-fit", "review_decision": "rejected",
            "match_report_ref": "workspace/artifacts/match_reports/03-panshi-embedded.json",
            "jd_analysis_ref": "workspace/artifacts/jd_analyses/03-panshi-embedded.json"},
    "lh4": {"match_score": "75", "match_tier": "Moderate", "review_decision": "approved",
            "match_report_ref": "workspace/artifacts/match_reports/04-qingning-python-backend.json",
            "jd_analysis_ref": "workspace/artifacts/jd_analyses/04-qingning-python-backend.json"},
}

# The fixed demo timeline. Each entry is a MemoryEvent in the making:
#   key=lead key ("" for global events), type, actor, from/to (stage
#   transitions), decision, note, artifact (workspace-relative), ts.
TIMELINE = [
    {"key": "", "type": "goal_set", "actor": "user", "ts": "2026-08-10T10:00:00+08:00",
     "note": "自然语言求职目标：AI / 大模型 / 后端方向，优先大厂，北京上海深圳，15K+，2027 届校招"},
    {"key": "", "type": "profile_confirmed", "actor": "user", "ts": "2026-08-10T10:15:00+08:00",
     "note": "用户确认结构化 Job Profile v1"},
    {"key": "lh1", "type": "lead_found", "actor": "agent", "ts": "2026-08-11T09:30:00+08:00"},
    {"key": "lh2", "type": "lead_found", "actor": "agent", "ts": "2026-08-11T10:05:00+08:00"},
    {"key": "lh3", "type": "lead_found", "actor": "agent", "ts": "2026-08-11T10:40:00+08:00"},
    {"key": "lh4", "type": "lead_found", "actor": "agent", "ts": "2026-08-11T11:15:00+08:00"},
    {"key": "lh1", "type": "jd_analyzed", "actor": "agent", "ts": "2026-08-11T14:00:00+08:00",
     "note": "JD 结构化解析完成",
     "artifact": "workspace/artifacts/jd_analyses/01-xinghui-ai-backend.json"},
    {"key": "lh2", "type": "jd_analyzed", "actor": "agent", "ts": "2026-08-11T14:40:00+08:00",
     "artifact": "workspace/artifacts/jd_analyses/02-lanjing-java-backend.json"},
    {"key": "lh3", "type": "jd_analyzed", "actor": "agent", "ts": "2026-08-11T15:20:00+08:00",
     "artifact": "workspace/artifacts/jd_analyses/03-panshi-embedded.json"},
    {"key": "lh4", "type": "jd_analyzed", "actor": "agent", "ts": "2026-08-11T16:00:00+08:00",
     "artifact": "workspace/artifacts/jd_analyses/04-qingning-python-backend.json"},
    {"key": "lh1", "type": "match_scored", "actor": "agent", "ts": "2026-08-12T10:00:00+08:00",
     "note": "score 由引擎按权重公式计算，可解释",
     "artifact": "workspace/artifacts/match_reports/01-xinghui-ai-backend.json"},
    {"key": "lh2", "type": "match_scored", "actor": "agent", "ts": "2026-08-12T10:10:00+08:00",
     "artifact": "workspace/artifacts/match_reports/02-lanjing-java-backend.json"},
    {"key": "lh3", "type": "match_scored", "actor": "agent", "ts": "2026-08-12T10:20:00+08:00",
     "artifact": "workspace/artifacts/match_reports/03-panshi-embedded.json"},
    {"key": "lh4", "type": "match_scored", "actor": "agent", "ts": "2026-08-12T10:30:00+08:00",
     "artifact": "workspace/artifacts/match_reports/04-qingning-python-backend.json"},
    {"key": "lh1", "type": "review_decided", "actor": "user", "from_": "Review", "to_": "Approved",
     "decision": "approved", "ts": "2026-08-12T15:00:00+08:00", "note": "匹配度 83.3，同意投递"},
    {"key": "lh2", "type": "review_decided", "actor": "user", "from_": "Review", "to_": "Approved",
     "decision": "approved", "ts": "2026-08-12T15:02:00+08:00", "note": "匹配度 66，同意投递"},
    {"key": "lh3", "type": "review_decided", "actor": "user", "from_": "Review", "to_": "Skipped",
     "decision": "rejected", "ts": "2026-08-12T15:04:00+08:00", "note": "方向不符且要求 3 年以上经验"},
    {"key": "lh4", "type": "review_decided", "actor": "user", "from_": "Review", "to_": "Approved",
     "decision": "approved", "ts": "2026-08-12T15:06:00+08:00", "note": "匹配度 75，同意投递"},
    {"key": "lh1", "type": "positioned", "actor": "agent", "ts": "2026-08-13T09:00:00+08:00",
     "note": "Resume Positioning 通过 Fact Lock 检查",
     "artifact": "workspace/artifacts/positionings/01-xinghui-ai-backend.json"},
    {"key": "lh4", "type": "positioned", "actor": "agent", "ts": "2026-08-13T09:30:00+08:00",
     "note": "Resume Positioning 通过 Fact Lock 检查",
     "artifact": "workspace/artifacts/positionings/04-qingning-python-backend.json"},
    {"key": "lh4", "type": "stage_transition", "actor": "agent", "from_": "Approved", "to_": "Filling",
     "ts": "2026-08-13T10:00:00+08:00", "note": "开始填表（官网申请）"},
    {"key": "lh4", "type": "stage_transition", "actor": "agent", "from_": "Filling", "to_": "AwaitingSubmit",
     "ts": "2026-08-13T10:25:00+08:00", "note": "表单已填完，停在确认关口"},
    {"key": "lh4", "type": "stage_transition", "actor": "user", "from_": "AwaitingSubmit", "to_": "Submitted",
     "decision": "confirmed", "ts": "2026-08-13T10:40:00+08:00",
     "note": "用户查看摘要后明确确认提交；确认页申请编号 QL-2026-0813"},
    {"key": "lh4", "type": "attempt_recorded", "actor": "agent", "ts": "2026-08-13T10:41:00+08:00",
     "note": "提交证据已记录到 application_log"},
    {"key": "lh4", "type": "follow_up_added", "actor": "agent", "ts": "2026-08-13T10:45:00+08:00",
     "note": "笔试通知：2026-08-18 19:00"},
    {"key": "lh1", "type": "stage_transition", "actor": "agent", "from_": "Approved", "to_": "Filling",
     "ts": "2026-08-13T14:00:00+08:00", "note": "开始填表（校招官网）"},
    {"key": "lh1", "type": "stage_transition", "actor": "agent", "from_": "Filling", "to_": "AwaitingSubmit",
     "ts": "2026-08-13T14:40:00+08:00", "note": "表单已填完，停在确认关口 — 演示在此等待用户确认"},
    {"key": "lh2", "type": "stage_transition", "actor": "agent", "from_": "Approved", "to_": "Filling",
     "ts": "2026-08-13T15:00:00+08:00", "note": "开始填表"},
    {"key": "lh2", "type": "stage_transition", "actor": "agent", "from_": "Filling", "to_": "Blocked",
     "ts": "2026-08-13T15:12:00+08:00", "note": "触发登录验证/2FA：按安全边界停手，交给用户"},
    {"key": "lh2", "type": "blocker_recorded", "actor": "agent", "ts": "2026-08-13T15:13:00+08:00",
     "note": "Blocker: 2FA。绝不解锁绕过，等待用户手动登录"},
    {"key": "lh2", "type": "stage_transition", "actor": "agent", "from_": "Blocked", "to_": "Filling",
     "ts": "2026-08-13T16:05:00+08:00", "note": "用户已手动完成登录，恢复填写"},
    {"key": "", "type": "eval_run", "actor": "agent", "ts": "2026-08-14T09:00:00+08:00",
     "note": "Agent Evaluation：jd_parse / matching / fact_consistency / form_filling"},
]


def _event_for(entry: dict) -> MemoryEvent:
    key = entry.get("key", "")
    job_key = ""
    if key:
        lead = LEADS[key]
        job_key = queue_mod.job_key(lead["company"], lead["title"], lead["url"])
    return MemoryEvent(
        ts=entry["ts"], actor=entry["actor"], type=entry["type"], job_key=job_key,
        from_stage=entry.get("from_", ""), to_stage=entry.get("to_", ""),
        decision=entry.get("decision", ""), artifact=entry.get("artifact", ""),
        note=entry.get("note", ""),
    )


def _final_stage(lead_key: str) -> str:
    stages = {
        "lh1": ("AwaitingSubmit", "表单已填完，等待用户最终确认（Confirmation Gate）"),
        "lh2": ("Filling", "2FA 由用户处理后恢复填表"),
        "lh3": ("Skipped", "方向不符且要求 3 年以上经验"),
        "lh4": ("Submitted", "用户确认后提交；笔试 2026-08-18"),
    }
    return stages[lead_key]


def build() -> None:
    events = [_event_for(e) for e in TIMELINE]
    events_path = os.path.join(WS, "career_memory", "events.jsonl")
    if os.path.exists(events_path):
        os.remove(events_path)
    for e in events:
        memory_mod.record(events_path, e)

    job_pool_rows = []
    for lead_key, lead in LEADS.items():
        stage, next_action = _final_stage(lead_key)
        match = MATCH[lead_key]
        row = {
            "date_found": "2026-08-11", "company": lead["company"],
            "job_title": lead["title"], "role_family": lead["role_family"],
            "level": "校招/应届" if lead_key != "lh3" else "社招",
            "location": lead["location"], "remote_policy": "onsite",
            "source": lead["source"], "job_url": lead["url"],
            "posted_date": "2026-08-10", "priority": lead["priority"],
            "status": stage, "resume_variant": "", "skip_reason": "",
            "blocker": "", "next_action": next_action, "notes": "",
            "cohort_match_status": "Yes" if lead_key != "lh3" else "Unclear",
            "current_stage": "",
            "match_score": match["match_score"], "match_tier": match["match_tier"],
            "review_decision": match["review_decision"],
            "match_report_ref": match["match_report_ref"],
            "jd_analysis_ref": match["jd_analysis_ref"],
        }
        if lead_key == "lh3":
            row["skip_reason"] = "方向不符且要求 3 年以上经验"
        if lead_key == "lh1":
            row["resume_variant"] = "resume_ai.md (v1)"
        if lead_key == "lh4":
            row["current_stage"] = "笔试"
            row["resume_variant"] = "resume_backend.md (v1)"
        job_pool_rows.append(row)
    csvio.write_rows(os.path.join(DASH, "job_pool.csv"), JOB_POOL_HEADER, job_pool_rows)

    app_log = [{
        "attempt_date": "2026-08-13", "company": "青柠科技",
        "job_title": "Python 后端开发工程师（校招）",
        "job_url": "https://jobs.qingning-demo.example/python/12",
        "platform": "公司官网", "status": "Submitted",
        "submission_evidence": "确认页显示申请编号 QL-2026-0813",
        "resume_used": "resume_backend.md (v1)",
        "answers_used": "answer_bank v1（薪资：按目标区间 15K+ 填写）",
        "confirmation_url": "https://jobs.qingning-demo.example/apply/confirmed",
        "confirmation_text": "申请已提交，编号 QL-2026-0813",
        "notes": "用户明确确认后提交；使用 positioning 04（Fact Lock 通过）",
    }]
    csvio.write_rows(os.path.join(DASH, "application_log.csv"),
                     ["attempt_date", "company", "job_title", "job_url", "platform",
                      "status", "submission_evidence", "resume_used", "answers_used",
                      "confirmation_url", "confirmation_text", "notes"], app_log)

    follow_up = [{
        "date": "2026-08-13", "company": "青柠科技",
        "job_title": "Python 后端开发工程师（校招）",
        "contact": "", "channel": "邮件",
        "event_type": "笔试", "deadline": "2026-08-18",
        "next_action": "参加在线笔试（19:00）", "status": "待处理",
        "notes": "收到笔试邀请邮件", "time": "19:00",
    }]
    csvio.write_rows(os.path.join(DASH, "follow_up.csv"),
                     ["date", "company", "job_title", "contact", "channel",
                      "event_type", "deadline", "next_action", "status", "notes", "time"],
                     follow_up)

    blockers = [{
        "date": "2026-08-13", "company": "蓝鲸网络",
        "job_title": "Java 后端开发工程师（校招）",
        "job_url": "https://careers.lanjing-demo.example/jobs/2007",
        "blocker_category": "登录验证/2FA",
        "what_happened": "填表过程中触发账号登录与二次验证",
        "why_blocked": "按安全边界：禁止绕过登录、2FA",
        "can_retry": "是", "next_retry_strategy": "用户手动登录后恢复填写",
        "user_action_needed": "手动完成登录验证", "status": "已解决",
    }]
    csvio.write_rows(os.path.join(DASH, "blocker_queue.csv"),
                     ["date", "company", "job_title", "job_url", "blocker_category",
                      "what_happened", "why_blocked", "can_retry",
                      "next_retry_strategy", "user_action_needed", "status"], blockers)

    daily = [
        {"date": "2026-08-11", "found_count": "4", "submitted_count": "0",
         "skipped_count": "0", "blocked_count": "0", "needs_user_count": "0",
         "pending_count": "4", "top_sources": "校招官网/招聘平台",
         "summary": "按 Job Profile 发现 4 个岗位并完成 JD 解析", "user_actions_needed": ""},
        {"date": "2026-08-12", "found_count": "0", "submitted_count": "0",
         "skipped_count": "1", "blocked_count": "0", "needs_user_count": "0",
         "pending_count": "0", "top_sources": "",
         "summary": "完成匹配评分；用户批量审核：3 通过 / 1 拒绝", "user_actions_needed": ""},
        {"date": "2026-08-13", "found_count": "0", "submitted_count": "1",
         "skipped_count": "0", "blocked_count": "1", "needs_user_count": "0",
         "pending_count": "0", "top_sources": "",
         "summary": "青柠科技经用户确认后提交；蓝鲸网络 2FA 由用户处理后恢复",
         "user_actions_needed": "星辉科技停在 AwaitingSubmit，等待确认"},
        {"date": "2026-08-14", "found_count": "0", "submitted_count": "0",
         "skipped_count": "0", "blocked_count": "0", "needs_user_count": "0",
         "pending_count": "0", "top_sources": "",
         "summary": "运行 Agent Evaluation（4 个评估套件）", "user_actions_needed": ""},
    ]
    csvio.write_rows(os.path.join(DASH, "daily_dashboard.csv"),
                     ["date", "found_count", "submitted_count", "skipped_count",
                      "blocked_count", "needs_user_count", "pending_count",
                      "top_sources", "summary", "user_actions_needed"], daily)

    rules = [{
        "date": "2026-08-13", "rule_category": "安全边界",
        "rule": "遇到登录/2FA/验证码立即停手，交给用户，绝不绕过",
        "reason": "蓝鲸网络填表触发 2FA", "source_blocker_or_lesson": "blocker_queue",
        "status": "生效",
    }]
    csvio.write_rows(os.path.join(DASH, "automation_rules.csv"),
                     ["date", "rule_category", "rule", "reason",
                      "source_blocker_or_lesson", "status"], rules)

    resume_rules = [
        {"role_family": "AI/大模型应用开发", "resume_file_path": "workspace/materials/resume_ai.md",
         "use_for_titles": "AI 应用开发/大模型/LLM 工程师", "avoid_for_titles": "纯 Java 后端",
         "tailor_threshold": "Match Score >= 80 时生成 Positioning", "notes": "基于 evidence prj-2/exp-2"},
        {"role_family": "后端开发", "resume_file_path": "workspace/materials/resume_backend.md",
         "use_for_titles": "后端/服务端开发", "avoid_for_titles": "嵌入式",
         "tailor_threshold": "Match Score >= 70 时生成 Positioning", "notes": "基于 evidence exp-1/prj-1"},
    ]
    csvio.write_rows(os.path.join(DASH, "resume_rules.csv"),
                     ["role_family", "resume_file_path", "use_for_titles",
                      "avoid_for_titles", "tailor_threshold", "notes"], resume_rules)

    print(f"demo data rebuilt: {len(events)} events, {len(job_pool_rows)} job pool rows")


if __name__ == "__main__":
    build()
