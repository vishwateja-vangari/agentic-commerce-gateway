"""Get a retailer quote, then use the two UCP operations over loopback."""

import argparse
import hashlib
import json
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from app.personalized import Snapshot, archive

from .rollout import call, serving

WOOL = ["T3-34x32", "S3-M", "BT3-16"]
LINEN = ["T5-34x32", "S4-M", "BT3-16"]
APPROVE = {
    "payment": {
        "instruments": [
            {
                "id": "simulated-approval",
                "handler_id": "test-only",
                "type": "test",
                "selected": True,
            }
        ]
    }
}


def basket(items):
    return {"line_items": [{"item": {"id": sku}, "quantity": 1} for sku in items]}


def run():
    cache = Snapshot()
    trace = []
    http = build_opener(ProxyHandler({}))

    def post(path, payload, expected, key=None, quote_id=None):
        headers = {
            "Content-Type": "application/json",
            "UCP-Agent": 'profile="https://platform.example/.well-known/ucp"',
            "Request-Id": str(uuid4()),
            "Idempotency-Key": key or str(uuid4()),
        }
        if quote_id is not None:
            headers["X-Retailer-Quote-Id"] = quote_id
        raw = json.dumps(payload).encode()
        request = Request(
            f"http://127.0.0.1:{server.server_port}" + path,
            data=raw,
            headers=headers,
        )
        try:
            response = http.open(request, timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            body = json.load(response)
            if response.code != expected or (
                expected < 400 and body["ucp"]["version"] != "2026-08-25"
            ):
                raise ValueError((response.code, body))
            trace.append(
                {
                    "method": "POST",
                    "path": path,
                    "headers": headers,
                    "request": payload,
                    "body_sha256": hashlib.sha256(raw).hexdigest(),
                    "status": response.code,
                    "response": body,
                }
            )
        return body

    def create(items, cents):
        # Simulate the shopper reviewing the actual assistant-channel quote.
        # Only the UCP operations belong in the protocol trace.
        offer = call(server, channel="assistant")
        if (
            offer.get("status") != "quoted"
            or offer["items"] != items
            or offer["total_cents"] != cents
            or offer["store"] != 3
            or (offer["fitting"], offer["hem"], offer["ready"]) != (990, 1050, 1110)
        ):
            raise ValueError("Review the revised store, appointments, items and price")
        session = post(
            "/checkout-sessions", basket(items), 201, quote_id=offer["quote_id"]
        )
        if (
            session["status"] != "ready_for_complete"
            or session["currency"] != "USD"
            or [
                (line["item"]["id"], line["quantity"]) for line in session["line_items"]
            ]
            != [(sku, 1) for sku in items]
            or [t["amount"] for t in session["totals"] if t["type"] == "total"]
            != [cents]
        ):
            raise ValueError("Offer differs from the approved basket")
        return "/checkout-sessions/" + session["id"] + "/complete"

    def buy(path):
        key = str(uuid4())
        receipt = post(path, APPROVE, 200, key)
        if (
            receipt["status"] != "completed"
            or not receipt["order"]["id"]
            or receipt != post(path, APPROVE, 200, key)
        ):
            raise ValueError("Expected the same receipt on a deliberate duplicate")

    # Isolate the two shopping trips so they don't consume each other's stock.
    cache.activate(archive(1, "online"), 1)
    with serving(cache) as server:
        buy(create(WOOL, 29900))
    with serving(cache) as server:
        old = create(WOOL, 29900)
        cache.activate(archive(2, "online"), 2)
        old_key = str(uuid4())
        refused = post(old, APPROVE, 200, old_key)
        if (
            refused.get("status") != "canceled"
            or refused["messages"][0]["code"] != "offer_changed"
            or "order" in refused
        ):
            raise ValueError("Expected a rejected stale checkout")
        buy(create(LINEN, 30900))
        if post(old, APPROVE, 200, old_key) != refused:
            raise ValueError("The duplicate must return the same cancellation")
        original = trace[3]["headers"]
        missing = post(
            "/checkout-sessions",
            basket(WOOL),
            200,
            quote_id=original["X-Retailer-Quote-Id"],
        )
        if (
            missing["ucp"]["status"] != "error"
            or missing["messages"][0]["code"] != "item_unavailable"
        ):
            raise ValueError("Expected an unavailable basket")
        conflict = post(
            "/checkout-sessions",
            basket(WOOL[::-1]),
            409,
            original["Idempotency-Key"],
            quote_id=original["X-Retailer-Quote-Id"],
        )
        if conflict.get("code") != "idempotency_conflict":
            raise ValueError("Reordered items must conflict with the original key")
    return trace


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    trace = run()
    if args.json:
        print(json.dumps(trace, indent=2))
    else:
        for event in trace:
            response = event["response"]
            print(
                event["status"],
                event["path"],
                response.get("status") or response.get("code", ""),
                response.get("messages", [{}])[0].get("code", ""),
                response.get("order", {}).get("id", ""),
            )
