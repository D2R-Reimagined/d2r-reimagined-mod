"""Reproduce the #1413 table analysis. No game writes or runtime estimates of DPS."""
import argparse
import csv
import json
import re
import subprocess
from collections import Counter
from fractions import Fraction
from math import ceil
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "source" / "tables"
BUILT = ROOT / ".studio/builds/current/output/Reimagined.mpq/data/global/excel"
ROWS = {
    "skills": ("skill", "Blade Sentinel"),
    "missiles": ("Missile", "blade creeper"),
    "monstats": ("Id", "bladecreeper"),
    "skilldesc": ("skilldesc", "blade sentinel"),
}


def table(name):
    with (SOURCE / (name + ".json")).open(encoding="utf-8-sig") as f:
        return [r["fields"] for r in json.load(f)["records"]]


def single(rows, field, value):
    row, = [r for r in rows if r.get(field) == value]
    return row


def tsv(data):
    return csv.DictReader(data.decode("utf-8-sig", errors="replace").splitlines(), delimiter="\t")


def compare(name, row, data, label):
    old = single(tsv(data), *ROWS[name])
    keys = {k for k in row.keys() | old.keys() if k and not k.startswith("*")}
    diff = {k: (old.get(k, ""), row.get(k, "")) for k in keys
            if old.get(k, "") != row.get(k, "")}
    expected = {}
    if label == "3.1.1" and name == "skills":
        expected = {"maxlvl": ("25", "20"),
                    "passivestat13": ("", "passive_dmg_pierce"),
                    "passivecalc13": ("", "stat('passive_dmg_pierce'.accr)")}
    if diff != expected:
        raise ValueError(f"{label} {name} changed (prior, source): {diff}")


def mean_flat(skill, level, elemental=False):
    # The first rank uses the base. Subsequent ranks use five marginal bands.
    def damage(side):
        total = int(skill["E" + side if elemental else side + "Dam"])
        key = f"E{side}Lev" if elemental else f"{side}LevDam"
        for rank in range(2, level + 1):
            band = 1 + sum(rank > end for end in (8, 16, 22, 28))
            total += int(skill[key + str(band)])
        return total
    return (damage("Min") + damage("Max")) / 2 * 2 ** (int(skill["HitShift"]) - 8)


def mana(skill, level):
    base = int(skill["mana"]) + (level - 1) * int(skill["lvlmana"])
    return max(int(skill["minmana"]), base * 2 ** (int(skill["manashift"]) - 8))


def contact(skill, level, synergy_points, weapon):
    return (mean_flat(skill, level) * (1 + synergy_points * int(skill["Param8"]) / 100)
            + weapon * int(skill["SrcDam"]) / 128)


def resistance_pools(monsters):
    by_id = {r["Id"]: int(r.get("ResDm(H)", 0)) for r in monsters if r.get("Id")}
    for label, select in [
        ("Campaign", lambda r: r.get("Id", "").isdigit() and 1 <= int(r["Id"]) <= 132),
        ("RMAP", lambda r: r.get("Name", "").startswith("RMAP")),
    ]:
        ids = {v for r in table("levels") if select(r) for k, v in r.items()
               if re.fullmatch(r"nmon\d+", k, re.I) and v}
        pool = [by_id[i] for i in sorted(ids)]
        print(label, len(pool), "median", median(pool), ">=50", sum(r >= 50 for r in pool),
              "distribution", dict(sorted(Counter(pool).items())))
        yield label, pool


def crossings(one_way, speed, delay, window=75):
    """Point at the midpoint. Round each absolute crossing up to a simulation tick."""
    leg = Fraction(one_way * 15, speed)
    eligible = []
    t = leg / 2
    while ceil(t) < window:
        frame = ceil(t)
        if not eligible or frame - eligible[-1] >= delay:
            eligible.append(frame)
        t += leg
    return eligible


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-build", action="store_true", help="Check both built ladder banks")
    parser.add_argument("--release", action="store_true", help="Compare historical tags through 3.1.1")
    parser.add_argument("--stock", type=Path, help="Optional stock global/excel directory")
    args = parser.parse_args()
    tables = {k: table(k) for k in ROWS}
    rows = {k: single(tables[k], *key) for k, key in ROWS.items()}
    sentinel = rows["skills"]
    fury = single(tables["skills"], "skill", "Blade Fury")
    desc = rows["skilldesc"]
    delay = int(rows["missiles"]["NextDelay"])
    if args.verify_build:
        meta = json.loads((ROOT / ".studio/builds/current/build.json").read_text(encoding="utf-8-sig"))
        if meta["Profile"] != "ladder":
            raise ValueError("Build the ladder profile first")
    for name, row in rows.items():
        if args.release:
            data = subprocess.check_output(["git", "show", f"3.1.1:data/global/excel/{name}.txt"], cwd=ROOT)
            compare(name, row, data, "3.1.1")
        if args.verify_build:
            for bank in (BUILT, BUILT / "base"):
                compare(name, row, (bank / (name + ".txt")).read_bytes(), bank)
    print("Checked Sentinel rows:", "source", "3.1.1" if args.release else "",
          "both ladder banks" if args.verify_build else "")
    if args.release:
        for tag in ("v1.21.1", "v.2.0.0", "v2.1.0", "3.1.1"):
            for name, keys in [("monstats", ["Velocity", "Run"]), ("missiles", ["NextDelay"]),
                               ("skills", ["SrcDam", "MinLevDam5", "MaxLevDam5"])]:
                if tag == "v1.21.1" and name == "skills":
                    continue
                data = subprocess.check_output(
                    ["git", "show", f"{tag}:data/global/excel/{name}.txt"], cwd=ROOT)
                prior = single(tsv(data), *ROWS[name])
                print(tag, {k: prior[k] for k in keys})
    if args.stock:
        for name, keys in [("skills", ["SrcDam", "localdelay", "maxlvl", "mana", "manashift"]),
                           ("missiles", ["NextDelay"]), ("monstats", ["Velocity", "Run", "flying"])]:
            old = single(tsv((args.stock / (name + ".txt")).read_bytes()), *ROWS[name])
            print(name, "stock -> mod", {k: (old.get(k), rows[name].get(k)) for k in keys})
            if name == "skills":
                print("Stock flat ranks 20/25/40", [mean_flat(old, n) for n in (20, 25, 40)])
    print("Delay fields", sentinel.get("delay"), sentinel.get("localdelay"),
          "tooltip", desc["dsc2calca2"], "/", desc["dsc2calcb2"])
    print("Rank | Sentinel flat | Fury flat | duration (s) | Sentinel mana | Fury mana | Fury primaries")
    for n in (1, 8, 16, 20, 25, 28, 29, 40, 50):
        duration = int(sentinel["Param1"]) + (n - 1) * int(sentinel["Param2"])
        count = max((int(fury["Param1"]) + (n - 1) * int(fury["Param2"])) // int(fury["Param4"]),
                    int(fury["Param5"]))
        print(n, mean_flat(sentinel, n), mean_flat(fury, n), duration / 25,
              mana(sentinel, n), mana(fury, n), count)
    pools = dict(resistance_pools(tables["monstats"]))
    weapons = table("weapons")
    def weapon(code, ed=0, low=0, high=0):
        w = single(weapons, "code", code)
        return (int(w["mindam"]) * (100 + ed) // 100 + low
                + int(w["maxdam"]) * (100 + ed) // 100 + high) / 2
    unique = single(table("uniqueitems"), "index", "Full Suffering")
    rolls = [weapon(unique["code"], *(int(unique[roll + str(j)]) for j in (1, 2, 3)))
             for roll in ("min", "max")]
    print("Full Suffering mean weapon endpoints", rolls)
    print("S/F/Shield hard | bonus | weapon | S | F | S:F | Fury damage bought by 1/2/4 hits in Sentinel hits")
    for s, f, sh, bonus, w in [(1, 0, 0, 0, weapon("ktr")), (10, 1, 0, 0, weapon("btl")),
                                (1, 10, 0, 0, weapon("btl")), (15, 15, 5, 0, weapon("9cs")),
                                (20, 20, 20, 0, weapon("7lw")), (20, 20, 20, 15, rolls[0]),
                                (20, 20, 20, 15, rolls[1])]:
        a = contact(sentinel, s + bonus, f + sh, w)
        b = contact(fury, f + bonus, s + sh, w) if f else 0
        print((s, f, sh), bonus, w, a, b, round(a / b, 3) if b else "-",
              [round(k * b / a, 3) for k in (1, 2, 4)] if b else "-")
        if bonus and w == rolls[1]:
            for label, pool in pools.items():
                for pierce in (0, 20, 25):
                    wins = sum(a * (100 - r) >= b * (100 - r + pierce) for r in pool)
                    print(label, "S no pierce vs Fury", pierce, "one-hit wins/ties", wins, "/", len(pool))
    lightning = single(tables["skills"], "skill", "Lightning Sentry")
    rank = int(lightning["maxlvl"])
    shots = int(lightning["Param1"]) + rank // int(lightning["Param6"])
    bolt = mean_flat(lightning, rank, elemental=True) * (1 + 2 * int(lightning["Param8"]) / 100)
    blade = contact(sentinel, int(sentinel["maxlvl"]), int(fury["maxlvl"]), weapon("7lw"))
    print(f"Hybrid: blade, bolt, shots, successful blade hits needed for 5/{shots} bolt hits",
          blade, bolt, shots, [ceil(k * bolt / blade) for k in (5, shots)])
    print("75-frame window. Baseline one-way frames | eligible contact frames by speed")
    for gap in (delay, delay + 1):
        print("Minimum spacing", gap)
        for leg in (12, 15, 16, 18, 20, 24, 30, 36):
            print(leg, {speed: crossings(leg, speed, gap) for speed in (15, 16, 18)})
        for window in (25, 50, 75):
            for speed in (16, 18):
                counts = Counter()
                for leg in range(8, 41):
                    base = len(crossings(leg, 15, gap, window))
                    trial = len(crossings(leg, speed, gap, window))
                    counts["more" if trial > base else "less" if trial < base else "same"] += 1
                print("frames", window, "speed", speed, dict(counts))


if __name__ == "__main__":
    main()
