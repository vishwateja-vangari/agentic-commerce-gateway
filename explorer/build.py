"""Build the offline explorer and its embeddable figure from repository data."""

import argparse
import csv
import json
from itertools import product
from pathlib import Path

from app.location import nearby_stores

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE = HERE / "src"
PAGE = HERE / "index.html"
PROFILES = ("member", "linen")
REVISIONS = ("1", "2")
LOOKS = ("C", "E")
STORES = ("1", "2", "3")
TIERS = ("member", "public")


def subset(file, keys, selections, columns):
    """Only embed the numeric fields used on screen. Require one row per key."""
    expected = set(product(*selections))
    result = {}
    with (ROOT / file).open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            key = tuple(row[k] for k in keys)
            if key not in expected:
                continue
            if key in result:
                raise ValueError(f"Duplicate {key} in {file}")
            result[key] = {column: int(row[column]) for column in columns}
    if missing := expected.difference(result):
        raise ValueError(f"Missing {sorted(missing)} in {file}")
    return {"".join(k): v for k, v in sorted(result.items())}


def fixture():
    scores = subset(
        "evidence/discovery/metric.csv",
        ("shopper", "revision", "candidate"),
        (PROFILES, REVISIONS, LOOKS),
        ("eligible", "score"),
    )
    policies = subset(
        "data/policies.csv", ("revision",), (REVISIONS,), ("minimum_pct",)
    )
    fibers = subset("data/fibers.csv", ("candidate",), (LOOKS,), ("natural_pct",))
    history = subset("data/retained.csv", ("profile",), (PROFILES,), ("wool", "linen"))
    # A mismatch here calls for refreshing the evidence, not simulating new results.
    for shopper, rev, look in product(PROFILES, REVISIONS, LOOKS):
        row = scores[shopper + rev + look]
        eligible = fibers[look]["natural_pct"] >= policies[rev]["minimum_pct"]
        fabric = {"C": "wool", "E": "linen"}[look]
        if row["eligible"] != eligible or row["score"] != history[shopper][fabric]:
            raise ValueError(
                f"Recorded measures disagree with {shopper}, {rev}, {look}"
            )

    keys = ("tier", "store_id")
    selections = (TIERS, STORES)
    checks = subset(
        "data/store_checks.csv",
        keys,
        selections,
        (
            "apparel_cents",
            "fee_cents",
            "cap_cents",
            "fit_start",
            "hem_start",
            "deadline",
        ),
    )
    decisions = subset(
        "data/decisions.csv",
        keys,
        selections,
        ("exact_set", "time_ok", "ready", "total_cents", "finish_minute"),
    )
    nearby = nearby_stores("60601", 5)
    if set(map(str, nearby)) != set(STORES):
        raise ValueError("Store selection changed for ZIP 60601 within 5 miles")
    return {
        "scores": {k: [v["eligible"], v["score"]] for k, v in scores.items()},
        "policy": {k: v["minimum_pct"] for k, v in policies.items()},
        "fiber": {k: v["natural_pct"] for k, v in fibers.items()},
        "distances": {str(k): round(d, 1) for k, d in nearby.items()},
        "checks": checks,
        "decisions": decisions,
    }


def source(name):
    return (SOURCE / name).read_text(encoding="utf-8").strip()


def figure():
    payload = json.dumps(fixture(), sort_keys=True, separators=(",", ":"))
    return (
        source("figure.html")
        .replace("/* STYLES */", source("style.css"))
        .replace("<!-- DATA -->", payload.replace("<", r"\u003c"))
        .replace("/* SCRIPT */", source("explorer.js"))
    )


def page():
    return source("page.html").replace("<!-- EXPLORER -->", figure()) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check", action="store_true", help="Verify the tracked page without writing"
    )
    mode.add_argument(
        "--fragment", action="store_true", help="Print the self-contained blog figure"
    )
    args = parser.parse_args()
    if args.fragment:
        print(figure())
        return
    content = page().encode("utf-8")
    if args.check:
        if not PAGE.is_file() or PAGE.read_bytes() != content:
            raise SystemExit("Explorer is out of date. Run python3 -m explorer.build")
        print("Verified explorer/index.html")
    else:
        PAGE.write_bytes(content)
        print("Built explorer/index.html")


if __name__ == "__main__":
    main()
