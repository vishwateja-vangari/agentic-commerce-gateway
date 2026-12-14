"""Rehearse an atomic switch on a running HTTP server and a persistent MCP client."""

import asyncio
import csv
import json
import sys
import time
from contextlib import contextmanager
from http.server import HTTPServer
from pathlib import Path
from threading import Event, Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.personalized import Snapshot, archive, local_store, validate
from app.server import Gateway, Handler

from .discovery import RUN
from .online import connect, rows

OUT = Path("evidence/discovery")
BRIEF = {
    "jacket": "burgundy",
    "fit": "relaxed",
    "fabric": "natural",
    "sizes": "34x30/M/16",
    "cap_cents": 35000,
    "arrival": 960,
    "deadline": 1140,
}


class Quiet(Handler):
    def log_message(self, *args):
        pass


@contextmanager
def serving(source):
    with HTTPServer(("127.0.0.1", 0), Quiet) as server:
        ready = Event()

        def serve():
            db = local_store()
            server.gateway = Gateway(db, features=source)
            ready.set()
            try:
                server.serve_forever()
            finally:
                db.close()

        thread = Thread(target=serve, daemon=True)
        thread.start()
        if not ready.wait(8):
            raise RuntimeError("no server")
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def call(server, channel="web", body=BRIEF, profile="member", route="quotes"):
    req = Request(
        f"http://127.0.0.1:{server.server_port}/v1/{route}",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Demo-Persona": profile,
            "X-Demo-Channel": channel,
        },
    )
    try:
        with urlopen(req, timeout=5) as r:
            return json.load(r)
    except HTTPError as e:
        if e.code != 409:
            raise
        with e:
            return {"http": 409, **json.load(e)}


def extract(conn, revision):
    online = rows(conn, revision)
    release = json.loads((RUN / f"release-{revision}.json").read_text())
    if validate(online, revision) != validate(release["metric"], revision):
        raise ValueError("sync incomplete")
    return online


def write_data(data, dest):
    dest.mkdir(exist_ok=True, parents=True)
    for arm in ("metric", "sql", "online"):
        with (dest / (arm + ".csv")).open("w", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(["shopper", "candidate", "revision", "eligible", "score"])
            for rev in (1, 2):
                writer.writerows(
                    data[rev]
                    if arm == "online"
                    else json.loads((RUN / f"release-{rev}.json").read_text())[arm]
                )


async def experiment(live):
    from mcp import Client, StdioServerParameters

    cache = Snapshot()
    outputs = {"body": BRIEF, "releases": []}
    data = {}
    conn = connect() if live else None
    with serving(cache) as server:
        cfg = StdioServerParameters(
            command=sys.executable,
            args=[
                "-m",
                "app.connector",
                "--demo-persona",
                "member",
                "--port",
                str(server.server_port),
            ],
        )
        async with Client(cfg) as client:
            for rev in (1, 2):
                if live:
                    data[rev] = extract(conn, rev)
                else:
                    data[rev] = archive(rev, "online")
                start = time.perf_counter()
                cache.activate(data[rev], rev)
                local_ms = (time.perf_counter() - start) * 1000
                web = call(server)
                observed = time.time()
                mid = call(server, "mobile")
                assistant = (
                    await client.call_tool("quote_outfit", BRIEF)
                ).structured_content
                cases = {
                    "web": web,
                    "mobile": mid,
                    "assistant": assistant,
                    "linen_history": call(server, profile="linen"),
                    "public": call(
                        server, profile="guest", body={**BRIEF, "cap_cents": 40000}
                    ),
                }
                for q in cases.values():
                    q.pop("quote_id", None)
                assert web == mid == assistant and web["look"] == (
                    "C" if rev == 1 else "E"
                )
                assert cases["linen_history"]["look"] == "E"
                outputs["releases"].append({"revision": rev, "channels": cases})
                if live:
                    print("observed", rev, observed, round(local_ms, 4), flush=True)
                    (RUN / f"observed-{rev}.json").write_text(
                        json.dumps({"at": observed, "activate_ms": local_ms})
                    )
                if rev == 1:
                    if live and not (RUN / "release-2.json").exists():
                        # Run the policy update and publication while keeping the server alive.
                        for module in ("lab.discovery", "lab.publish"):
                            child = await asyncio.create_subprocess_exec(
                                sys.executable, "-m", module, "2"
                            )
                            if await child.wait() != 0:
                                raise RuntimeError(module)
                    # Use a fresh first-revision quote so expiry can't explain the conflict.
                    old = call(server)
                    assert old["feature_revision"] == 1
                    original = old["quote_id"]
                else:
                    conflict = call(
                        server,
                        body={"quote_id": original, "confirm": True},
                        route="holds",
                    )
                    assert conflict == {"http": 409, "status": "recheck"}
                    outputs["stale_hold"] = conflict
    if live:
        dest = RUN / "review"
        write_data(data, dest)
        (dest / "switch.json").write_text(json.dumps(outputs, indent=2) + "\n")
        conn.close()

    else:
        assert outputs == json.loads((OUT / "switch.json").read_text())
    print("Verified both versions on web, mobile and MCP", flush=True)


if __name__ == "__main__":
    asyncio.run(experiment("--live" in sys.argv))
