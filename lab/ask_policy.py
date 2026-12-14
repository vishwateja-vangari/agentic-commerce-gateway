"""Independent verification by Genie. These requests never gate a shopper response."""

import sys
import time

from . import client as c
from .discovery import RUN, namespace

QUESTION = "For shopper member, among candidates C and E, list the candidate, current revision, natural_eligible and affinity using the style_features metric view. Which candidates pass? Answer in under 60 words."


def ask(rev):
    path = RUN / f"genie-{rev}.json"
    name = namespace()
    question = f"Use only {name}.style_features. " + QUESTION
    start = time.perf_counter()
    r = c.tool("genie_ask", question=question)
    for _ in range(60):
        if r["status"] != "in_progress":
            break
        time.sleep(3)
        r = c.tool(
            "genie_poll_response",
            conversation_id=r["conversation_id"],
            response_id=r["response_id"],
        )
    c.save(
        path,
        {
            "question": question,
            "state": r,
            "elapsed_s": round(time.perf_counter() - start, 2),
        },
    )
    if r["status"] != "completed":
        raise RuntimeError("Check private response")
    print("Completed", rev)


if __name__ == "__main__":
    ask(int(sys.argv[1]))
