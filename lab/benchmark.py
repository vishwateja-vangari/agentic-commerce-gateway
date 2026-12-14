"""Measure one serial member quote at a time. No cloud requests unless --live."""

import argparse
import csv
import json
import math
import random
import time
from contextlib import ExitStack

from app.personalized import Snapshot, archive, validate

from .discovery import RUN
from .online import connect, rows
from .rollout import call, serving


class Direct:
    def __init__(self, conn, version):
        self.conn, self.version = conn, version

    def read(self, profile):
        batch = rows(self.conn, self.version, profile)
        return self.version, validate(batch, self.version, (profile,))


def summarize(samples):
    output = {}
    for name in sorted({s[0] for s in samples}):
        values = sorted(float(t) for arm, _, t in samples if arm == name)
        output[name] = {
            "count": len(values),
            **{
                f"p{p}_ms": values[math.ceil(p * len(values) / 100) - 1]
                for p in (50, 95, 99)
            },
        }
    return output


def benchmark(live, count):
    if count < 1:
        raise ValueError("positive count required")
    rng = random.Random(216)
    arms = {"fixed_C": None}
    results = []
    with ExitStack() as stack:
        server = stack.enter_context(serving(None))
        conn = stack.enter_context(connect()) if live else None
        for version in (1, 2):
            for source in ("sql", "metric", "online"):
                cache = Snapshot()
                batch = (
                    rows(conn, version)
                    if conn and source == "online"
                    else archive(version, source)
                )
                if validate(batch, version) != validate(
                    archive(version, "metric"), version
                ):
                    raise ValueError("mismatch")
                cache.activate(batch, version)
                arms[f"{source}_cached_{version}"] = cache
            if conn:
                arms[f"lakebase_direct_{version}"] = Direct(conn, version)
        names = list(arms)
        for i in range(-20, count):
            rng.shuffle(names)
            for name in names:
                server.gateway.features = arms[name]
                start = time.perf_counter_ns()
                answer = call(server)
                ms = (time.perf_counter_ns() - start) / 1e6
                version = 2 if name.endswith("_2") else 1
                if (
                    answer.get("store"),
                    answer.get("ready"),
                    answer.get("look"),
                    answer.get("total_cents"),
                    answer.get("feature_revision"),
                ) != (
                    3,
                    1110,
                    "C" if version == 1 else "E",
                    28900 + 1000 * version,
                    None if name == "fixed_C" else version,
                ):
                    raise ValueError((name, answer.get("status")))
                if i >= 0:
                    results.append((name, i + 1, ms))
    dest = RUN / ("review" if live else "offline")
    dest.mkdir(exist_ok=True, parents=True)
    with (dest / "timings.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["path", "round", "ms"])
        writer.writerows(results)
    summary = summarize(results)
    (dest / "latency.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--count", type=int, default=250)
    args = parser.parse_args()
    benchmark(args.live, args.count)
