"""Create or summarize matched trials for a single Blade Sentinel endpoint.

Use one file per setup. A control and trial must use the same unit.
"""
import argparse
import csv
from math import comb, isfinite
from pathlib import Path
from statistics import median

FIELDS = ("pair", "order", "control", "trial", "notes")


def create(path, count):
    if not 1 <= count <= 1000:
        raise ValueError("Choose 1 to 1000 trials")
    with path.open("x", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for i in range(1, count + 1):
            w.writerow([i, "AB" if i % 2 else "BA", "", "", ""])


def read_pairs(path):
    pairs = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        if tuple(rows.fieldnames or ()) != FIELDS:
            raise ValueError(f"Expected {FIELDS}")
        for row in rows:
            key = row["pair"]
            if not key or key in pairs or row["order"] not in ("AB", "BA"):
                raise ValueError(f"Check pair {key} and order")
            if not row["control"] or not row["trial"]:
                raise ValueError(f"Complete both observations for pair {key}. Use zero for zero hits.")
            a, b = float(row["control"]), float(row["trial"])
            if not all(isfinite(x) and x >= 0 for x in (a, b)):
                raise ValueError(f"Invalid observations for pair {key}")
            pairs[key] = a, b
    if not pairs:
        raise ValueError("No pairs")
    return list(pairs.values())


def summary(pairs, higher):
    sign = 1 if higher else -1
    changes = [sign * (b - a) for a, b in pairs]
    wins, losses = sum(d > 0 for d in changes), sum(d < 0 for d in changes)
    n = wins + losses
    tail = sum(comb(n, i) for i in range(min(wins, losses) + 1)) / 2**n
    pct = None if any(a == 0 for a, _ in pairs) else median(
        100 * d / a for d, (a, _) in zip(changes, pairs))
    return {
        "pairs": len(pairs), "wins": wins, "ties": len(pairs) - n, "losses": losses,
        "control median": median(a for a, _ in pairs), "trial median": median(b for _, b in pairs),
        "median paired improvement": median(changes), "worst paired improvement": min(changes),
        "median paired improvement (%)": pct, "two-sided sign p (excluding ties)": min(1, 2 * tail),
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path", type=Path)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--create", type=int, metavar="PAIRS", help="New file only")
    action.add_argument("--better", choices=("higher", "lower"))
    args = cli.parse_args()
    if args.create is not None:
        create(args.path, args.create)
    else:
        for key, value in summary(read_pairs(args.path), args.better == "higher").items():
            print(key, "n/a (zero control)" if value is None else f"{value:.6g}")
