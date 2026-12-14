"""Build the complete public fixture, excluding responses from live services."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

from .gateway import GRAPH, LOOKS, PAIRS, RULE, database
from .location import ZIP_POINTS, locations, nearby_stores
from .replay import discovery, replay
from .server import PERSONAS

DATA = Path(__file__).resolve().parents[1] / "data"


def tables():
    yield (
        "looks",
        [
            {
                "rank": i,
                "look": item.code,
                "fit": item.fit,
                "trouser_fabric": item.fabric,
                "trousers": item.skus[0],
                "shirt": item.skus[1],
                "bow_tie": item.skus[2],
                "shirt_fabric": "cotton",
                "standard_hem": int(item.hem),
                "store_replay": int(item.code == "C"),
            }
            for i, item in enumerate(LOOKS, 1)
        ],
    )
    yield (
        "pairings",
        [
            {"jacket": color, "look": look, "graph_revision": GRAPH}
            for color, codes in PAIRS.items()
            for look in codes
        ],
    )
    yield (
        "profiles",
        [
            {
                "persona": key,
                "saved_jacket": p.jacket,
                "confirmed_sizes": p.confirmed_sizes,
                "standard_hem_waived": int(p.benefit),
            }
            for key, p in PERSONAS.items()
        ],
    )
    yield "briefs", discovery()
    yield "store_locations", list(locations())
    yield "zip_points", [
        {"zip_code": z, "latitude": lat, "longitude": lon}
        for z, (lat, lon) in ZIP_POINTS.items()
    ]
    from lab.discovery import FABRICS, HISTORY

    from .personalized import local_store

    yield "fibers", [{"candidate": k, "natural_pct": v} for k, v in FABRICS.items()]
    yield (
        "retained",
        [{"profile": k, "wool": v[0], "linen": v[1]} for k, v in HISTORY.items()],
    )
    yield (
        "policies",
        [{"revision": rev, "minimum_pct": pct} for rev, pct in [(1, 80), (2, 95)]],
    )
    local_ids = nearby_stores()
    db = local_store()
    try:
        yield (
            "nearby",
            [
                dict(r)
                for r in db.execute(
                    "SELECT s.store_id, s.sku, s.qty, p.cents FROM stock s JOIN price p USING(store_id,sku) ORDER BY 1,2"
                )
                if r["store_id"] in local_ids
            ],
        )
    finally:
        db.close()
    db = database()
    try:
        for table in ("stock", "price", "workshop"):
            yield (
                table,
                [
                    dict(row)
                    for row in db.execute(f"SELECT * FROM {table} ORDER BY 1,2")
                ],
            )
    finally:
        db.close()
    rows = list(replay())
    flags = ("exact_set", "time_ok", "ready")
    yield (
        "store_checks",
        [
            {
                **{k: v for k, v in row.items() if k not in flags},
                "graph_revision": GRAPH,
                "rule_revision": RULE,
            }
            for row in rows
        ],
    )
    yield (
        "decisions",
        [
            {
                **{k: row[k] for k in ("tier", "store_id", *flags)},
                "total_cents": row["apparel_cents"] + row["fee_cents"],
                "finish_minute": row["hem_start"] + 60,
            }
            for row in rows
        ],
    )


def artifacts():
    manifest = {}
    for name, rows in tables():
        file = io.StringIO(newline="")
        writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        payload = file.getvalue().encode("utf-8")
        key = name + ".csv"
        manifest[key] = {
            "rows": len(rows),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        yield key, payload
    yield "manifest.json", (json.dumps(manifest, indent=2) + "\n").encode("utf-8")


def export(out, check=False):
    if not check:
        out.mkdir(parents=True, exist_ok=True)
    for name, payload in artifacts():
        path = out / name
        if check:
            if not path.exists() or path.read_bytes() != payload:
                raise ValueError(f"Unexpected or missing data in {path}")
        else:
            path.write_bytes(payload)
        print("Verified" if check else "Generated", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DATA)
    parser.add_argument(
        "--check", action="store_true", help="Compare bytes without writing"
    )
    args = parser.parse_args()
    export(args.out, args.check)
