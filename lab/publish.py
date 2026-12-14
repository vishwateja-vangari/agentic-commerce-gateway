"""Trigger a managed online publication and check the actual rows before activation."""

import json
import os
import sys
import time

from app.personalized import validate

from . import client as c
from .discovery import RUN, namespace
from .online import connect, rows


def publish(rev):
    import psycopg

    expected = validate(
        json.loads((RUN / f"release-{rev}.json").read_text())["metric"], rev
    )
    started = time.time()
    table = namespace() + ".features_online"
    spec = {
        "online_store": os.environ["LAKEBASE_PROJECT"],
        "online_table_name": table,
        "publish_mode": "TRIGGERED",
    }
    result = c.api(
        "post",
        f"/api/2.0/feature-store/tables/{namespace()}.features/publish",
        {"publish_spec": spec},
    )
    (RUN / f"sync-{rev}.json").write_text(json.dumps(result))
    print("Submitted", rev, flush=True)
    with connect() as conn:
        for _ in range(120):
            try:
                data = rows(conn, rev)
                if len(data) >= len(expected):
                    if validate(data, rev) != expected:
                        raise ValueError("values changed in transit")
                    end = time.time()
                    c.save(
                        RUN / f"done-{rev}.json", {"started_at": started, "end": end}
                    )
                    print("Online", rev, len(data), round(end - started, 2), flush=True)
                    return
            except psycopg.errors.UndefinedTable:
                pass
            time.sleep(3)
    raise TimeoutError("Check the triggered pipeline")


if __name__ == "__main__":
    publish(int(sys.argv[1]))
