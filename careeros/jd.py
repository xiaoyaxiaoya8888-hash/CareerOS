"""JD Analysis validation, deterministic keyword extraction, and eval scoring.

The agent reads a JD and writes a structured JDAnalysis artifact; this
module checks its shape, provides a no-LLM keyword baseline (used to keep
the agent honest and to power the jd_parse golden set), and scores one
analysis against a golden one field by field.

Interface:
    load(path) -> JDAnalysis
    extract_keywords(text, top_n=15) -> list[str]
    score_analysis(system, golden) -> dict     per-field P/R/F1 + overall
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from .models import JDAnalysis, ValidationError, norm_key

_STOPWORDS = {
    "the", "and", "for", "with", "you", "will", "our", "your", "are",
    "负责", "参与", "相关", "以上", "优先", "具有", "良好", "团队",
    "工作", "经验", "能力", "要求", "岗位", "职责", "任职", "以及",
    "或者", "能够", "进行", "熟悉", "了解", "具备", "我们", "公司",
    "提供", "包括", "其他", "熟练", "掌握",
}

# A deliberately small, boring tech dictionary: boosts terms that matter
# for matching. Unknown terms still surface via frequency.
_TECH_DICT = {
    "python", "java", "go", "golang", "c++", "javascript", "typescript",
    "rust", "sql", "mysql", "postgresql", "redis", "mongodb", "kafka",
    "rabbitmq", "docker", "kubernetes", "k8s", "linux", "git", "spring",
    "django", "flask", "fastapi", "vue", "react", "pytorch", "tensorflow",
    "hadoop", "spark", "flink", "hive", "微服务", "分布式", "高并发",
    "大模型", "深度学习", "机器学习", "自然语言处理", "计算机视觉",
    "推荐系统", "搜索", "推理", "训练", "prompt", "rag", "agent",
    "llm", "nlp", "langchain", "向量数据库", "embedding", "fine-tuning",
    "微调", "多模态", "云计算", "数据仓库", "数据分析", "爬虫",
}

_TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9+#.\-]*|[一-龥]{2,}")


def load(path: str) -> JDAnalysis:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ValidationError(f"jd analysis not found: {path}")
    except json.JSONDecodeError as e:
        raise ValidationError(f"jd analysis is not valid JSON ({path}): {e}")
    return JDAnalysis.from_dict(data)


def extract_keywords(text: str, top_n: int = 15) -> list[str]:
    """Deterministic keyword baseline: token frequency + tech dictionary boost."""
    tokens = [t.lower() for t in _TOKEN_RE.findall(text)]
    tokens = [t for t in tokens if t not in _STOPWORDS and len(t) > 1]
    counts = Counter(tokens)
    for term in _TECH_DICT:
        if term in counts:
            counts[term] *= 3
    return [t for t, _ in counts.most_common(top_n)]


_normalize = norm_key  # one canonical normalizer (careeros/models.py)


def _set_metrics(system: set, golden: set) -> dict:
    tp = len(system & golden)
    precision = tp / len(system) if system else 0.0
    recall = tp / len(golden) if golden else 1.0 if not system else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    return {"precision": round(precision, 4), "recall": round(recall, 4),
            "f1": round(f1, 4), "tp": tp, "n_system": len(system), "n_golden": len(golden)}


def _exact_metrics(system, golden) -> dict:
    ok = 1.0 if str(system or "").strip() == str(golden or "").strip() else 0.0
    return {"exact": ok}


def score_analysis(system: JDAnalysis, golden: JDAnalysis) -> dict:
    """Score a produced JDAnalysis against a golden one, field by field."""
    # Values are per-field metric dicts, plus one float (overall_f1).
    fields: dict[str, Any] = {}

    sys_reqs = {_normalize(r.text) for r in system.requirements}
    gold_reqs = {_normalize(r.text) for r in golden.requirements}
    fields["requirements"] = _set_metrics(sys_reqs, gold_reqs)

    sys_resp = {_normalize(r["text"]) for r in system.responsibilities}
    gold_resp = {_normalize(r["text"]) for r in golden.responsibilities}
    fields["responsibilities"] = _set_metrics(sys_resp, gold_resp)

    fields["tech_stack"] = _set_metrics(
        {_normalize(t) for t in system.tech_stack},
        {_normalize(t) for t in golden.tech_stack},
    )
    fields["keywords"] = _set_metrics(
        {_normalize(k) for k in system.keywords},
        {_normalize(k) for k in golden.keywords},
    )
    fields["education_degree"] = _exact_metrics(
        system.education_degree, golden.education_degree
    )
    fields["experience_years_min"] = _exact_metrics(
        system.experience_years_min, golden.experience_years_min
    )

    def _scoreable(m: dict) -> bool:
        return "f1" in m

    overall_f1 = sum(m["f1"] for m in fields.values() if _scoreable(m))
    overall_n = sum(1 for m in fields.values() if _scoreable(m))
    fields["overall_f1"] = round(overall_f1 / overall_n, 4) if overall_n else 0.0
    return fields
