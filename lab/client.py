"""Small synthetic Genie One experiment. All workspace responses stay under .local/."""

import json
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

PRIVATE = Path(".local") / "comparison"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("x") as stream:
        json.dump(data, stream, indent=2)


def api(method, route, body=None):
    args = ["databricks", "api", method, route, "-o", "json"]
    if body is not None:
        args.extend(["--json", json.dumps(body)])
    p = subprocess.run(args, capture_output=True, text=True, check=False, timeout=120)
    if p.returncode:
        raise RuntimeError(p.stderr.strip()[:600])
    return json.loads(p.stdout or "{}")


def sql(text):
    path = "/api/2.0/sql/statements"
    r = api(
        "post",
        path,
        {
            "warehouse_id": os.environ["LAB_WAREHOUSE"],
            "statement": text,
            "wait_timeout": "30s",
        },
    )
    for _ in range(60):
        if r["status"]["state"] not in ("RUNNING", "PENDING"):
            break
        time.sleep(2)
        r = api("get", path + "/" + r["statement_id"])
    save(
        PRIVATE / "sql" / (r["statement_id"] + ".json"),
        {"time": now(), "sql": text, "response": r},
    )
    if r["status"]["state"] != "SUCCEEDED":
        raise RuntimeError(str(r["status"])[:900])
    return r.get("result", {}).get("data_array", [])


def mcp(method, params):
    workspace = os.environ["LAB_WORKSPACE"]
    if not workspace.isdecimal():
        raise ValueError("Expected numeric workspace ID")
    route = f"/ai-gateway/mcp-services/system.ai.genie_one_mcp?o={workspace}"
    r = api(
        "post", route, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    )
    if "error" in r:
        raise RuntimeError(str(r["error"])[:400])
    return r["result"]


def tool(name, **args):
    r = mcp("tools/call", {"name": name, "arguments": args})
    if "structuredContent" not in r:
        raise RuntimeError(str(r)[:500])
    return r["structuredContent"]
