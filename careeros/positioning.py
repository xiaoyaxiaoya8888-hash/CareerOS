"""Resume Positioning: load, save, and run the Fact Lock checks.

A Positioning is the agent's tailoring plan for one Job Lead: selected
experiences, per-bullet Claims with Evidence Links, and a strength level
(emphasize / reorder / rephrase — see CONTEXT.md). The Fact Lock
enforcement itself lives in careeros/evidence.py; this module is the
artifact-side seam: loading, saving, and one-call checking.

Interface:
    load(path) -> Positioning
    save(path, positioning)
    check_file(path, bank, whitelist, base_resume_text="") -> CheckReport
"""

from __future__ import annotations

import json
import os

from .evidence import CheckReport, check
from .models import Positioning, ValidationError

STRENGTH_LEVELS = {
    # Increasing intervention, matching SKILL.md and CONTEXT.md:
    # reorder < emphasize < rephrase.
    "reorder": "reorder bullets and sections; wording untouched",
    "emphasize": "reorder and foreground the JD-relevant facts, still in the "
                 "original wording",
    "rephrase": "rewrite bullets in JD language; Fact Lock still applies — "
                "no new entities, metrics, or claims",
}


def load(path: str) -> Positioning:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ValidationError(f"positioning not found: {path}")
    except json.JSONDecodeError as e:
        raise ValidationError(f"positioning is not valid JSON ({path}): {e}")
    return Positioning.from_dict(data)


def save(path: str, positioning: Positioning) -> None:
    positioning.validate()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(positioning.to_dict(), f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def check_file(
    path: str,
    bank: dict,
    whitelist: list[str],
    base_resume_text: str = "",
) -> CheckReport:
    return check(load(path), bank, whitelist, base_resume_text)
