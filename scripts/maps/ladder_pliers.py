"""Rune and Jewel Pliers in maps, for the ladder build only.

On the ladder profile (compatibility/ladder) vendors do not sell pliers; they are rare
drops. Outside maps the odds are hand-written in compatibility/ladder/studio-overrides.
Map monsters have their own treasure classes, so their odds are written here:

  - Item quantity: the entries sit in "RMap T<tier> Loot", the class d2rl-maps.dll rolls
    again for IIQ, so more IIQ means proportionally more chances with no plugin change.
  - Item rarity: IIR is magic find. It only picks an item's quality, and pliers have none,
    so a table cannot see it. The odds follow the tier's base IIR instead, with the
    diminishing returns the game gives unique items. IIR from affixes and relics does
    not count.

Every other weight in the class is multiplied by the same factor, which leaves the rest of
the loot as it was (within 1 in 10,000). The rules depend on generated rows, so they are
rewritten after every generator run: change them here, not in Studio.
"""
from __future__ import annotations

import json
from pathlib import Path

import maps_config as cfg

PROFILE = Path("compatibility") / "ladder"
FOLDER = "maps-ladder"
GENERATOR = "scripts/maps/generate_maps.py"
REASON = "Ladder profile: Rune and Jewel Pliers as rare map drops"
BANKS = ("global/excel/treasureclassex.txt", "global/excel/base/treasureclassex.txt")
PLIERS = ("jwp", "rup")

# One in this many loot rolls, for each type, before the tier's IIR.
BASE_ODDS = 40_000
UNIQUE_MF_FACTOR = 250  # the game's diminishing returns: mf * 250 / (mf + 250)


def odds(tier: int) -> float:
    """One in how many "RMap T<tier> Loot" rolls drops each type."""
    mf = tier * cfg.MAP_MF_PER_TIER
    return BASE_ODDS / (1 + mf * UNIQUE_MF_FACTOR / (mf + UNIQUE_MF_FACTOR) / 100)


def rules(project, bank: str) -> list[dict]:
    header, _ = project.read_table(bank)
    key = header.index("Treasure Class")
    records = {row[key]: (source_id, row) for source_id, row in project.read_records(bank)}
    out = []
    for spec in cfg.TIERS:
        source_id, row = records[f"RMap T{spec['tier']} Loot"]
        cells = dict(zip(header, row))
        used = [i for i in range(1, 11) if cells[f"Item{i}"]]
        weights = {c: int(cells[c] or 0) for c in ["NoDrop"] + [f"Prob{i}" for i in used]}
        scale = round(odds(spec["tier"]) / sum(weights.values()))
        values = {c: str(w * scale) for c, w in weights.items() if w}
        for i, code in enumerate(PLIERS, max(used) + 1):
            values.update({f"Item{i}": code, f"Prob{i}": "1"})
        out.append({"table": project.table_name(bank), "record": source_id, "reason": REASON,
                    "changes": {c: {"expect": cells[c], "value": v} for c, v in values.items()}})
    return out


def write(project, repo: Path, dumps, check: bool = False) -> list[Path]:
    """Write one rule set per bank and list them in the profile; return what is (or would be) changed."""
    profile_dir = repo / PROFILE
    wanted = {f"{FOLDER}/{project.table_name(bank)}.json":
              dumps({"generator": GENERATOR, "rules": rules(project, bank)}) for bank in BANKS}
    profile_path = profile_dir / "profile.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8-sig"))
    listed = [x for x in profile["tableOverrides"] if not x.startswith(FOLDER + "/")] + sorted(wanted)
    texts = {profile_dir / name: text for name, text in wanted.items()}
    if profile["tableOverrides"] != listed:
        texts[profile_path] = dumps({**profile, "tableOverrides": listed})
    changed = []
    for path, text in texts.items():
        if not path.exists() or path.read_bytes().decode("utf-8").replace("\r\n", "\n") != text:
            changed.append(path)
            if not check:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(text.encode("utf-8"))
    return changed
