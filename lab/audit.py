"""Offline checks for the fixed archive. Inspect the answers manually on a new run."""

import csv
import json
import re
from pathlib import Path

from app.replay import replay, results
from lab.run import QUESTIONS
from lab.store_parity import check as check_store_parity

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / "evidence" / name).read_text())


def decision(r, inferred=False):
    """Independent Python check of the gateway and reconstructed A2 timing."""
    fitting = r["fit_free"] if inferred else 30
    hem = r["hem_free"] if inferred else 60
    return (
        min(r["trouser_qty"], r["shirt_qty"], r["bow_tie_qty"]) > 0
        and r["fit_start"] >= r["arrival"]
        and r["fit_free"] >= fitting > 0
        and r["hem_start"] >= r["fit_start"] + fitting
        and r["hem_free"] >= hem > 0
        and r["hem_start"] + hem <= r["deadline"]
        and r["apparel_cents"] + r["fee_cents"] <= r["cap_cents"]
    )


def compare_archive():
    """Check both fixtures without editing a recorded Databricks response."""
    with (
        (ROOT / "evidence/original/store_checks.csv").open() as a,
        (ROOT / "data/store_checks.csv").open() as b,
    ):
        count = 0
        for prior, now in zip(csv.DictReader(a), csv.DictReader(b), strict=True):
            assert prior.pop("graph_revision") == "style-1"
            assert now.pop("graph_revision") == "evening-1"
            prior["bow_tie_qty"] = prior.pop("belt_qty")
            assert prior == now
            count += 1
    assert count == 2400
    original = read("original/switch.json")
    current = read("discovery/switch.json")
    assert original["body"].pop("blazer") == "navy"
    assert current["body"].pop("jacket") == "burgundy"
    assert original["body"].pop("sizes") == "34x30/M/36"
    assert current["body"].pop("sizes") == "34x30/M/16"
    for recording, graph, accessory in [
        (original, "style-1", "B3-36"),
        (current, "evening-1", "BT3-16"),
    ]:
        for release in recording["releases"]:
            for quote in release["channels"].values():
                assert quote.pop("graph") == graph
                assert quote["items"].pop() == accessory
    assert original == current
    return count


def check_chats(chats, expected):
    assert len(chats) == len(expected) and {r["key"] for r in chats} == expected.keys()
    for chat in chats:
        key = chat["key"]
        arm = key[0]
        question = QUESTIONS[int(key[1]) - 1]
        assert (
            chat["prompt"]
            == f"Use only the synthetic snapshot in sample_catalog.lab_{arm}. {question} Give the counts first. In at most 70 words explain which definition you used and mention any conflict."
        )
        numbers = [
            int(n)
            for n in re.findall(
                r"\b[0-9]+\b", chat["answer"].split("|")[0].replace(",", "")
            )
        ]
        for n in expected[key]:
            numbers.remove(n)
        assert chat["statements"] and all(
            q["state"] == "SUCCEEDED" for q in chat["statements"]
        )
        if key == "a2":
            assert "assumption" in chat["answer"].lower()
        sql = " ".join(q["sql"] for q in chat["statements"]).upper()
        if arm == "b":
            assert "MEASURE(" in sql
        if arm == "c":
            assert "MEASURE(" not in sql
            assert any(
                "OUTFIT_SERVICE" in q["sql"].upper() and "SELECT" in q["sql"].upper()
                for q in chat["statements"]
            )


def audit():
    if not __debug__:
        raise RuntimeError("Run the evidence audit without Python optimization")
    observations = list(replay())
    assert (
        len({(r["store_id"], r["tier"]) for r in observations})
        == len(observations)
        == 2400
    )
    assert all(decision(r) == r["ready"] for r in observations)
    assert read("replay.json") == results()
    channels = read("channels.json")
    assert len(channels) == 12 and all(
        r["web"] == r["mobile"] == r["assistant"] for r in channels
    )
    expected = {
        "a1": [1022, 1022],
        "b1": [147, 75],
        "a2": [89, 49, 40],
        "b2": [72, 147, 75],
        "a3": [147, 75],
        "b3": [147, 75],
        "a4": [1022, 582, 147, 440, 435],
        "b4": [1022, 582, 147, 440, 435],
    }
    chats = read("genie.json")
    check_chats(chats, expected)
    comparison = read("comparison/genie.json")
    check_chats(
        comparison,
        {**expected, **{"c" + str(i): expected["b" + str(i)] for i in range(1, 5)}},
    )
    for arm in "bc":
        assert read(f"comparison/totals-{arm}.json") == [
            ["member", "582", "147"],
            ["public", "582", "75"],
        ]
    assert sum(len(c["statements"]) for c in comparison) == 55
    counts = {}
    for tier in ("public", "member"):
        rows = [r for r in observations if r["tier"] == tier]
        counts[tier] = [sum(decision(r, flag) for r in rows) for flag in (True, False)]
    assert counts == {"public": [49, 75], "member": [89, 147]}
    return {
        "observations": len(observations),
        "matched_original_inputs": compare_archive(),
        "matched_databricks_decisions": check_store_parity(),
        "channel_cases": len(channels),
        "comparison_chats": len(comparison),
        "comparison_statements": sum(len(c["statements"]) for c in comparison),
        "chats": len(chats),
        "statements": sum(len(r["statements"]) for r in chats),
        "inferred_vs_defined": counts,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
