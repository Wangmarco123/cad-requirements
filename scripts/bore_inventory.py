"""Compare independently measured, datum-aligned bore segments (millimetres)."""
import argparse
import json
import math
from pathlib import Path

FIELDS = ("u", "v", "diameter", "start", "end")


def validate(row):
    if row["axis"] not in ("X", "Y", "Z"):
        raise ValueError("axis")
    if not all(type(row[k]) in (int, float) and math.isfinite(row[k]) for k in FIELDS):
        raise ValueError("non-finite or non-numeric geometry")
    if row["diameter"] <= 0 or row["start"] >= row["end"]:
        raise ValueError("invalid diameter or extent")


def compare(expected, measured, tolerance):
    if not expected or not measured or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("empty inventory or invalid tolerance")
    for row in [*expected, *measured]:
        validate(row)
    unused = set(range(len(measured)))
    errors = []
    for row in expected:
        candidates = [i for i, actual in enumerate(measured)
                      if actual["axis"] == row["axis"] and
                      all(abs(actual[k] - row[k]) <= tolerance for k in FIELDS)]
        if len(candidates) != 1 or candidates[0] not in unused:
            errors.append({"unmatched_or_ambiguous": row})
        else:
            unused.remove(candidates[0])
    return errors + [{"unassigned": measured[i]} for i in sorted(unused)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    doc = json.loads(parser.parse_args().inventory.read_text(encoding="utf-8-sig"))
    issues = compare(doc["expected"], doc["measured"], doc["tolerance"])
    print(json.dumps(issues, ensure_ascii=False, indent=2))
    raise SystemExit(bool(issues))
