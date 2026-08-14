"""Validate the synthetic demo workspace and narrate the full loop.

The demo data under demo/ is authored and committed (docs/adr/0006):
a fictional candidate, three fictional companies, and the artifacts an
agent run would produce for them. This module re-runs every engine check
against that data — schema validation, score recomputation, the Fact
Lock, and CSV/event-log consistency — and then prints the walkthrough,
so `careeros demo` is a self-checking tour of the system.

Interface:
    validate(demo_dir, verbose=False) -> int   exit code
"""

from __future__ import annotations

import json
import os

from . import csvio
from . import evidence as evidence_mod
from . import matching as matching_mod
from . import memory as memory_mod
from . import positioning as positioning_mod
from . import profile as profile_mod
from . import queue as queue_mod
from .models import ValidationError


def _p(demo_dir: str, *parts: str) -> str:
    return os.path.join(demo_dir, *parts)


def _ok(what: str) -> None:
    print(f"  [ok] {what}")


def _fail(what: str) -> None:
    print(f"  [FAIL] {what}")


def _artifact_dir(demo_dir: str, name: str) -> str:
    return _p(demo_dir, "workspace", "artifacts", name)


def _run_checks(demo_dir: str) -> int:
    errors = 0

    # 1. CSV read model
    print("dashboard CSVs:")
    for csv_name in ("job_pool.csv", "application_log.csv", "follow_up.csv",
                     "blocker_queue.csv", "daily_dashboard.csv",
                     "automation_rules.csv", "resume_rules.csv"):
        path = _p(demo_dir, "dashboard", csv_name)
        try:
            _, rows = csvio.read_rows(path)
            _ok(f"{csv_name}: {len(rows)} row(s)")
        except ValidationError as e:
            _fail(f"{csv_name}: {e}")
            errors += 1

    # 2. Job Profile
    print("workspace artifacts:")
    profile_path = _p(demo_dir, "workspace", "job_profiles", "main.json")
    try:
        job_profile = profile_mod.load(profile_path)
        warnings = profile_mod.audit(job_profile)
        _ok(f"job profile valid ({len(job_profile.role_families)} role family) — "
            f"{len(warnings)} audit warning(s)")
        for w in warnings:
            print(f"      audit: {w}")
    except ValidationError as e:
        _fail(f"job profile: {e}")
        errors += 1
        job_profile = None

    # 3. Evidence Bank + Fact Lock on every positioning
    bank_path = _p(demo_dir, "workspace", "evidence_bank.json")
    try:
        bank = evidence_mod.load_bank(bank_path)
        _ok(f"evidence bank: {len(bank)} entries")
    except ValidationError as e:
        _fail(f"evidence bank: {e}")
        errors += 1
        bank = {}
    candidate_path = _p(demo_dir, "workspace", "candidate_profile.json")
    with open(candidate_path, "r", encoding="utf-8") as f:
        candidate = json.load(f)
    whitelist = evidence_mod.build_whitelist(candidate)
    _ok(f"candidate whitelist: {len(whitelist)} names")

    positionings_dir = _artifact_dir(demo_dir, "positionings")
    for name in sorted(os.listdir(positionings_dir)):
        if not name.endswith(".json"):
            continue
        try:
            report = positioning_mod.check_file(
                os.path.join(positionings_dir, name), bank, whitelist
            )
            if report.ok:
                _ok(f"fact lock: {name} passes")
            else:
                _fail(f"fact lock: {name} has {len(report.violations)} violation(s)")
                for v in report.violations:
                    print(f"        {v.code}: {v.message}")
                errors += 1
            for w in report.warnings:
                print(f"      warn: {w}")
        except ValidationError as e:
            _fail(f"positioning {name}: {e}")
            errors += 1

    # 4. Match Reports: recompute every score
    reports_dir = _artifact_dir(demo_dir, "match_reports")
    for name in sorted(os.listdir(reports_dir)):
        if not name.endswith(".json"):
            continue
        try:
            match_report = matching_mod.load_report(os.path.join(reports_dir, name))
            check = matching_mod.validate_report(match_report)
            if check.ok:
                _ok(f"match score: {name} -> {check.computed.score:.0f} "
                    f"({check.computed.tier}) consistent")
            else:
                _fail(f"match score: {name}: {check.message}")
                errors += 1
        except ValidationError as e:
            _fail(f"match report {name}: {e}")
            errors += 1

    # 5. Event log + CSV consistency
    events_path = _p(demo_dir, "workspace", "career_memory", "events.jsonl")
    try:
        events = memory_mod.read(events_path)
        _ok(f"career memory: {len(events)} event(s)")
    except ValidationError as e:
        _fail(f"career memory: {e}")
        errors += 1
        events = []
    try:
        _, job_pool_rows = csvio.read_rows(_p(demo_dir, "dashboard", "job_pool.csv"))
        conflicts = queue_mod.sync(job_pool_rows, events)
        if conflicts:
            for c in conflicts:
                _fail(f"stage conflict: {c.job_key}: {c.message}")
            errors += len(conflicts)
        else:
            _ok("csv stages consistent with the event log")
    except ValidationError as e:
        _fail(f"queue sync: {e}")
        errors += 1
    return errors


def _walkthrough(demo_dir: str) -> None:
    events_path = _p(demo_dir, "workspace", "career_memory", "events.jsonl")
    events = memory_mod.read(events_path)
    print()
    print("=== The loop, as recorded in Career Memory ===")
    print()
    for e in events:
        actor = "you " if e.actor == "user" else "agent"
        extra = ""
        if e.type == "stage_transition":
            extra = f"{e.from_stage} -> {e.to_stage}"
        elif e.type == "review_decided":
            extra = f"decision={e.decision}"
        line = f"[{e.ts[:16]}] {actor:<6} {e.type:<18} {extra} {e.note}".rstrip()
        print(f"  {line}")
    print()
    print("=== Derived analysis (deterministic) ===")
    _, job_pool_rows = csvio.read_rows(_p(demo_dir, "dashboard", "job_pool.csv"))
    funnel = memory_mod.funnel(job_pool_rows)
    print(f"  queue now: {funnel.discovered} discovered, {funnel.reviewed} at Review, "
          f"{funnel.approved} at Approved, {funnel.filled} at Filling, "
          f"{funnel.awaiting_submit} at AwaitingSubmit, {funnel.submitted} Submitted, "
          f"{funnel.skipped} Skipped")
    reviewed = sum(1 for e in events if e.type == "review_decided")
    approved = sum(1 for e in events if e.type == "review_decided"
                   and e.decision == "approved")
    print(f"  batch review (event log): {reviewed} decisions — "
          f"{approved} approved, {reviewed - approved} rejected")
    print("  nothing auto-submitted: Submitted stages only come from a "
          "user-confirmed transition (Confirmation Gate)")
    reports_dir = _artifact_dir(demo_dir, "match_reports")
    gaps = memory_mod.gap_analysis(
        [os.path.join(reports_dir, f) for f in sorted(os.listdir(reports_dir))
         if f.endswith(".json")]
    )
    if gaps.entries:
        print("  top gap:", gaps.entries[0].requirement)
    print()
    print("Run `careeros memory strategy --data-dir demo/dashboard "
          "--workspace demo/workspace` for the full strategy report.")


def validate(demo_dir: str, verbose: bool = True) -> int:
    print("CareerOS demo validation")
    print("=======================")
    errors = _run_checks(demo_dir)
    if verbose:
        _walkthrough(demo_dir)
    print()
    if errors:
        print(f"demo validation failed: {errors} error(s)")
        return 1
    print("demo validation passed — every artifact is consistent")
    return 0
