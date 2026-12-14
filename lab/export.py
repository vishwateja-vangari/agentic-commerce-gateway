"""Read statement states for the 12 lab responses and stage a de-identified export."""

import json
import re
from concurrent.futures import ThreadPoolExecutor

from . import client as c
from .run import ns


def sanitize(text):
    for a in "abc":
        catalog, schema = ns(a).split(".")
        text = text.replace(catalog, "sample_catalog").replace(schema, "lab_" + a)
    if text.lstrip().upper().startswith("SELECT") and any(
        part not in ("lab_a", "lab_b", "lab_c", "information_schema")
        for part in re.findall(r"sample_catalog[.`]+(\w+)", text)
    ):
        return "(unrelated object omitted)"
    text = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"[\1]", text)
    if re.search(r"https?://|@[A-Za-z]|\d{14,}|\b[0-9a-f]{24,}\b", text):
        raise ValueError("Check identifiers")
    return text


def check(pair):
    run, idx, state, q = pair
    out = c.PRIVATE / "checks" / f"{run}-{idx}.json"
    if not out.exists():
        resp = c.tool(
            "genie_get_query_result",
            conversation_id=state["conversation_id"],
            response_id=state["response_id"],
            item_id=q["item_id"],
        )
        code = re.match(r"\[([A-Z_0-9.]+)\]", resp.get("error") or "")
        c.save(
            out,
            {
                "sql": sanitize(q["sql"]),
                "state": resp["statement_state"],
                "error_class": code[1] if code else None,
            },
        )
    row = json.loads(out.read_text())
    if row["error_class"] == "INSUFFICIENT_PERMISSIONS":
        row["sql"] = "(unrelated object omitted)"
    return row


def main():
    rows = []
    with ThreadPoolExecutor(5) as pool:
        for i in range(1, 5):
            for a in "abc":
                key = f"{a}{i}"
                data = json.loads((c.PRIVATE / "runs" / (key + ".json")).read_text())
                response = data["state"]
                stmts = list(
                    pool.map(
                        check,
                        [
                            (key, j, response, q)
                            for j, q in enumerate(response["query_items"])
                        ],
                    )
                )
                rows.append(
                    {
                        "key": key,
                        "prompt": sanitize(data["prompt"]),
                        "answer": sanitize(response["final_answer"]),
                        "statements": stmts,
                    }
                )
                print(
                    key,
                    len(stmts),
                    [q["error_class"] for q in stmts if q["state"] != "SUCCEEDED"],
                )
    (c.PRIVATE / "safe.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
