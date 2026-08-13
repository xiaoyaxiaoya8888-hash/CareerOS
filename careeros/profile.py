"""Job Profile handling: scaffold from a Goal, load, validate, and audit.

The natural-language understanding step (Goal → structured fields) is the
agent's job, executed under SKILL.md. This module gives it a safe scaffold
to fill in and then validates the result, so a half-formed profile can
never silently poison downstream matching.

Interface:
    scaffold(goal_text) -> JobProfile        empty profile carrying the goal
    load(path) -> JobProfile
    save(path, profile)
    audit(profile) -> list[str]              human-readable warnings
"""

from __future__ import annotations

import json
import os

from .models import JobProfile, ValidationError


def scaffold(goal_text: str) -> JobProfile:
    """Create an agent-draft profile whose provenance points at the Goal."""
    return JobProfile(
        goal_text=goal_text,
        role_families=[],
        derived_from_goal=True,
        confirmed_by="agent-draft",
    )


def load(path: str) -> JobProfile:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ValidationError(f"job profile not found: {path}")
    except json.JSONDecodeError as e:
        raise ValidationError(f"job profile is not valid JSON ({path}): {e}")
    return JobProfile.from_dict(data)


def save(path: str, profile: JobProfile, validate: bool = True) -> None:
    """Persist a profile. Drafts (scaffolded, not yet confirmed) may be
    saved with validate=False; everything else is checked on save."""
    if validate:
        profile.validate()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(profile.to_dict(), f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def audit(profile: JobProfile) -> list[str]:
    """Deterministic sanity checks beyond schema; empty list means clean."""
    warnings: list[str] = []
    overlap = set(profile.role_families) & set(profile.roles_to_avoid)
    if overlap:
        warnings.append(
            f"role families appear in both targets and avoid-lists: {sorted(overlap)}"
        )
    if profile.remote_policy == "remote" and profile.locations:
        warnings.append(
            "remote_policy is 'remote' but locations are set — clarify whether "
            "location still matters"
        )
    if profile.compensation_min and profile.compensation_max:
        span = profile.compensation_max - profile.compensation_min
        if span > profile.compensation_min:
            warnings.append(
                "compensation range is wider than the floor — narrow it so "
                "matching can treat it as a signal, not noise"
            )
    if profile.derived_from_goal and not profile.confirmed_by:
        warnings.append("profile derived from a Goal is not yet confirmed by the user")
    return warnings
