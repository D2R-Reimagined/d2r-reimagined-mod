#!/usr/bin/env python3
"""Flag current/next-level skill tooltip formulas that freeze hard-point values.

During a tooltip's next-level calculation, ``lvl`` is advanced but ``blvl`` is
not. A main description formula that reads its own hard-point level must add
one only while that preview is active. This audit catches unguarded bare
``blvl`` references, explicit ``skill('<self>'.blvl)`` references, and
tooltip stat aliases backed by hard-point-dependent passive or aura calcs.

Run tests: python -m unittest discover -s scripts -p "test_audit_skill_tooltip_hardpoints.py"

When flagged, use the standard expression:
    blvl+((lvl>skill('Your Skill'.lvl))?1:0)
Every own-skill hard-point reference must be corrected individually, including
references reached through pst/ast/clc/len aliases. Other skills' hard points are
synergies and are not advanced by this preview. Split hard/bonus divisions
must preserve integer rounding; do not simplify them using real arithmetic.

Exception: a proven additive shared sum containing exactly one own base-level
term, minus that same base level, represents other skills only. Leave both
terms unguarded: advancing just the subtraction creates a regression. The
audit expands only pure sums of skill base levels to recognize this case;
weighted, capped, or otherwise unfamiliar expressions require review.

New skills assigned to a supported playable class are discovered from the
tables automatically. This is a conservative pattern check, not a formula
interpreter or proof of gameplay correctness. Investigate unfamiliar formulas
before changing them. Extend accepted syntax only with a focused regression
test demonstrating its safety; do not add skill-name ignore lists. Rendering
and engine evaluation still require in-game verification.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS_PATH = ROOT / "source" / "tables" / "skills.json"
SKILLDESC_PATH = ROOT / "source" / "tables" / "skilldesc.json"
PLAYER_CLASSES = frozenset({"ama", "sor", "nec", "pal", "bar", "dru", "ass", "war"})
BARE_BLVL = re.compile(r"(?<![.A-Za-z0-9_])blvl\b")
STAT_ALIAS = re.compile(r"(?<![.\w])(?:(?:pst|ast|clc)[1-9]|len)\b")
SKILL_CALC = re.compile(r"skill\(\s*(['\"])(.*?)\1\s*\.clc([1-9])\s*\)")
SKILL_BASE = re.compile(r"skill\(\s*(['\"])(.*?)\1\s*\.blvl\s*\)")


def shared_sum_remainder(formula: str, skill: str, skills: dict) -> str:
    """Cancel only proven, unit-weight sums of skill base levels minus self.

    Both terms stay at current base levels during preview, so this expression
    represents other skills' investment. Never guard only its subtraction.
    """
    def expand(match):
        source = skills.get(match.group(2), {}).get(f"calc{match.group(3)}", "")
        terms = SKILL_BASE.sub("POINT", source)
        if re.fullmatch(r"\s*POINT(?:\s*\+\s*POINT)*\s*", terms):
            return "(" + source + ")"
        return match.group(0)

    expanded = SKILL_CALC.sub(expand, formula)
    term = r'''skill\(\s*(?:'[^']*'|"[^"]*")\s*\.blvl\s*\)'''
    # Only an additive list in parentheses is accepted, with no coefficients,
    # divisions, caps, or other operations that could change cancellation.
    sums = re.compile(r"\((?:\s*" + term + r"\s*\+)*\s*" + term
                      + r"\s*(?:-\s*blvl\s*)?\)")
    def cancel(match):
        expression = match.group(0)
        names = [m.group(2) for m in SKILL_BASE.finditer(expression)]
        if names.count(skill) == 1 and re.search(r"-\s*blvl\s*\)$", expression):
            return "other_skill_points"
        return expression

    expanded = sums.sub(cancel, expanded)
    # A referenced sum has its own parentheses before the subtraction.
    outside = re.compile(r"\((?:\s*" + term + r"\s*\+)*\s*" + term
                         + r"\s*\)\s*-\s*blvl\b")
    def cancel_outside(match):
        names = [m.group(2) for m in SKILL_BASE.finditer(match.group(0))]
        return "other_skill_points" if names.count(skill) == 1 else match.group(0)
    return outside.sub(cancel_outside, expanded)


def self_reference(skill: str, level: str) -> str:
    name = re.escape(skill)
    return rf"skill\(\s*(?:'{name}'|\"{name}\")\s*\.{level}\s*\)"


def has_preview_guard(formula: str, skill: str) -> bool:
    """Require every hard-point reference to use the standard +1 preview."""
    hard = rf"(?:{BARE_BLVL.pattern}|{self_reference(skill, 'blvl')})"
    current = self_reference(skill, 'lvl')
    corrected = (
        rf"{hard}\s*\+\s*\(\s*\(\s*lvl\s*>\s*{current}\s*\)"
        rf"\s*\?\s*1\s*:\s*0\s*\)"
    )
    remainder = re.sub(corrected, "preview_hard_points", formula)
    return not uses_hard_points(remainder, skill)


def uses_hard_points(formula: object, skill: str) -> bool:
    if not isinstance(formula, str):
        return False
    return bool(BARE_BLVL.search(formula)
                or re.search(self_reference(skill, 'blvl'), formula))


def alias_source(fields: dict, alias: str) -> tuple[str, str]:
    match = STAT_ALIAS.fullmatch(alias)
    if not match:
        return "", ""
    if alias == "len":
        field = "auralencalc"
    else:
        prefix = {"pst": "passivecalc", "ast": "aurastatcalc", "clc": "calc"}[alias[:3]]
        field = f"{prefix}{alias[3:]}"
    return field, fields.get(field, "")


def unsafe_alias_dependency(fields: dict, skill: str, alias: str,
                            seen: frozenset[str] = frozenset(),
                            skills: dict | None = None) -> tuple[str, str] | None:
    """Follow pst/ast/clc/len aliases until an unsafe formula is found."""
    if alias in seen:
        return None
    source_field, source_formula = alias_source(fields, alias)
    if not source_field or not isinstance(source_formula, str):
        return None
    inspected = shared_sum_remainder(source_formula, skill, skills or {})
    if uses_hard_points(inspected, skill):
        if not has_preview_guard(inspected, skill):
            return source_field, source_formula
    for nested_alias in STAT_ALIAS.findall(inspected):
        result = unsafe_alias_dependency(fields, skill, nested_alias, seen | {alias}, skills)
        if result:
            return result
    return None


def records(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as source:
        return json.load(source)["records"]


def audit_records(skill_records: list[dict], description_records: list[dict]) -> list[tuple[str, str, str, str]]:
    """Return every unsafe player-skill tooltip formula in the supplied tables."""
    descriptions = {
        record["fields"].get("skilldesc"): record["fields"]
        for record in description_records
    }
    findings: list[tuple[str, str, str, str]] = []
    skills = {r['fields'].get('skill'): r['fields'] for r in skill_records}

    for record in skill_records:
        fields = record["fields"]
        skill = fields.get("skill")
        description = descriptions.get(fields.get("skilldesc"))
        if not skill or not description or fields.get("charclass") not in PLAYER_CLASSES:
            continue

        for field, formula in description.items():
            if not field.startswith("desccalc") or not isinstance(formula, str):
                continue
            inspected = shared_sum_remainder(formula, skill, skills)
            if (uses_hard_points(inspected, skill)
                    and not has_preview_guard(inspected, skill)):
                findings.append((skill, field, formula, "direct hard-point reference"))

            for alias in {match.group(0) for match in STAT_ALIAS.finditer(formula)}:
                dependency = unsafe_alias_dependency(fields, skill, alias, skills=skills)
                if dependency:
                    source_field, source_formula = dependency
                    findings.append(
                        (
                            skill,
                            field,
                            formula,
                            f"{alias} aliases {source_field}={source_formula}",
                        )
                    )

    return findings


def main() -> int:
    findings = audit_records(records(SKILLS_PATH), records(SKILLDESC_PATH))

    if findings:
        print("Hard-point tooltip formulas requiring next-level preview review:")
        for skill, field, formula, reason in findings:
            print(f"- {skill}: {field} = {formula} ({reason})")
        return 1

    print("Hard-point tooltip preview audit passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
