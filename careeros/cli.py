"""Command surface for the CareerOS engine.

Every command is a small adapter over one engine module. The agent runs
these commands while following SKILL.md; humans run the review/gate
commands. All writes go through the engine so the event log stays the
write model and the CSVs stay the read model.

Layout defaults (overridable):
    --data-dir   dashboard/            the CSV read model
    --workspace  workspace/            artifacts + career memory
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

from . import agent as agent_mod
from . import csvio
from . import demo as demo_mod
from . import eval as eval_mod
from . import evidence as evidence_mod
from . import jd as jd_mod
from . import llm as llm_mod
from . import matching as matching_mod
from . import memory as memory_mod
from . import positioning as positioning_mod
from . import profile as profile_mod
from . import queue as queue_mod
from .models import MemoryEvent, ValidationError

JOB_POOL = "job_pool.csv"
APP_LOG = "application_log.csv"


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _die(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 2


def _read_job_pool(data_dir: str) -> list[dict]:
    path = os.path.join(data_dir, JOB_POOL)
    if not os.path.exists(path):
        raise ValidationError(f"{path} not found — run `careeros init` first")
    _, rows = csvio.read_rows(path)
    return rows


def _find_row(rows: list[dict], company: str, title: str, url: str) -> dict | None:
    key = queue_mod.job_key(company, title, url)
    for row in rows:
        if queue_mod.row_key(row) == key:
            return row
    return None


def _events_path(workspace: str) -> str:
    return os.path.join(workspace, "career_memory", "events.jsonl")


def _record_and_upsert(workspace: str, data_dir: str, event: MemoryEvent,
                       row_update: dict, key_fields: list[str]) -> None:
    memory_mod.record(_events_path(workspace), event)
    csvio.upsert(os.path.join(data_dir, JOB_POOL), key_fields, row_update)


def _save_json(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def cmd_profile(args) -> int:
    if args.action == "scaffold":
        p = profile_mod.scaffold(args.goal)
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        profile_mod.save(args.out, p, validate=False)
        print(f"scaffolded agent-draft profile -> {args.out}")
        print("fill it in, then confirm with the user; re-run `profile validate`")
    elif args.action == "validate":
        p = profile_mod.load(args.file)
        print(f"valid: role families={p.role_families}, locations={p.locations}, "
              f"compensation=[{p.compensation_min}, {p.compensation_max}]")
    elif args.action == "audit":
        p = profile_mod.load(args.file)
        warnings = profile_mod.audit(p)
        if warnings:
            for w in warnings:
                print(f"warn: {w}")
        else:
            print("audit clean")
    return 0


def cmd_jd(args) -> int:
    if args.action == "validate":
        a = jd_mod.load(args.file)
        print(f"valid: {len(a.requirements)} requirements, "
              f"{len(a.tech_stack)} tech stack items, "
              f"{len(a.keywords)} keywords")
    elif args.action == "keywords":
        with open(args.text, "r", encoding="utf-8") as f:
            text = f.read()
        for kw in jd_mod.extract_keywords(text, top_n=args.top_n):
            print(kw)
    return 0


def cmd_match(args) -> int:
    report = matching_mod.load_report(args.report)
    check = matching_mod.validate_report(report)
    if args.action == "validate":
        print(f"computed: score={check.computed.score:.1f} tier={check.computed.tier}")
        if check.ok:
            print("report consistent with its verdicts")
        else:
            print(f"mismatch: {check.message}")
            return 1
    elif args.action == "compute":
        report.score = round(check.computed.score, 1)
        report.tier = check.computed.tier
        tmp = args.report + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(report.to_dict(), f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, args.report)
        print(f"wrote score={report.score} tier={report.tier} into {args.report}")
        for gap in check.computed.must_have_gaps:
            print(f"  must-have gap (capped): {gap}")
    return 0


def cmd_evidence(args) -> int:
    bank = evidence_mod.load_bank(args.bank)
    print(f"evidence bank valid: {len(bank)} evidence entries")
    if args.action == "bank-check":
        return 0
    with open(args.profile, "r", encoding="utf-8") as f:
        candidate = json.load(f)
    whitelist = evidence_mod.build_whitelist(candidate)
    print(f"whitelist: {len(whitelist)} names (skills/schools/companies)")
    return 0


def cmd_positioning(args) -> int:
    bank = evidence_mod.load_bank(args.bank)
    with open(args.profile, "r", encoding="utf-8") as f:
        candidate = json.load(f)
    whitelist = evidence_mod.build_whitelist(candidate)
    base_text = ""
    if args.base_resume:
        with open(args.base_resume, "r", encoding="utf-8") as f:
            base_text = f.read()
    report = positioning_mod.check_file(args.file, bank, whitelist, base_text)
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    return 0 if report.ok else 1


def cmd_queue(args) -> int:
    rows = _read_job_pool(args.data_dir)
    key_fields = ["company", "job_title", "job_url"]
    if args.action == "status":
        by_stage = memory_mod.stage_counts(rows)
        for stage in queue_mod.STAGES:
            if by_stage.get(stage):
                print(f"{stage:<16} {by_stage[stage]}")
        return 0
    if args.action == "add-lead":
        key = queue_mod.job_key(args.company, args.title, args.url or "")
        if _find_row(rows, args.company, args.title, args.url or ""):
            print(f"lead already exists: {key}")
            return 1
        lead_row = {
            "date_found": _now()[:10],
            "company": args.company,
            "job_title": args.title,
            "role_family": args.role_family or "",
            "level": "",
            "location": args.location or "",
            "remote_policy": "",
            "source": args.source or "",
            "job_url": args.url or "",
            "posted_date": "",
            "priority": "",
            "status": "Pending",
            "resume_variant": "",
            "skip_reason": "",
            "blocker": "",
            "next_action": queue_mod.next_action("Pending"),
            "notes": args.note or "",
            "cohort_match_status": "",
            "current_stage": "",
        }
        event = MemoryEvent(ts=_now(), actor=args.actor, type="lead_found",
                            job_key=key, to_stage="Pending",
                            note=f"source: {args.source or 'manual'}")
        _record_and_upsert(args.workspace, args.data_dir, event, lead_row, key_fields)
        print(f"lead added: {key}")
        return 0
    if args.action == "review":
        items = queue_mod.review_batch(rows)
        if not items:
            print("no jobs at Review stage")
            return 0
        for item in items:
            score = f"{item.match_score:.0f}" if item.match_score is not None else "?"
            print(f"[{score:>3} {item.match_tier or '?':<8}] {item.company} — "
                  f"{item.job_title} ({item.job_url or 'no url'})")
        return 0
    if args.action == "set-match":
        row = _find_row(rows, args.company, args.title, args.url or "")
        if row is None:
            return _die(f"lead not found: {args.company} / {args.title}")
        update = {
            "company": row["company"], "job_title": row["job_title"],
            "job_url": row["job_url"],
            "match_score": format(args.score, "g") if args.score is not None else "",
            "match_tier": args.tier or "",
            "match_report_ref": args.report_ref or "",
            "jd_analysis_ref": args.jd_ref or "",
        }
        if args.move_to_review:
            update["status"] = "Review"
            update["next_action"] = queue_mod.next_action("Review")
        key = queue_mod.job_key(row["company"], row["job_title"], row["job_url"])
        event = MemoryEvent(ts=_now(), actor=args.actor, type="match_scored",
                            job_key=key,
                            from_stage=str(row.get("status", "")).strip(),
                            to_stage=str(update.get("status", "")).strip(),
                            note=f"score={args.score} tier={args.tier}")
        _record_and_upsert(args.workspace, args.data_dir, event, update, key_fields)
        print(f"match recorded for {key}")
        return 0
    if args.action == "decide":
        row = _find_row(rows, args.company, args.title, args.url or "")
        if row is None:
            return _die(f"lead not found: {args.company} / {args.title}")
        if str(row.get("status", "")).strip() != "Review":
            return _die(f"job is at {row.get('status')!r}, not Review")
        if args.decision not in ("approve", "reject"):
            return _die(f"--decision must be 'approve' or 'reject', got {args.decision!r}")
        # Only the user may decide (docs/adr/0005). Refuse up front so an
        # agent decision can never be recorded as the user's in the event log.
        if args.actor != "user":
            return _die("only the user may approve or reject a lead — "
                        "the engine refuses actor=agent")
        key = queue_mod.job_key(row["company"], row["job_title"], row["job_url"])
        approve = args.decision == "approve"
        event = queue_mod.decision(key, approve, actor=args.actor, ts=_now(), note=args.note or "")
        update = {"company": row["company"], "job_title": row["job_title"],
                  "job_url": row["job_url"]}
        if approve:
            update["status"] = "Approved"
            update["review_decision"] = "approved"
            update["next_action"] = queue_mod.next_action("Approved")
        else:
            update["status"] = "Skipped"
            update["review_decision"] = "rejected"
            update["skip_reason"] = args.note or "rejected in review"
            update["next_action"] = queue_mod.next_action("Skipped")
        _record_and_upsert(args.workspace, args.data_dir, event, update, key_fields)
        print(f"review decision recorded: {key} -> {update['status']}")
        return 0
    if args.action == "transition":
        row = _find_row(rows, args.company, args.title, args.url or "")
        if row is None:
            return _die(f"lead not found: {args.company} / {args.title}")
        current = str(row.get("status", "")).strip()
        if current != args.from_stage:
            return _die(f"job is at {current!r}, not {args.from_stage!r}")
        key = queue_mod.job_key(row["company"], row["job_title"], row["job_url"])
        event = queue_mod.transition(
            key, args.from_stage, args.to_stage, actor=args.actor,
            ts=_now(), decision=args.decision or "", note=args.note or "",
        )
        update = {"company": row["company"], "job_title": row["job_title"],
                  "job_url": row["job_url"], "status": args.to_stage,
                  "next_action": queue_mod.next_action(args.to_stage)}
        if args.note and args.to_stage in ("Blocked", "Skipped", "NeedsUser"):
            update["blocker" if args.to_stage == "Blocked" else "notes"] = args.note
        _record_and_upsert(args.workspace, args.data_dir, event, update, key_fields)
        print(f"transition recorded: {key} {args.from_stage} -> {args.to_stage}")
        return 0
    if args.action == "sync":
        events = memory_mod.read(_events_path(args.workspace))
        conflicts = queue_mod.sync(rows, events)
        if conflicts:
            for c in conflicts:
                print(f"conflict: {c.job_key}: {c.message}")
            return 1
        print("csv stages consistent with the event log")
        return 0
    return _die(f"unknown action {args.action}")


def cmd_memory(args) -> int:
    events_path = _events_path(args.workspace)
    events = memory_mod.read(events_path)
    rows = _read_job_pool(args.data_dir)
    if args.action == "events":
        for e in events[-args.last:]:
            print(f"{e.ts} {e.actor:<5} {e.type:<18} {e.job_key[:50]}")
        return 0
    if args.action == "funnel":
        f = memory_mod.funnel(rows)
        for stage in ["discovered", "reviewed", "approved", "filled",
                      "awaiting_submit", "submitted", "in_interview",
                      "offer", "rejected", "skipped", "blocked"]:
            print(f"{stage:<16} {getattr(f, stage)}")
        print("conversions:", json.dumps(f.conversions(), indent=2))
        return 0
    if args.action in ("gaps", "strategy"):
        reports_dir = os.path.join(args.workspace, "artifacts", "match_reports")
        report_paths = [
            os.path.join(reports_dir, f)
            for f in sorted(os.listdir(reports_dir))
            if f.endswith(".json")
        ] if os.path.isdir(reports_dir) else []
        gaps = memory_mod.gap_analysis(report_paths)
        if args.action == "gaps":
            for g in gaps.entries:
                print(f"[{g.severity_weight:>4.0f}] {g.requirement} "
                      f"({g.kind}, seen {g.count}x)")
                print(f"       -> {g.suggestion}")
            if not gaps.entries:
                print("no gaps recorded yet")
            return 0
        report = memory_mod.strategy(rows, gaps)
        print(memory_mod.render_strategy_markdown(report))
        return 0
    return _die(f"unknown action {args.action}")


def cmd_eval(args) -> int:
    if args.suite == "all":
        suites = list(eval_mod.SUITES)
    else:
        suites = [args.suite]
    results = []
    for suite in suites:
        golden = args.golden
        system = args.system
        if golden is None or system is None:
            base = os.path.join(args.datasets, "eval", suite)
            golden = golden or os.path.join(base, "golden")
            system = system or os.path.join(base, "system")
        results.append(eval_mod.run(suite, golden, system))
    print(eval_mod.render_markdown(results))
    return 0


def cmd_agent(args) -> int:
    """LLM-driven agent steps. Drafts come from the LLM; the deterministic
    engine still validates every artifact (docs/adr/0001). Requires
    CAREOS_LLM_API_KEY (and optionally CAREOS_LLM_BASE_URL / MODEL)."""
    if args.action == "profile":
        p = agent_mod.build_job_profile(args.goal)
        profile_mod.save(args.out, p, validate=True)
        print(f"agent profile -> {args.out}: role families={p.role_families}, "
              f"locations={p.locations} (awaiting user confirmation)")
        return 0
    if args.action == "jd":
        with open(args.text, "r", encoding="utf-8") as f:
            text = f.read()
        a = agent_mod.analyze_jd(text, args.job_key, company=args.company,
                                 role_title=args.role_title)
        _save_json(args.out, a.to_dict())
        print(f"agent JD analysis -> {args.out}: {len(a.requirements)} "
              f"requirements, {len(a.tech_stack)} tech stack items")
        return 0
    if args.action == "match":
        analysis = jd_mod.load(args.jd)
        with open(args.profile, "r", encoding="utf-8") as f:
            candidate = json.load(f)
        report = agent_mod.judge_match(analysis, candidate)
        _save_json(args.out, report.to_dict())
        print(f"agent match report -> {args.out}: score={report.score} "
              f"tier={report.tier} (score stamped by the engine, never the model)")
        return 0
    if args.action == "position":
        analysis = jd_mod.load(args.jd)
        with open(args.profile, "r", encoding="utf-8") as f:
            candidate = json.load(f)
        bank = evidence_mod.load_bank(args.bank)
        base_text = ""
        if args.base_resume:
            with open(args.base_resume, "r", encoding="utf-8") as f:
                base_text = f.read()
        positioning, report = agent_mod.build_positioning(
            analysis, candidate, bank, base_text)
        positioning_mod.save(args.out, positioning)
        if report.ok:
            print(f"agent positioning -> {args.out}: Fact Lock passed "
                  f"({len(positioning.bullets)} bullets)")
            return 0
        print(f"agent positioning -> {args.out}: Fact Lock still reports "
              f"violations after the repair round:")
        for v in report.violations:
            print(f"  bullet[{v.bullet_index}] {v.code}: {v.message}")
        return 1
    return _die(f"unknown action {args.action}")


def cmd_demo(args) -> int:
    return demo_mod.validate(args.demo_dir, verbose=True)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="careeros", description="CareerOS engine")
    p.add_argument("--data-dir", default="dashboard", help="CSV read model dir")
    p.add_argument("--workspace", default="workspace", help="artifacts + memory dir")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("profile", help="Job Profile handling")
    sp.add_argument("action", choices=["scaffold", "validate", "audit"])
    sp.add_argument("--goal", default="", help="natural-language Job Goal")
    sp.add_argument("--file", default="")
    sp.add_argument("--out", default="workspace/job_profiles/main.json")
    sp.set_defaults(func=cmd_profile)

    sj = sub.add_parser("jd", help="JD Analysis validation / keywords")
    sj.add_argument("action", choices=["validate", "keywords"])
    sj.add_argument("--file", default="")
    sj.add_argument("--text", default="")
    sj.add_argument("--top-n", type=int, default=15)
    sj.set_defaults(func=cmd_jd)

    sm = sub.add_parser("match", help="explainable Match Score")
    sm.add_argument("action", choices=["compute", "validate"])
    sm.add_argument("--report", required=True)
    sm.set_defaults(func=cmd_match)

    se = sub.add_parser("evidence", help="Evidence Bank checks")
    se.add_argument("action", choices=["bank-check", "whitelist"])
    se.add_argument("--bank", required=True)
    se.add_argument("--profile", default="")
    se.set_defaults(func=cmd_evidence)

    so = sub.add_parser("positioning", help="Fact Lock check on a Positioning")
    so.add_argument("action", nargs="?", choices=["check"], default="check",
                    help="check is the only action (optional for compatibility)")
    so.add_argument("--file", required=True)
    so.add_argument("--bank", required=True)
    so.add_argument("--profile", required=True)
    so.add_argument("--base-resume", default="")
    so.set_defaults(func=cmd_positioning)

    sq = sub.add_parser("queue", help="pipeline state machine + batch review")
    sq.add_argument("action", choices=["status", "add-lead", "review", "set-match",
                                       "decide", "transition", "sync"])
    sq.add_argument("--company", default="")
    sq.add_argument("--title", default="")
    sq.add_argument("--url", default="")
    sq.add_argument("--role-family", default="")
    sq.add_argument("--location", default="")
    sq.add_argument("--source", default="")
    sq.add_argument("--score", type=float, default=None)
    sq.add_argument("--tier", default="")
    sq.add_argument("--report-ref", default="")
    sq.add_argument("--jd-ref", default="")
    sq.add_argument("--move-to-review", action="store_true")
    sq.add_argument("--from-stage", dest="from_stage", default="")
    sq.add_argument("--to-stage", dest="to_stage", default="")
    sq.add_argument("--actor", default="agent", choices=["agent", "user"])
    sq.add_argument("--decision", default="", help="e.g. approve/reject/confirmed")
    sq.add_argument("--note", default="")
    # Same options as the top-level parser, accepted after the subcommand per
    # SKILL.md. SUPPRESS so a pre-subcommand --data-dir value is not
    # clobbered by the subparser's default (argparse defaults override
    # values parsed by the parent parser).
    sq.add_argument("--data-dir", default=argparse.SUPPRESS,
                    help="CSV read model dir (accepted after the subcommand, per SKILL.md)")
    sq.add_argument("--workspace", default=argparse.SUPPRESS,
                    help="artifacts + memory dir (accepted after the subcommand, per SKILL.md)")
    sq.set_defaults(func=cmd_queue)

    sy = sub.add_parser("memory", help="career memory: events/funnel/gaps/strategy")
    sy.add_argument("action", choices=["events", "funnel", "gaps", "strategy"])
    sy.add_argument("--last", type=int, default=20)
    sy.add_argument("--data-dir", default=argparse.SUPPRESS,
                    help="CSV read model dir (accepted after the subcommand, per SKILL.md)")
    sy.add_argument("--workspace", default=argparse.SUPPRESS,
                    help="artifacts + memory dir (accepted after the subcommand, per SKILL.md)")
    sy.set_defaults(func=cmd_memory)

    sv = sub.add_parser("eval", help="agent evaluation against golden sets")
    sv.add_argument("suite", choices=["jd_parse", "matching", "fact_consistency",
                                      "form_filling", "all"])
    sv.add_argument("--datasets", default="datasets")
    sv.add_argument("--golden", default=None)
    sv.add_argument("--system", default=None)
    sv.set_defaults(func=cmd_eval)

    sd = sub.add_parser("demo", help="validate the synthetic demo workspace")
    sd.add_argument("--demo-dir", default="demo")
    sd.set_defaults(func=cmd_demo)

    sa = sub.add_parser("agent", help="LLM agent steps (engine-validated)")
    sa.add_argument("action", choices=["profile", "jd", "match", "position"])
    sa.add_argument("--goal", default="", help="natural-language Job Goal")
    sa.add_argument("--text", default="", help="path to raw JD text")
    sa.add_argument("--job-key", dest="job_key", default="",
                    help="company|title|url")
    sa.add_argument("--company", default="")
    sa.add_argument("--role-title", dest="role_title", default="")
    sa.add_argument("--jd", default="", help="path to a JD analysis JSON")
    sa.add_argument("--profile", default="", help="path to candidate profile JSON")
    sa.add_argument("--bank", default="", help="path to the evidence bank JSON")
    sa.add_argument("--base-resume", dest="base_resume", default="")
    sa.add_argument("--out", default="", help="output artifact path")
    sa.set_defaults(func=cmd_agent)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ValidationError as e:
        return _die(str(e))
    except llm_mod.LlmError as e:
        return _die(f"LLM error: {e}")
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
