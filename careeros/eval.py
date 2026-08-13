"""Agent Evaluation: measure agent-produced artifacts against Golden Sets.

Four suites, each comparing a `system/` directory of artifacts the agent
actually produced against a `golden/` directory of expected outputs:

  jd_parse           field-level P/R/F1 of JD Analysis extraction
  matching           verdict agreement, tier accuracy, score MAE
  fact_consistency   detection P/R/F1 for planted Fact Lock violations
  form_filling       field-value accuracy against the Candidate Profile

All golden sets are synthetic by construction (docs/adr/0006); the
numbers this module prints are reproducible by anyone running the CLI —
the README quotes none of them.

Interface:
    run(suite, golden_dir, system_dir, ctx) -> SuiteResult
    render_markdown(results) -> str
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

from . import evidence as evidence_mod
from . import jd as jd_mod
from . import matching as matching_mod
from .models import JDAnalysis, MatchReport, ValidationError, norm_key
from .positioning import load as load_positioning

SUITES = ("jd_parse", "matching", "fact_consistency", "form_filling")


@dataclass
class SuiteResult:
    suite: str
    n_files: int = 0
    file_results: list[dict] = field(default_factory=list)
    aggregate: dict = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "suite": self.suite,
            "n_files": self.n_files,
            "file_results": self.file_results,
            "aggregate": self.aggregate,
            "failures": self.failures,
        }


def _avg(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _json_files(directory: str) -> list[str]:
    if not os.path.isdir(directory):
        raise ValidationError(f"directory not found: {directory}")
    return sorted(
        f for f in os.listdir(directory) if f.endswith(".json") and not f.startswith("labels")
    )


def _run_jd_parse(golden_dir: str, system_dir: str) -> SuiteResult:
    result = SuiteResult(suite="jd_parse")
    for name in _json_files(golden_dir):
        sys_path = os.path.join(system_dir, name)
        if not os.path.exists(sys_path):
            result.failures.append(f"{name}: no system output file")
            continue
        try:
            system = jd_mod.load(sys_path)
            golden = jd_mod.load(os.path.join(golden_dir, name))
            fields = jd_mod.score_analysis(system, golden)
            result.file_results.append({"file": name, "fields": fields})
        except ValidationError as e:
            result.failures.append(f"{name}: {e}")
    result.n_files = len(result.file_results)
    field_names = ["requirements", "responsibilities", "tech_stack", "keywords"]
    agg = {"overall_f1": _avg([f["fields"]["overall_f1"] for f in result.file_results])}
    for fn in field_names:
        agg[f"{fn}_precision"] = _avg([f["fields"][fn]["precision"] for f in result.file_results])
        agg[f"{fn}_recall"] = _avg([f["fields"][fn]["recall"] for f in result.file_results])
        agg[f"{fn}_f1"] = _avg([f["fields"][fn]["f1"] for f in result.file_results])
    result.aggregate = agg
    return result


def _run_matching(golden_dir: str, system_dir: str) -> SuiteResult:
    result = SuiteResult(suite="matching")
    verdict_accs, tier_accs, score_errors = [], [], []
    for name in _json_files(golden_dir):
        sys_path = os.path.join(system_dir, name)
        if not os.path.exists(sys_path):
            result.failures.append(f"{name}: no system output file")
            continue
        try:
            system = matching_mod.load_report(sys_path)
            golden = matching_mod.load_report(os.path.join(golden_dir, name))
        except ValidationError as e:
            result.failures.append(f"{name}: {e}")
            continue
        gold_map = {norm_key(v.requirement): v for v in golden.verdicts}
        sys_map = {norm_key(v.requirement): v for v in system.verdicts}
        common = set(gold_map) & set(sys_map)
        acc = (
            sum(1 for k in common if gold_map[k].verdict == sys_map[k].verdict) / len(common)
            if common
            else 0.0
        )
        verdict_accs.append(acc)
        tier_ok = 1.0 if system.tier == golden.tier else 0.0
        tier_accs.append(tier_ok)
        if golden.score is not None and system.score is not None:
            score_errors.append(abs(golden.score - system.score))
        result.file_results.append(
            {
                "file": name,
                "verdict_accuracy": round(acc, 4),
                "matched_requirements": len(common),
                "golden_requirements": len(gold_map),
                "system_requirements": len(sys_map),
                "tier_ok": bool(tier_ok),
            }
        )
    result.n_files = len(result.file_results)
    result.aggregate = {
        "verdict_accuracy": _avg(verdict_accs),
        "tier_accuracy": _avg(tier_accs),
        "score_mae": _avg(score_errors),
    }
    return result


def _run_fact_consistency(golden_dir: str, system_dir: str) -> SuiteResult:
    result = SuiteResult(suite="fact_consistency")
    labels_path = os.path.join(golden_dir, "labels.json")
    with open(labels_path, "r", encoding="utf-8") as f:
        labels = json.load(f)
    tp = fp = fn = 0
    per_code = {}
    file_ok = 0
    for name, label in labels.items():
        sys_path = os.path.join(system_dir, name)
        if not os.path.exists(sys_path):
            result.failures.append(f"{name}: no system output file")
            continue
        try:
            report = _check_positioning_with_bank(sys_path, golden_dir)
        except ValidationError as e:
            result.failures.append(f"{name}: {e}")
            continue
        detected = {v.code for v in report.violations}
        expected = set(label.get("violations", []))
        for code in expected:
            if code in detected:
                tp += 1
                per_code.setdefault(code, [0, 0, 0])[0] += 1
            else:
                fn += 1
                per_code.setdefault(code, [0, 0, 0])[2] += 1
        for code in detected:
            if code not in expected:
                fp += 1
                per_code.setdefault(code, [0, 0, 0])[1] += 1
        presence_ok = bool(expected) == (not report.ok)
        file_ok += int(presence_ok)
        result.file_results.append(
            {
                "file": name,
                "expected": sorted(expected),
                "detected": sorted(detected),
                "presence_ok": presence_ok,
                "violations": [v.__dict__ for v in report.violations],
                "warnings": report.warnings,
            }
        )
    result.n_files = len(result.file_results)
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    result.aggregate = {
        "violation_precision": round(precision, 4),
        "violation_recall": round(recall, 4),
        "violation_f1": round(f1, 4),
        "file_accuracy": round(file_ok / result.n_files, 4) if result.n_files else 0.0,
        "per_code": {k: {"tp": v[0], "fp": v[1], "fn": v[2]} for k, v in per_code.items()},
    }
    return result


def _check_positioning_with_bank(sys_path: str, golden_dir: str):
    """Fact-consistency suite: the bank and candidate whitelist ship with
    the golden set so the check is self-contained."""
    bank = evidence_mod.load_bank(os.path.join(golden_dir, "evidence_bank.json"))
    with open(os.path.join(golden_dir, "candidate_profile.json"), "r", encoding="utf-8") as f:
        profile = json.load(f)
    whitelist = evidence_mod.build_whitelist(profile)
    return evidence_mod.check(load_positioning(sys_path), bank, whitelist)


def _run_form_filling(golden_dir: str, system_dir: str) -> SuiteResult:
    result = SuiteResult(suite="form_filling")
    with open(os.path.join(golden_dir, "answers.json"), "r", encoding="utf-8") as f:
        golden = json.load(f)["answers"]
    sys_path = os.path.join(system_dir, "answers.json")
    if not os.path.exists(sys_path):
        result.failures.append("answers.json: no system output file")
        return result
    with open(sys_path, "r", encoding="utf-8") as f:
        system = json.load(f)["answers"]
    correct = 0
    total = 0
    for field_id, expected in golden.items():
        total += 1
        actual = system.get(field_id, "")
        if _normalize_answer(actual) == _normalize_answer(expected):
            correct += 1
            result.file_results.append({"field": field_id, "ok": True})
        else:
            result.file_results.append(
                {"field": field_id, "ok": False,
                 "expected": expected, "got": actual}
            )
    result.n_files = len(result.file_results)
    result.aggregate = {
        "field_accuracy": round(correct / total, 4) if total else 0.0,
    }
    return result


def _normalize_answer(value) -> str:
    return re.sub(r"\s+", "", str(value or "")).lower()


_RUNNERS = {
    "jd_parse": _run_jd_parse,
    "matching": _run_matching,
    "fact_consistency": _run_fact_consistency,
    "form_filling": _run_form_filling,
}


def run(suite: str, golden_dir: str, system_dir: str) -> SuiteResult:
    if suite not in _RUNNERS:
        raise ValidationError(f"unknown suite {suite!r}; choices: {sorted(SUITES)}")
    return _RUNNERS[suite](golden_dir, system_dir)


def render_markdown(results: list[SuiteResult]) -> str:
    lines = ["# Agent Evaluation Report", ""]
    for r in results:
        lines.append(f"## {r.suite} ({r.n_files} artifact(s))")
        lines.append("")
        if r.failures:
            lines.append("Failures:")
            for failure in r.failures:
                lines.append(f"- {failure}")
            lines.append("")
        for key, value in r.aggregate.items():
            if isinstance(value, float):
                lines.append(f"- {key}: **{value:.4f}**")
            else:
                lines.append(f"- {key}: {value}")
        lines.append("")
    return "\n".join(lines)
