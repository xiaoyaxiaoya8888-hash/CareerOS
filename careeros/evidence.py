"""Evidence Bank and the deterministic half of the Fact Lock.

The Fact Lock invariant says a Resume Positioning may reorder, emphasize,
and rephrase — but never introduce a Claim not traceable to the Candidate
Profile or Evidence Bank (docs/adr/0004). This module enforces the part a
machine can prove:

  - every Claim carries Evidence Links (structural, in models.py)
  - every linked evidence id exists in the bank
  - every name-like or quantified token in a Claim appears in the linked
    evidence text or the global candidate whitelist (skills, schools,
    companies)

What heuristics cannot judge ("does this rephrase change the meaning?")
is measured instead by the fact_consistency golden set in careeros/eval.py.
The README states this split honestly.

Interface:
    load_bank(path) -> dict[str, Evidence]
    build_whitelist(candidate_profile: dict) -> list[str]
    check(positioning, bank, whitelist, base_resume_text="") -> CheckReport
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .models import Evidence, Positioning, ValidationError

# Tokens that look like names but are everyday tech vocabulary — not
# subject to the whitelist. Keeping this list short and boring avoids
# false positives on skills mentioned in passing.
_COMMON_TECH = {
    "ai", "llm", "api", "http", "https", "sdk", "cli", "ui", "db", "sql",
    "nosql", "web", "app", "oss", "saas", "gpu", "cpu", "rpc", "orm",
    "iot", "cv", "nlp", "vpn", "cdn", "ci", "cd", "git", "ide", "tcp",
    "json", "xml", "csv", "html", "css", "js", "ts", "os", "ops", "ml",
    "dl", "qa", "poc", "mvp", "agile", "scrum", "rest", "graphql",
    "udp", "grpc", "ws", "mq", "etl", "bi", "da", "ds", "dba",
    "aigc", "rag", "gpt", "ocr", "asr", "tts", "rpa", "sa", "se", "pm",
    "hr", "it", "ai大模型", "大模型",
}

# Chinese organization-name suffixes: a CJK token ending in one of these
# is treated as a named entity and must be whitelisted.
_ORG_SUFFIX = (
    "大学", "学院", "公司", "集团", "科技", "网络", "研究院", "研究所",
    "实验室", "银行", "证券", "保险", "工作室", "事务所", "中心", "厂",
    "股份", "有限", "控股",
)

_NAME_RE = re.compile(r"[一-龥A-Za-z0-9·]{2,24}")
_CJK_ORG_RE = re.compile(r"[一-龥]{2,24}?(?:" + "|".join(_ORG_SUFFIX) + r")")
_ASCII_WORD_RE = re.compile(r"[A-Z][A-Za-z0-9+#.]{1,}")
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?(?:%|万|千|k|K|w|W)?")
_YEAR_RE = re.compile(r"^(19|20)\d{2}$")


@dataclass
class Violation:
    code: str  # unknown_evidence | unverified_entity | unverified_metric
    message: str
    bullet_index: int
    token: str = ""


@dataclass
class CheckReport:
    violations: list[Violation] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    support_ratios: dict[int, float] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.violations

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "violations": [v.__dict__ for v in self.violations],
            "warnings": self.warnings,
            "support_ratios": self.support_ratios,
        }


def load_bank(path: str) -> dict[str, Evidence]:
    """Load an Evidence Bank JSON file; key = evidence id."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ValidationError(f"evidence bank not found: {path}")
    except json.JSONDecodeError as e:
        raise ValidationError(f"evidence bank is not valid JSON ({path}): {e}")
    entries = data.get("evidences", [])
    bank = {}
    for item in entries:
        ev = Evidence(
            id=str(item.get("id", "")),
            kind=str(item.get("kind", "other")),
            title=str(item.get("title", "")),
            organization=str(item.get("organization", "")),
            period=str(item.get("period", "")),
            role=str(item.get("role", "")),
            facts=[str(f) for f in item.get("facts", [])],
            artifacts=[str(a) for a in item.get("artifacts", [])],
            verified_by=str(item.get("verified_by", "")),
            notes=str(item.get("notes", "")),
        )
        if ev.id in bank:
            raise ValidationError(f"duplicate evidence id in bank: {ev.id}")
        bank[ev.id] = ev
    return bank


def build_whitelist(candidate_profile: dict) -> list[str]:
    """Collect the globally allowed names from a Candidate Profile.

    Reads the additive structured sections (skills / education / experience)
    plus contact-level fields. The original template has no such sections,
    so absence degrades gracefully to an empty whitelist.
    """
    out: list[str] = []
    for skill in candidate_profile.get("skills", []):
        out.append(str(skill).strip())
    for edu in candidate_profile.get("education", []):
        if isinstance(edu, dict):
            out.append(str(edu.get("school", "")).strip())
    for exp in candidate_profile.get("experience", []):
        if isinstance(exp, dict):
            out.append(str(exp.get("company", "")).strip())
    return [s for s in out if s]


def _allowed_corpus(linked: list[Evidence], whitelist: list[str]) -> str:
    parts = [w.lower() for w in whitelist]
    for ev in linked:
        parts.append(ev.id.lower())
        parts.append(ev.title.lower())
        parts.append(ev.organization.lower())
        parts.append(ev.role.lower())
        for f in ev.facts:
            parts.append(f.lower())
    return "\n".join(parts)


def _token_ok(token: str, corpus: str, skills_lower: set[str]) -> bool:
    t = token.strip().lower()
    if not t:
        return True
    if t in _COMMON_TECH or t in skills_lower:
        return True
    return t in corpus


# Leading function words the non-greedy org regex can swallow ("在腾讯科技"
# instead of "腾讯科技"). Trimmed while at least 2 name characters remain.
_LEADING_JUNK = set("在于为与和及对向从由给被把跟同到用以就而或")


def _trim_leading_junk(token: str) -> str:
    while len(token) > 2 and token[0] in _LEADING_JUNK:
        token = token[1:]
    return token


def _extract_org_tokens(text: str) -> list[str]:
    tokens = []
    for m in _CJK_ORG_RE.finditer(text):
        tokens.append(_trim_leading_junk(m.group(0)))
    for m in _ASCII_WORD_RE.finditer(text):
        word = m.group(0)
        if word not in _COMMON_TECH:
            tokens.append(word)
    return tokens


def _extract_metric_tokens(text: str) -> list[str]:
    out = []
    for m in _NUMBER_RE.finditer(text):
        token = m.group(0)
        # Bare 4-digit years are dates, not claimed metrics.
        if _YEAR_RE.match(token):
            continue
        out.append(token)
    return out


def check(
    positioning: Positioning,
    bank: dict[str, Evidence],
    whitelist: list[str],
    base_resume_text: str = "",
) -> CheckReport:
    """Run the deterministic Fact Lock checks on one Positioning.

    Violation codes:
      unknown_evidence    an Evidence Link points at a missing evidence id
      unverified_entity   a name-like token absent from linked evidence
                          and the global whitelist
      unverified_metric   a quantified token absent from linked evidence
    Warnings include the content-word support ratio per bullet, a weak
    signal that flags bullets whose wording drifts far from their sources.
    """
    report = CheckReport()
    skills_lower = {w.lower() for w in whitelist}
    for i, bullet in enumerate(positioning.bullets):
        linked: list[Evidence] = []
        for eid in bullet.evidence_ids:
            ev = bank.get(eid)
            if ev is None:
                report.violations.append(
                    Violation("unknown_evidence", f"evidence id {eid!r} not in bank", i, eid)
                )
            else:
                linked.append(ev)
        if not linked:
            continue
        corpus = _allowed_corpus(linked, whitelist)
        for token in _extract_org_tokens(bullet.claim):
            if not _token_ok(token, corpus, skills_lower):
                report.violations.append(
                    Violation(
                        "unverified_entity",
                        f"name-like token {token!r} not found in linked evidence "
                        "or candidate whitelist",
                        i,
                        token,
                    )
                )
        for token in _extract_metric_tokens(bullet.claim):
            if token.lower() not in corpus:
                report.violations.append(
                    Violation(
                        "unverified_metric",
                        f"quantified token {token!r} not found in linked evidence facts",
                        i,
                        token,
                    )
                )
        # Support ratio: share of content words backed by sources. Weak
        # support is a warning, not a violation — rephrasing legitimately
        # introduces function words the sources don't contain.
        words = re.findall(r"[一-龥]{2,}|[a-zA-Z][a-zA-Z0-9+#.]*", bullet.claim)
        words = [w for w in words if w.lower() not in _COMMON_TECH]
        if words:
            backed = sum(1 for w in words if w.lower() in corpus)
            report.support_ratios[i] = round(backed / len(words), 3)
            if report.support_ratios[i] < 0.5:
                report.warnings.append(
                    f"bullet {i}: only {report.support_ratios[i]:.0%} of content "
                    "words are backed by linked evidence or the profile — "
                    "review the wording"
                )
    if base_resume_text and not positioning.bullets:
        report.warnings.append("positioning has no bullets but references a base resume")
    return report
