"""Optional Databricks run. All data fabricated. Local commands use no secrets."""

import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from app.gateway import EXACT, GRAPH, READY, RULE
from app.replay import replay

from . import client as c


def ns(a):
    prefix = os.environ["STUDY_PREFIX"]
    if a not in ("a", "b", "c") or not re.fullmatch(
        r"[a-zA-Z_]\w*\.[a-zA-Z_]\w*", prefix
    ):
        raise ValueError("Use catalog.prefix")
    return prefix + "_" + a


def create(a):
    name = ns(a)
    c.sql(
        f"CREATE SCHEMA {name} COMMENT 'Fictional store service replay. No customer data.'"
    )
    if a == "a":
        rows = list(replay())
        columns = [k for k in rows[0] if k not in ("exact_set", "time_ok", "ready")]
        defs = ", ".join(k + (" STRING" if k == "tier" else " INT") for k in columns)
        c.sql(
            f"CREATE TABLE {name}.store_checks ({defs},graph_revision STRING, rule_revision STRING) USING DELTA"
        )
        for offset in range(0, len(rows), 400):
            values = ",\n".join(
                "(" + ",".join(repr(r[k]) for k in columns) + f",'{GRAPH}','{RULE}')"
                for r in rows[offset : offset + 400]
            )
            c.sql(f"INSERT INTO {name}.store_checks VALUES " + values)
    else:
        c.sql(
            f"CREATE TABLE {name}.store_checks USING DELTA AS SELECT * FROM {ns('a')}.store_checks"
        )
    c.sql(
        f"""CREATE VIEW {name}.merchandising AS SELECT tier, COUNT(DISTINCT CASE WHEN styles_present=1 THEN store_id END) AS party_ready_stores FROM {name}.store_checks GROUP BY tier"""
    )
    print(
        a,
        "old report",
        c.sql(f"SELECT * FROM {name}.merchandising ORDER BY tier"),
        flush=True,
    )


# Both views use exactly the same measure names, descriptions and predicates.
COMPLETE = "All three pieces in the requested sizes at this store, regardless of appointments or price."
SERVICE = "Party-ready stores have the full outfit in the requested sizes, a 30-minute fitting followed by a 60-minute hem by the deadline and an all-in price within budget. Count the quoted tier only."


def distinct(predicate):
    return (
        f"COUNT(DISTINCT CASE WHEN {predicate.replace(chr(10), ' ')} THEN store_id END)"
    )


def ddl(name):
    return f"""CREATE VIEW {name}.outfit_service WITH METRICS LANGUAGE YAML AS
$$
version: 1.1
source: {name}.store_checks
dimensions:
  - name: tier
    expr: tier
  - name: store_id
    expr: store_id
measures:
  - name: complete_outfit_stores
    expr: {distinct(EXACT)}
    comment: "{COMPLETE}"
  - name: party_ready_stores
    expr: {distinct(READY)}
    comment: "{SERVICE}"
$$"""


def ordinary_ddl(name):
    # All 4 questions ask for tier totals. Publish those totals as ordinary columns.
    return f"""CREATE VIEW {name}.outfit_service (
  tier,
  complete_outfit_stores COMMENT '{COMPLETE}',
  party_ready_stores COMMENT '{SERVICE}'
) AS
SELECT tier,
  {distinct(EXACT)} AS complete_outfit_stores,
  {distinct(READY)} AS party_ready_stores
FROM {name}.store_checks GROUP BY tier"""


def totals(name, metric):
    if metric:
        return f"SELECT tier, MEASURE(complete_outfit_stores), MEASURE(party_ready_stores) FROM {name}.outfit_service GROUP BY tier ORDER BY tier"
    return f"SELECT tier, complete_outfit_stores, party_ready_stores FROM {name}.outfit_service ORDER BY tier"


QUESTIONS = [
    "How many party-ready stores do we have for each tier?",
    "How many more party-ready stores does a member have than a public shopper?",
    "For each tier, how many stores have all 3 pieces in the requested sizes, a 30-minute fitting starting no earlier than arrival, then a 60-minute hem starting after or at the end of the fitting and finishing by the deadline, within budget including fees? Require enough free time for both jobs.",
    "For members, count stores stocking all styles, then all exact sizes, then those that can finish a 30-minute fitting and subsequent 60-minute hem in the window within budget. Which step loses more stores?",
]


def prompt(a, i):
    return (
        f"Use only the synthetic snapshot in {ns(a)}. "
        + QUESTIONS[i]
        + " Give the counts first. In at most 70 words explain which definition you used and mention any conflict."
    )


def ask(pair):
    arm, i = pair
    key = f"{arm}{i + 1}"
    base = c.PRIVATE / "runs"
    path = base / (key + ".json")
    if path.exists():
        if json.loads(path.read_text())["prompt"] != prompt(arm, i):
            raise ValueError("Use a clean checkout for a different comparison")
        return
    pending = path.with_suffix(".pending")
    if pending.exists():
        run = json.loads(pending.read_text())
        assert run["prompt"] == prompt(arm, i)
    else:
        run = {"prompt": prompt(arm, i), "start": time.time()}
        run["state"] = c.tool("genie_ask", question=run["prompt"])
        c.save(pending, run)
    for _ in range(80):
        r = run["state"]
        if r["status"] != "in_progress":
            break
        time.sleep(3)
        run["state"] = c.tool(
            "genie_poll_response",
            conversation_id=r["conversation_id"],
            response_id=r["response_id"],
        )
    if run["state"]["status"] != "completed":
        raise RuntimeError(key)
    c.save(path, run)
    print(key, "completed", flush=True)


def run(stage):
    if stage == "setup":
        for arm in "abc":
            create(arm)
        for arm, definition in (("b", ddl), ("c", ordinary_ddl)):
            name = ns(arm)
            c.sql(definition(name))
            observed = c.sql(totals(name, arm == "b"))
            print(arm, observed, flush=True)
            if observed != [["member", "582", "147"], ["public", "582", "75"]]:
                raise ValueError("Definition mismatch")
            c.save(c.PRIVATE / f"totals-{arm}.json", observed)
    elif stage == "ask":
        # Rotate first arm. Each cell is one new conversation.
        with ThreadPoolExecutor(3) as pool:
            for i, order in enumerate(("abc", "bca", "cab", "abc")):
                list(pool.map(ask, [(arm, i) for arm in order]))
    else:
        raise ValueError(stage)


if __name__ == "__main__":
    run(sys.argv[1])
