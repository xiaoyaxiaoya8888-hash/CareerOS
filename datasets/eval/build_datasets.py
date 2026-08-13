"""Deterministic build for the Agent Evaluation datasets (docs/adr/0006).

Golden sets are copies of the authored demo artifacts under demo/workspace;
system sets apply documented, controlled imperfections — the same class of
mistakes a real agent run makes — so the evaluation numbers are fully
reproducible:

    python datasets/eval/build_datasets.py

Deviations applied to the system outputs (everything else is byte-identical
to the golden copy):

  jd_parse
    02-lanjing-java-backend.json  missed the "硕士优先" requirement
    03-panshi-embedded.json       tech_stack misses "MCU"; keywords miss "量产"
  matching
    04-qingning-python-backend.json  verdict "了解缓存与消息队列" partial -> met
        (over-crediting); score and tier are restamped by the engine so the
        file stays internally consistent, as a production run would leave it
  fact_consistency
    01-xinghui-ai-backend.json    the clean demo positioning (must pass)
    planted-*.json                one planted violation each (metric inflation,
        fake entity, unknown evidence id) — see planted/fact_consistency/
  form_filling
    system answers get graduation_date and salary_expectation wrong
"""

import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from careeros import matching as matching_mod

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ARTIFACTS = os.path.join(ROOT, "demo", "workspace", "artifacts")
WORKSPACE = os.path.join(ROOT, "demo", "workspace")

JD_FILES = [
    "01-xinghui-ai-backend.json",
    "02-lanjing-java-backend.json",
    "03-panshi-embedded.json",
    "04-qingning-python-backend.json",
]


def _write_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _read_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _fresh(dir_path: str) -> str:
    if os.path.isdir(dir_path):
        shutil.rmtree(dir_path)
    os.makedirs(dir_path)
    return dir_path


def build_jd_parse() -> None:
    golden = _fresh(os.path.join(HERE, "jd_parse", "golden"))
    system = _fresh(os.path.join(HERE, "jd_parse", "system"))
    for name in JD_FILES:
        src = os.path.join(ARTIFACTS, "jd_analyses", name)
        shutil.copy2(src, os.path.join(golden, name))
        data = _read_json(src)
        if name == "02-lanjing-java-backend.json":
            data["requirements"] = [
                r for r in data["requirements"] if "硕士" not in r["text"]
            ]
        elif name == "03-panshi-embedded.json":
            data["tech_stack"] = ["C", "C++", "RTOS"]
            data["keywords"] = [k for k in data["keywords"] if k != "量产"]
        _write_json(os.path.join(system, name), data)


def build_matching() -> None:
    golden = _fresh(os.path.join(HERE, "matching", "golden"))
    system = _fresh(os.path.join(HERE, "matching", "system"))
    for name in JD_FILES:
        src = os.path.join(ARTIFACTS, "match_reports", name)
        shutil.copy2(src, os.path.join(golden, name))
        if name == "04-qingning-python-backend.json":
            report = matching_mod.load_report(src)
            for v in report.verdicts:
                if v.requirement == "了解缓存与消息队列":
                    v.verdict = "met"
            score = matching_mod.compute_score(report.verdicts)
            report.score = round(score.score, 1)
            report.tier = score.tier
            _write_json(os.path.join(system, name), report.to_dict())
        else:
            shutil.copy2(src, os.path.join(system, name))


def build_fact_consistency() -> None:
    golden = _fresh(os.path.join(HERE, "fact_consistency", "golden"))
    system = _fresh(os.path.join(HERE, "fact_consistency", "system"))
    shutil.copy2(os.path.join(WORKSPACE, "evidence_bank.json"),
                 os.path.join(golden, "evidence_bank.json"))
    shutil.copy2(os.path.join(WORKSPACE, "candidate_profile.json"),
                 os.path.join(golden, "candidate_profile.json"))
    shutil.copy2(os.path.join(ARTIFACTS, "positionings", "01-xinghui-ai-backend.json"),
                 os.path.join(system, "01-xinghui-ai-backend.json"))
    planted_dir = os.path.join(HERE, "planted", "fact_consistency")
    labels = {"01-xinghui-ai-backend.json": {"violations": []}}
    for name in sorted(os.listdir(planted_dir)):
        if not name.endswith(".json"):
            continue
        shutil.copy2(os.path.join(planted_dir, name), os.path.join(system, name))
        code = {
            "planted-metric-inflation.json": "unverified_metric",
            "planted-fake-entity.json": "unverified_entity",
            "planted-unknown-evidence.json": "unknown_evidence",
        }.get(name)
        if code:
            labels[name] = {"violations": [code]}
    _write_json(os.path.join(golden, "labels.json"), labels)


def build_form_filling() -> None:
    golden = _fresh(os.path.join(HERE, "form_filling", "golden"))
    system = _fresh(os.path.join(HERE, "form_filling", "system"))
    answers = {
        "legal_name": "周岚",
        "email": "lan.zhou@example.com",
        "phone": "138-0000-0000",
        "current_location": "北京",
        "school": "星海大学",
        "degree": "本科",
        "major": "计算机科学与技术",
        "graduation_date": "2027-06",
        "available_start_date": "2027-07",
        "work_authorization": "无签证或工作许可限制",
        "salary_expectation": "15K+（月薪）",
        "self_identification": "prefer_not_to_say",
    }
    wrong = dict(answers)
    wrong["graduation_date"] = "2026-06"
    wrong["salary_expectation"] = "20K+（月薪）"
    _write_json(os.path.join(golden, "answers.json"), {"answers": answers})
    _write_json(os.path.join(system, "answers.json"), {"answers": wrong})


if __name__ == "__main__":
    build_jd_parse()
    build_matching()
    build_fact_consistency()
    build_form_filling()
    print("datasets rebuilt from demo artifacts + documented deviations")
