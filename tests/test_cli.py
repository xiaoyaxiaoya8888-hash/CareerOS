"""CLI integration: the write path goes through the engine and is audited."""

import os

from careeros import cli
from careeros import csvio

JOB_POOL_HEADER = ["date_found", "company", "job_title", "role_family", "level",
                   "location", "remote_policy", "source", "job_url", "posted_date",
                   "priority", "status", "resume_variant", "skip_reason", "blocker",
                   "next_action", "notes", "cohort_match_status", "current_stage"]


def _init_dirs(tmp_path):
    data = tmp_path / "dashboard"
    ws = tmp_path / "workspace"
    data.mkdir(), ws.mkdir()
    csvio.write_rows(str(data / "job_pool.csv"), JOB_POOL_HEADER, [])
    return str(data), str(ws)


def _run(argv, capsys=None):
    code = cli.main(argv)
    out = capsys.readouterr().out if capsys else ""
    return code, out


def test_full_queue_flow_with_gates(tmp_path, capsys):
    data, ws = _init_dirs(tmp_path)
    # 1. agent finds a lead
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "add-lead",
                    "--company", "星海科技", "--title", "AI 后端工程师",
                    "--source", "boss", "--actor", "agent"], capsys)
    assert code == 0
    _, rows = csvio.read_rows(os.path.join(data, "job_pool.csv"))
    assert rows[0]["status"] == "Pending"
    # 2. agent moves it to Review after scoring
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "set-match",
                    "--company", "星海科技", "--title", "AI 后端工程师",
                    "--score", "82", "--tier", "Strong", "--move-to-review",
                    "--actor", "agent"], capsys)
    assert code == 0
    _, rows = csvio.read_rows(os.path.join(data, "job_pool.csv"))
    assert rows[0]["status"] == "Review" and rows[0]["match_score"] == "82"
    # 3. agent may not approve — the review is the user's
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "transition",
                    "--company", "星海科技", "--title", "AI 后端工程师",
                    "--from-stage", "Review", "--to-stage", "Approved",
                    "--actor", "agent"], capsys)
    assert code != 0
    # 4. user approves via review decision (SKILL.md contract: --actor user)
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "decide",
                    "--company", "星海科技", "--title", "AI 后端工程师",
                    "--decision", "approve", "--note", "匹配度 82，同意投递",
                    "--actor", "user"], capsys)
    assert code == 0
    _, rows = csvio.read_rows(os.path.join(data, "job_pool.csv"))
    assert rows[0]["status"] == "Approved"
    assert rows[0]["review_decision"] == "approved"
    # 5. agent fills the form -> AwaitingSubmit
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "transition",
                    "--company", "星海科技", "--title", "AI 后端工程师",
                    "--from-stage", "Approved", "--to-stage", "Filling",
                    "--actor", "agent"], capsys)
    assert code == 0
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "transition",
                    "--company", "星海科技", "--title", "AI 后端工程师",
                    "--from-stage", "Filling", "--to-stage", "AwaitingSubmit",
                    "--actor", "agent"], capsys)
    assert code == 0
    # 6. the Confirmation Gate: agent cannot submit
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "transition",
                    "--company", "星海科技", "--title", "AI 后端工程师",
                    "--from-stage", "AwaitingSubmit", "--to-stage", "Submitted",
                    "--decision", "confirmed", "--actor", "agent"], capsys)
    assert code != 0
    # 7. user confirms -> Submitted
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "transition",
                    "--company", "星海科技", "--title", "AI 后端工程师",
                    "--from-stage", "AwaitingSubmit", "--to-stage", "Submitted",
                    "--decision", "confirmed", "--actor", "user"], capsys)
    assert code == 0
    _, rows = csvio.read_rows(os.path.join(data, "job_pool.csv"))
    assert rows[0]["status"] == "Submitted"
    # 8. CSV stays consistent with the event log
    code, out = _run(["--data-dir", data, "--workspace", ws, "queue", "sync"], capsys)
    assert code == 0
    # 9. memory funnel reflects the journey
    code, out = _run(["--data-dir", data, "--workspace", ws, "memory", "funnel"],
                     capsys)
    assert code == 0 and "submitted" in out


def test_reject_in_review_skips_with_reason(tmp_path, capsys):
    data, ws = _init_dirs(tmp_path)
    _run(["--data-dir", data, "--workspace", ws, "queue", "add-lead",
          "--company", "极点网络", "--title", "嵌入式开发", "--actor", "agent"], capsys)
    _run(["--data-dir", data, "--workspace", ws, "queue", "set-match",
          "--company", "极点网络", "--title", "嵌入式开发",
          "--score", "20", "--tier", "No-fit", "--move-to-review",
          "--actor", "agent"], capsys)
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "decide",
                    "--company", "极点网络", "--title", "嵌入式开发",
                    "--decision", "reject", "--note", "方向不符",
                    "--actor", "user"], capsys)
    assert code == 0
    _, rows = csvio.read_rows(os.path.join(data, "job_pool.csv"))
    assert rows[0]["status"] == "Skipped"
    assert rows[0]["skip_reason"] == "方向不符"


def test_illegal_skip_without_reason(tmp_path, capsys):
    data, ws = _init_dirs(tmp_path)
    _run(["--data-dir", data, "--workspace", ws, "queue", "add-lead",
          "--company", "x", "--title", "y", "--actor", "agent"], capsys)
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "transition",
                    "--company", "x", "--title", "y",
                    "--from-stage", "Pending", "--to-stage", "Skipped",
                    "--actor", "agent"], capsys)
    assert code != 0


def test_profile_scaffold_and_validate(tmp_path, capsys):
    out = str(tmp_path / "p.json")
    code, _ = _run(["profile", "scaffold", "--goal", "AI 方向，大厂",
                    "--out", out], capsys)
    assert code == 0
    code, _ = _run(["profile", "validate", "--file", out], capsys)
    assert code != 0  # scaffold is a draft: no role families yet


def test_match_compute_writes_score(tmp_path, capsys):
    import json
    report = tmp_path / "report.json"
    report.write_text(json.dumps({
        "job_key": "a|b|c",
        "verdicts": [{"requirement": "Python", "kind": "skill", "verdict": "met"},
                     {"requirement": "Redis", "kind": "skill", "verdict": "gap"}],
        "score": None, "tier": "",
    }, ensure_ascii=False), encoding="utf-8")
    code, _ = _run(["match", "compute", "--report", str(report)], capsys)
    assert code == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["score"] == 50.0 and data["tier"] == "Weak"
    code, _ = _run(["match", "validate", "--report", str(report)], capsys)
    assert code == 0


def test_positioning_check_flags_hallucination(tmp_path, capsys):
    import json
    bank = tmp_path / "bank.json"
    bank.write_text(json.dumps({"evidences": [{
        "id": "prj-1", "kind": "project", "title": "推荐系统",
        "facts": ["点击率提升 30%"], "organization": "", "period": "",
        "role": "", "artifacts": [], "verified_by": "", "notes": "",
    }]}, ensure_ascii=False), encoding="utf-8")
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({"skills": ["Python"]}, ensure_ascii=False),
                       encoding="utf-8")
    pos = tmp_path / "pos.json"
    pos.write_text(json.dumps({
        "job_key": "a|b|c", "base_resume_ref": "r.md",
        "selected_experiences": ["prj-1"], "strength_level": "rephrase",
        "bullets": [{"section": "项目", "claim": "将点击率提升 90%",
                     "evidence_ids": ["prj-1"]}],
    }, ensure_ascii=False), encoding="utf-8")
    code, out = _run(["positioning", "--file", str(pos),
                      "--bank", str(bank), "--profile", str(profile)], capsys)
    assert code == 1
    assert "unverified_metric" in out


def test_decide_refuses_agent_actor(tmp_path, capsys):
    """Regression: `queue decide` must never record an agent decision as the
    user's — the engine refuses actor=agent (docs/adr/0005)."""
    data, ws = _init_dirs(tmp_path)
    _run(["--data-dir", data, "--workspace", ws, "queue", "add-lead",
          "--company", "星海科技", "--title", "AI 后端工程师",
          "--actor", "agent"], capsys)
    _run(["--data-dir", data, "--workspace", ws, "queue", "set-match",
          "--company", "星海科技", "--title", "AI 后端工程师",
          "--score", "82", "--tier", "Strong", "--move-to-review",
          "--actor", "agent"], capsys)
    code, _ = _run(["--data-dir", data, "--workspace", ws, "queue", "decide",
                    "--company", "星海科技", "--title", "AI 后端工程师",
                    "--decision", "approve", "--actor", "agent"])  # no capsys
    assert code != 0
    err = capsys.readouterr().err  # _die prints to stderr
    assert "only the user" in err
    # still in Review, nothing was decided
    _, rows = csvio.read_rows(os.path.join(data, "job_pool.csv"))
    assert rows[0]["status"] == "Review"


def test_positioning_accepts_documented_check_form(tmp_path, capsys):
    """Regression: SKILL.md documents `positioning check --file ...`; the
    CLI must accept the `check` action (and the legacy form without it)."""
    import json
    bank = tmp_path / "bank.json"
    bank.write_text(json.dumps({"evidences": []}), encoding="utf-8")
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({"skills": ["Python"]}, ensure_ascii=False),
                       encoding="utf-8")
    pos = tmp_path / "pos.json"
    pos.write_text(json.dumps({
        "job_key": "a|b|c", "base_resume_ref": "r.md",
        "selected_experiences": [], "strength_level": "reorder",
        "bullets": [],
    }, ensure_ascii=False), encoding="utf-8")
    code, _ = _run(["positioning", "check", "--file", str(pos),
                    "--bank", str(bank), "--profile", str(profile)], capsys)
    assert code == 0
    code, _ = _run(["positioning", "--file", str(pos),
                    "--bank", str(bank), "--profile", str(profile)], capsys)
    assert code == 0


def test_data_dir_workspace_after_subcommand(tmp_path, capsys):
    """Regression: SKILL.md puts --data-dir/--workspace after the
    subcommand (`queue add-lead ... --data-dir dashboard --workspace
    workspace`); that placement must parse."""
    data, ws = _init_dirs(tmp_path)
    code, _ = _run(["queue", "add-lead", "--company", "星海科技",
                    "--title", "AI 后端工程师", "--actor", "agent",
                    "--data-dir", data, "--workspace", ws], capsys)
    assert code == 0
    _, rows = csvio.read_rows(os.path.join(data, "job_pool.csv"))
    assert rows[0]["company"] == "星海科技"
    code, out = _run(["memory", "events", "--data-dir", data,
                      "--workspace", ws], capsys)
    assert code == 0 and "lead_found" in out
