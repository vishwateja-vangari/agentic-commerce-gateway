"""Compare the archived Databricks store metric with fresh gateway decisions."""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

from app.replay import replay

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/comparison/store-ready.csv"
FIELDS = ("store_id", "tier", "ready")


def compare(rows, decisions):
    expected = {(str(r["store_id"]), r["tier"]): int(r["ready"]) for r in decisions}
    seen = set()
    for store, tier, ready in rows:
        key = (store, tier)
        if key in seen or key not in expected or ready not in ("0", "1"):
            raise ValueError("Duplicate or invalid store result")
        if expected[key] != int(ready):
            raise ValueError(f"Different decision for store {store}, tier {tier}")
        seen.add(key)
    if len(seen) != 2400 or seen != set(expected):
        raise ValueError("Incomplete store results")
    return len(seen)


def check():
    with ARCHIVE.open(newline="") as source:
        rows = csv.reader(source)
        if next(rows) != list(FIELDS):
            raise ValueError("Unexpected columns")
        return compare(rows, replay())


def export(path):
    """Allow only the three synthetic result fields from a saved SQL statement."""
    run = json.loads(path.read_text())
    result = run["response"]
    manifest = result["manifest"]
    sql = " ".join(run["sql"].strip().rstrip(";").split())
    if not re.fullmatch(
        r"SELECT store_id, tier, MEASURE\(party_ready_stores\) AS ready FROM "
        r"[\w.]+\.outfit_service GROUP BY store_id, tier ORDER BY store_id, tier",
        sql,
        re.IGNORECASE,
    ):
        raise ValueError("Expected the per-store metric query")
    if (
        result["status"]["state"] != "SUCCEEDED"
        or manifest["truncated"]
        or [c["name"] for c in manifest["schema"]["columns"]] != list(FIELDS)
    ):
        raise ValueError("Unexpected SQL result")
    rows = result["result"]["data_array"]
    compare(rows, replay())
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--export",
        type=Path,
        help="Read a private lab statement and write verified CSV to stdout",
    )
    args = parser.parse_args()
    if args.export:
        export(args.export)
    else:
        print(
            f"{check():,} Databricks decisions matched the local gateway by store and tier."
        )
