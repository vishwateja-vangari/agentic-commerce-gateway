"""Publish immutable ranking inputs from a governed definition and a plain SQL control."""

import os
import re
import time
from pathlib import Path

from . import client as c

RUN = Path(".local/discovery")
# Natural percentage of the trouser fabric. All shirts are cotton. Bow tie excluded.
FABRICS = {
    "A": 60,
    "B": 100,
    "C": 90,
    "D": 100,
    "E": 100,
    "cotton": 97,
    "below": 79,
    "at80": 80,
    "below95": 94,
    "at95": 95,
}
# Retained orders by fabric family. These are synthetic, not live profile data.
HISTORY = {"guest": (0, 0), "standard": (0, 0), "member": (3, 1), "linen": (1, 3)}


def namespace():
    name = os.environ["DISCOVERY_SCHEMA"]
    if not re.fullmatch(r"[A-Za-z_]\w*\.[A-Za-z_]\w*", name):
        raise ValueError("Expected catalog.schema")
    return name


def ddl(n):
    return f"""CREATE VIEW {n}.style_features WITH METRICS LANGUAGE YAML AS
$$
version: 1.1
source: {n}.style_inputs
dimensions:
  - name: shopper
    expr: profile_key
  - name: candidate
    expr: look_id
  - name: revision
    expr: policy_id
measures:
  - name: natural_eligible
    expr: MIN(CASE WHEN natural_pct >= minimum_pct THEN 1 ELSE 0 END)
    comment: "A trouser candidate passes the active natural-fiber minimum, inclusive. Evaluate at the candidate grain."
  - name: affinity
    expr: MAX(kept_orders)
    comment: "Retained purchases in this trouser fabric family. Used for ordering eligible looks only."
$$"""


def selection(n, arm):
    if arm == "metric":
        return f"""SELECT shopper, candidate, revision, MEASURE(natural_eligible) AS eligible, MEASURE(affinity) AS score
FROM {n}.style_features GROUP BY shopper,candidate,revision"""
    if arm != "sql":
        raise ValueError(arm)
    return f"""SELECT profile_key AS shopper,look_id AS candidate,policy_id AS revision,
 MIN(CASE WHEN natural_pct>=minimum_pct THEN 1 ELSE 0 END) AS eligible, MAX(kept_orders) AS score
FROM {n}.style_inputs GROUP BY profile_key,look_id,policy_id"""


def setup():
    n = namespace()
    c.sql(
        f"CREATE SCHEMA {n} COMMENT 'Synthetic fabric discovery and service experiment'"
    )
    fabrics = ",".join(f"('{k}',{v})" for k, v in FABRICS.items())
    profiles = ",".join(f"('{k}',{w},{l})" for k, (w, l) in HISTORY.items())
    c.sql(
        f"CREATE TABLE {n}.fiber AS SELECT * FROM VALUES {fabrics} AS t(look_id,natural_pct)"
    )
    c.sql(
        f"CREATE TABLE {n}.retained AS SELECT * FROM VALUES {profiles} AS t(profile_key,wool,linen)"
    )
    c.sql(
        f"CREATE TABLE {n}.policy (policy_id INT NOT NULL,minimum_pct INT NOT NULL) USING DELTA"
    )
    c.sql(f"""CREATE VIEW {n}.style_inputs AS SELECT profile_key, look_id, natural_pct,
      CASE WHEN look_id IN ('B','C','D') THEN wool WHEN look_id='E' THEN linen ELSE 0 END AS kept_orders,
      policy_id,minimum_pct FROM {n}.fiber CROSS JOIN {n}.retained
      CROSS JOIN (SELECT * FROM {n}.policy ORDER BY policy_id DESC LIMIT 1)""")
    c.sql(ddl(n))
    c.sql(f"""CREATE TABLE {n}.features (feature_id STRING NOT NULL PRIMARY KEY, shopper STRING, candidate STRING, revision INT, eligible INT, score INT)
      USING DELTA TBLPROPERTIES ('delta.enableChangeDataFeed'='true')""")


def release(rev):
    started = time.time()
    n = namespace()
    pct = {1: 80, 2: 95}[rev]
    if c.sql(f"SELECT count(*) FROM {n}.policy WHERE policy_id>={rev}") != [["0"]]:
        raise ValueError("Use a fresh revision")
    t = time.perf_counter()
    c.sql(f"INSERT INTO {n}.policy VALUES ({rev},{pct})")
    change = time.perf_counter()
    c.sql(f"""INSERT INTO {n}.features
      SELECT concat(revision,':',shopper,':',candidate),shopper,candidate,revision,eligible,score
      FROM ({selection(n, "metric")})""")
    done = time.perf_counter()
    rows = c.sql(
        f"SELECT shopper,candidate,revision,eligible,score FROM {n}.features WHERE revision={rev} ORDER BY shopper,candidate"
    )
    control = c.sql(selection(n, "sql") + " ORDER BY shopper,candidate")
    if len(rows) != 40 or rows != control:
        raise ValueError("Metric and SQL disagree")
    c.save(
        RUN / f"release-{rev}.json",
        {
            "revision": rev,
            "minimum_pct": pct,
            "metric": rows,
            "sql": control,
            "policy_write_ms": round((change - t) * 1000, 2),
            "feature_build_ms": round((done - change) * 1000, 2),
            "started_at": started,
            "validated_at": time.time(),
        },
    )
    print(rev, len(rows), "metric and SQL agree", flush=True)


if __name__ == "__main__":
    import sys

    c.PRIVATE = RUN
    if sys.argv[1] == "setup":
        setup()
    else:
        release(int(sys.argv[1]))
