#!/usr/bin/env python3
"""Flag current/next-level skill tooltip formulas that freeze hard-point values.

During a tooltip's next-level calculation, ``lvl`` is advanced but ``blvl`` is
not. A main description formula that reads its own hard-point level must add
one only while that preview is active. This audit catches unguarded bare
``blvl`` references, explicit ``skill('<self>'.blvl)`` references, and
tooltip stat aliases backed by hard-point-dependent passive or aura calcs.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS_PATH = ROOT / "source" / "tables" / "skills.json"
SKILLDESC_PATH = ROOT / "source" / "tables" / "skilldesc.json"
BARE_BLVL = re.compile(r"(?<![.A-Za-z0-9_])blvl\b")
STAT_ALIAS = re.compile(r"\b(pst|ast)([1-9])\b")


def has_preview_guard(formula: str, skill: str) -> bool:
    """Accept equivalent preview guards regardless of formula spacing."""
    return bool(
        re.search(
            rf"\blvl\s*>\s*skill\(\s*'{re.escape(skill)}'\s*\.lvl\s*\)",
            formula,
        )
    )


def records(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as source:
        return json.load(source)["records"]


def main() -> int:
    descriptions = {
        record["fields"].get("skilldesc"): record["fields"]
        for record in records(SKILLDESC_PATH)
    }
    findings: list[tuple[str, str, str, str]] = []

    for record in records(SKILLS_PATH):
        fields = record["fields"]
        skill = fields.get("skill")
        description = descriptions.get(fields.get("skilldesc"))
        if not skill or not description:
            continue

        self_blvl = f"skill('{skill}'.blvl)"
        for field, formula in description.items():
            if not field.startswith("desccalc") or not isinstance(formula, str):
                continue
            uses_hard_points = BARE_BLVL.search(formula) or self_blvl in formula
            if uses_hard_points and not has_preview_guard(formula, skill):
                findings.append((skill, field, formula, "direct hard-point reference"))

            for match in STAT_ALIAS.finditer(formula):
                source_prefix = "passivecalc" if match.group(1) == "pst" else "aurastatcalc"
                source_field = f"{source_prefix}{match.group(2)}"
                source_formula = fields.get(source_field, "")
                source_uses_hard_points = (
                    isinstance(source_formula, str)
                    and (BARE_BLVL.search(source_formula) or self_blvl in source_formula)
                )
                if source_uses_hard_points:
                    findings.append(
                        (
                            skill,
                            field,
                            formula,
                            f"{match.group(0)} aliases {source_field}={source_formula}",
                        )
                    )

    if findings:
        print("Hard-point tooltip formulas missing a next-level preview guard:")
        for skill, field, formula, reason in findings:
            print(f"- {skill}: {field} = {formula} ({reason})")
        return 1

    print("Hard-point tooltip preview audit passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
