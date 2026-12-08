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
PLAYER_CLASSES = frozenset({"ama", "sor", "nec", "pal", "bar", "dru", "ass", "war"})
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


def uses_hard_points(formula: object, skill: str) -> bool:
    if not isinstance(formula, str):
        return False
    return bool(BARE_BLVL.search(formula) or f"skill('{skill}'.blvl)" in formula)


def alias_source(fields: dict, alias: str) -> tuple[str, str]:
    match = STAT_ALIAS.fullmatch(alias)
    if not match:
        return "", ""
    prefix = "passivecalc" if match.group(1) == "pst" else "aurastatcalc"
    field = f"{prefix}{match.group(2)}"
    return field, fields.get(field, "")


def unsafe_alias_dependency(fields: dict, skill: str, alias: str,
                            seen: frozenset[str] = frozenset()) -> tuple[str, str] | None:
    """Follow pst/ast aliases until a hard-point formula or terminal is found."""
    if alias in seen:
        return None
    source_field, source_formula = alias_source(fields, alias)
    if not source_field or not isinstance(source_formula, str):
        return None
    if uses_hard_points(source_formula, skill):
        if has_preview_guard(source_formula, skill):
            return None
        return source_field, source_formula
    for nested in STAT_ALIAS.findall(source_formula):
        nested_alias = "".join(nested)
        result = unsafe_alias_dependency(fields, skill, nested_alias, seen | {alias})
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

    for record in skill_records:
        fields = record["fields"]
        skill = fields.get("skill")
        description = descriptions.get(fields.get("skilldesc"))
        if not skill or not description or fields.get("charclass") not in PLAYER_CLASSES:
            continue

        for field, formula in description.items():
            if not field.startswith("desccalc") or not isinstance(formula, str):
                continue
            if (uses_hard_points(formula, skill)
                    and not has_preview_guard(formula, skill)):
                findings.append((skill, field, formula, "direct hard-point reference"))

            for alias in {match.group(0) for match in STAT_ALIAS.finditer(formula)}:
                dependency = unsafe_alias_dependency(fields, skill, alias)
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
        print("Hard-point tooltip formulas missing a next-level preview guard:")
        for skill, field, formula, reason in findings:
            print(f"- {skill}: {field} = {formula} ({reason})")
        return 1

    print("Hard-point tooltip preview audit passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
