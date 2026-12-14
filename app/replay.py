"""Offline store replay. One fixed brief per local market and tier."""

from .gateway import database, facts


def replay():
    db = database()
    try:
        for tier in ("public", "member"):
            # Stay below the historical 999 bound parameter limit.
            for i in range(1, 1201, 400):
                for row in facts(db, tier, range(i, i + 400)):
                    yield dict(tier=tier, **row)
    finally:
        db.close()


# Author-labelled rule checks for the same catalog. A dash means abstention is required.
BRIEFS = [
    ("burgundy", "relaxed", "natural", "CE"),
    ("burgundy", "slim", "any", "AD"),
    ("burgundy", "slim", "natural", "D"),
    ("burgundy", "relaxed", "linen", "E"),
    ("tan", "relaxed", "natural", "B"),
    ("tan", "slim", "any", "D"),
    ("tan", "relaxed", "linen", "-"),
    ("black", "slim", "any", "AD"),
    ("black", "relaxed", "wool", "B"),
    ("black", "slim", "linen", "-"),
]


def discovery():
    from .gateway import discover

    outcomes = []
    for jacket, fit, fabric, acceptable in BRIEFS:
        row = {"jacket": jacket, "fit": fit, "fabric": fabric, "acceptable": acceptable}
        for mode in ("generic", "preferences", "personal"):
            look = discover(jacket, fit, fabric, mode)
            row[mode] = look.code if look else "-"
        outcomes.append(row)
    return outcomes


def results():
    from .what_if import compare

    briefs = discovery()
    rows = [r for r in replay() if r["tier"] == "member"]
    exact = [r for r in rows if r["exact_set"]]
    fitted = [
        r for r in exact if r["fit_start"] >= r["arrival"] and r["fit_free"] >= 30
    ]
    independent = [
        r
        for r in fitted
        if r["hem_free"] >= 60 and r["hem_start"] + 60 <= r["deadline"]
    ]
    return {
        "briefs": briefs,
        "correct": {
            m: sum(r[m] in r["acceptable"] for r in briefs)
            for m in ("generic", "preferences", "personal")
        },
        "each_sku": [
            sum(r[k] for r in rows) for k in ("trouser_qty", "shirt_qty", "bow_tie_qty")
        ],
        "all_styles": sum(r["styles_present"] for r in rows),
        "exact": len(exact),
        "fitting": len(fitted),
        "independent": len(independent),
        "ordered": sum(r["ready"] for r in independent),
        "scenarios": compare(),
    }


if __name__ == "__main__":
    import json

    print(json.dumps(results(), indent=2))
