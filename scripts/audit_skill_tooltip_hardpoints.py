#!/usr/bin/env python3
"""Flag current/next-level skill tooltip formulas that freeze hard-point values.

During a tooltip's next-level calculation, ``lvl`` is advanced but ``blvl`` is
not. A main description formula that reads its own hard-point level must add
one only while that preview is active. This audit catches unguarded bare
``blvl`` references and explicit ``skill('<self>'.blvl)`` references.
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


def records(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as source:
        return json.load(source)["records"]


def main() -> int:
    descriptions = {
        record["fields"].get("skilldesc"): record["fields"]
        for record in records(SKILLDESC_PATH)
    }
    findings: list[tuple[str, str, str]] = []

    for record in records(SKILLS_PATH):
        fields = record["fields"]
        skill = fields.get("skill")
        description = descriptions.get(fields.get("skilldesc"))
        if not skill or not description:
            continue

        self_blvl = f"skill('{skill}'.blvl)"
        preview_guard = f"lvl > skill('{skill}'.lvl)"
        for field, formula in description.items():
            if not field.startswith("desccalc") or not isinstance(formula, str):
                continue
            uses_hard_points = BARE_BLVL.search(formula) or self_blvl in formula
            if uses_hard_points and preview_guard not in formula:
                findings.append((skill, field, formula))

    if findings:
        print("Hard-point tooltip formulas missing a next-level preview guard:")
        for skill, field, formula in findings:
            print(f"- {skill}: {field} = {formula}")
        return 1

    print("Hard-point tooltip preview audit passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
