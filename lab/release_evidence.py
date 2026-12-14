"""Extract an allowlist of fields from private discovery run files for manual review."""

import json
import re

from .discovery import RUN, namespace


def export():
    dest = RUN / "review"
    dest.mkdir(exist_ok=True)

    def load(name):
        return json.loads((RUN / f"{name}.json").read_text())

    def clean(s):
        s = re.sub(r"\[[^\]]*\]\(https?://[^)]+\)", "", s)
        for a, b in zip(namespace().split("."), ["sample_catalog", "party_lab"]):
            s = re.sub(r"(?<!\w)" + re.escape(a) + r"(?!\w)", b, s, flags=re.IGNORECASE)
        if re.search(r"https?://|/Users/|@|[a-f0-9]{24,}|\d{14,}", s):
            raise ValueError("Check redaction")
        return "\n".join(line.rstrip() for line in s.strip().splitlines())

    answers = []
    for v in (1, 2):
        r = load(f"genie-{v}")
        answers.append(
            {
                "revision": v,
                "elapsed_s": r["elapsed_s"],
                "question": clean(r["question"]),
                "answer": clean(r["state"]["final_answer"]),
                "sql": [clean(item["sql"]) for item in r["state"]["query_items"]],
            }
        )
    release = load("release-2")
    publication = load("done-2")
    observed = load("observed-2")
    times = {
        "policy_write_ms": release["policy_write_ms"],
        "feature_build_ms": release["feature_build_ms"],
        "start_to_validation_s": round(
            release["validated_at"] - release["started_at"], 4
        ),
        "publication_to_verified_read_s": round(
            publication["end"] - publication["started_at"], 4
        ),
        "activation_ms": observed["activate_ms"],
        "start_to_first_web_response_s": round(
            observed["at"] - release["started_at"], 4
        ),
    }
    for name, data in [("genie", answers), ("propagation", times)]:
        (dest / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    export()
