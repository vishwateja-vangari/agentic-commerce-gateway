"""Loopback UCP 2026-08-25 checkout subset for one preconfigured test member."""

import hashlib
import json
import re
import secrets
from datetime import datetime, timezone
from uuid import UUID

from .gateway import MEMBER, claim_resources, quote

VERSION = "2026-08-25"
AGENT = 'profile="https://platform.example/.well-known/ucp"'
CREATE = "/checkout-sessions"
# Private retailer context for this demo, outside the UCP request body.
QUOTE_HEADER = "X-Retailer-Quote-Id"
COMPLETE = re.compile(r"/checkout-sessions/(chk_[A-Za-z0-9_-]+)/complete")
REPLAY_SECONDS = 48 * 60 * 60
HANDLER = "test-only"
TITLES = {
    "T3-34x32": "Black wool trousers",
    "T5-34x32": "Black linen trousers",
    "S3-M": "White shirt",
    "S4-M": "White shirt",
    "BT3-16": "Black bow tie",
}
# Fixture identities only. No calls to a PSP or a remote profile URL.
PAYMENT = {
    "payment": {
        "instruments": [
            {
                "id": "simulated-approval",
                "handler_id": HANDLER,
                "type": "test",
                "selected": True,
            }
        ]
    }
}
META = {
    "version": VERSION,
    "status": "success",
    "capabilities": {"dev.ucp.shopping.checkout": [{"version": VERSION}]},
    "payment_handlers": {
        "example.retailer.test": [
            {
                "id": HANDLER,
                "version": VERSION,
                "available_instruments": [{"type": "test"}],
            }
        ]
    },
}


def failure(status, code, text):
    """HTTP protocol errors have a different shape from checkout outcomes."""
    return status, {"code": code, "content": text}


def unavailable(code, text):
    return 200, {
        "ucp": {"version": VERSION, "status": "error"},
        "messages": [
            {
                "type": "error",
                "code": code,
                "severity": "unrecoverable",
                "content": text,
            }
        ],
    }


def uuid4_key(value):
    try:
        parsed = UUID(value)
    except (ValueError, TypeError, AttributeError):
        return False
    return parsed.version == 4 and str(parsed) == value


def totals(amount):
    return [{"type": kind, "amount": amount} for kind in ("subtotal", "total")]


def basket(body):
    if not isinstance(body, dict) or set(body) != {"line_items"}:
        return None
    items = body["line_items"]
    if not isinstance(items, list) or len(items) != 3:
        return None
    ids = []
    for line in items:
        if not isinstance(line, dict) or set(line) != {"item", "quantity"}:
            return None
        item = line["item"]
        if (
            type(line["quantity"]) is not int
            or line["quantity"] != 1
            or not isinstance(item, dict)
            or set(item) != {"id"}
            or not isinstance(item["id"], str)
            or item["id"] not in TITLES
        ):
            return None
        ids.append(item["id"])
    return sorted(ids) if len(set(ids)) == 3 else None


def lines(db, offer):
    result = []
    for sku in offer["items"]:
        price = db.execute(
            "SELECT cents FROM price WHERE store_id=? AND sku=?", (offer["store"], sku)
        ).fetchone()[0]
        result.append(
            {
                "id": "li_" + sku,
                "item": {"id": sku, "title": TITLES[sku], "price": price},
                "quantity": 1,
                "totals": totals(price),
            }
        )
    return result


class Checkout:
    """One simulated platform and one member. The HTTP server serializes requests."""

    def __init__(self, gateway, ttl, capacity):
        self.ttl = ttl
        self.capacity = capacity
        self.gateway = gateway
        self.db = gateway.db
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS checkouts (
            id TEXT PRIMARY KEY, deadline REAL NOT NULL, offer TEXT NOT NULL,
            response TEXT NOT NULL, terminal TEXT);
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY, checkout_id TEXT UNIQUE REFERENCES checkouts(id),
            receipt TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS ucp_replays (
            client TEXT, operation TEXT, key TEXT, path TEXT NOT NULL,
            digest BLOB NOT NULL, until REAL NOT NULL, http INTEGER NOT NULL,
            response TEXT NOT NULL, PRIMARY KEY(client,operation,key));
        CREATE INDEX IF NOT EXISTS replay_expiry ON ucp_replays(until);
        """)

    def handle(self, path, headers, raw):
        match = COMPLETE.fullmatch(path)
        if not match and path != CREATE:
            return failure(404, "not_found", "Unknown operation.")
        if (
            headers.get("UCP-Agent") != AGENT
            or headers.get("X-Demo-Channel", "ucp") != "ucp"
            or headers.get("X-Demo-Persona", "member") != "member"
        ):
            return failure(403, "unsupported_client", "Use the configured demo client.")
        key = headers.get("Idempotency-Key", "")
        if not all(uuid4_key(v) for v in (key, headers.get("Request-Id", ""))):
            return failure(
                400,
                "invalid",
                "Use canonical UUID v4 values for Request-Id and Idempotency-Key.",
            )
        quote_id = headers.get(QUOTE_HEADER)
        if match:
            if quote_id is not None:
                return failure(400, "invalid", "Send a quote ID only at creation.")
        elif not isinstance(quote_id, str) or not re.fullmatch(
            r"[A-Za-z0-9_-]{24}", quote_id
        ):
            return failure(400, "invalid", "Supply a retailer quote ID.")
        # Include the original offer reference in create retries, even after
        # a restart. A completion already identifies the checkout in its path.
        scope = (AGENT, "complete" if match else "create", key)
        digest = hashlib.sha256(
            raw if match else quote_id.encode() + b"\0" + raw
        ).digest()
        source = self.gateway.features
        if source is None or not hasattr(source, "guard"):
            return failure(
                503, "unavailable", "A verified feature snapshot is required."
            )
        with source.guard(), self.db:
            self.db.execute("BEGIN IMMEDIATE")
            now = self.gateway.clock()
            self.db.execute("DELETE FROM ucp_replays WHERE until<=?", (now,))
            saved = self.db.execute(
                "SELECT * FROM ucp_replays WHERE client=? AND operation=? AND key=?",
                scope,
            ).fetchone()
            if saved:
                if saved["path"] != path or saved["digest"] != digest:
                    return failure(
                        409,
                        "idempotency_conflict",
                        "This key was used with another quote, path or payload.",
                    )
                return saved["http"], json.loads(saved["response"])
            # Never evict an unexpired result to make room. A failed INSERT
            # rolls back any order and both resource debits in this transaction.
            if (
                self.db.execute("SELECT count(*) FROM ucp_replays").fetchone()[0]
                >= self.capacity
            ):
                return failure(503, "capacity", "The replay store is full.")
            try:
                body = json.loads(raw)
            except (ValueError, RecursionError):
                return failure(400, "invalid", "Expected a JSON document.")
            status, response = (
                self.complete(match[1], body) if match else self.create(body, quote_id)
            )
            if status in (200, 201):
                self.db.execute(
                    "INSERT INTO ucp_replays VALUES (?,?,?,?,?,?,?,?)",
                    (
                        *scope,
                        path,
                        digest,
                        self.gateway.clock() + REPLAY_SECONDS,
                        status,
                        json.dumps(response),
                    ),
                )
            return status, response

    def current(self, params):
        return quote(self.db, MEMBER, features=self.gateway.features, **params)

    def create(self, body, quote_id):
        ids = basket(body)
        if not ids:
            return failure(
                400, "invalid", "Expected 3 distinct demo items, quantity 1 each."
            )
        self.db.execute(
            "DELETE FROM checkouts WHERE deadline<=? AND NOT EXISTS "
            "(SELECT 1 FROM orders WHERE checkout_id=checkouts.id)",
            (self.gateway.clock() - REPLAY_SECONDS,),
        )
        saved = self.gateway.quotes.get(quote_id)
        if (
            saved is None
            or saved.persona != "member"
            or self.gateway.clock() >= saved.expiry
            or sorted(saved.offer["items"]) != ids
            or saved.offer["fee_cents"] != 0
            or self.current(saved.params) != saved.offer
            or lines(self.db, saved.offer) != saved.line_items
        ):
            return unavailable(
                "item_unavailable",
                "Request a fresh quote and review it before checkout.",
            )
        q = saved.offer
        session = "chk_" + secrets.token_hex(12)
        deadline = min(saved.expiry, self.gateway.clock() + self.ttl)
        expires = datetime.fromtimestamp(deadline, timezone.utc)
        response = {
            "ucp": META,
            "id": session,
            "status": "ready_for_complete",
            "currency": "USD",
            "line_items": saved.line_items,
            "totals": totals(q["total_cents"]),
            "expires_at": expires.isoformat(),
            "links": [
                {
                    "type": "terms_of_service",
                    "url": "https://retailer.example/demo-terms",
                }
            ],
        }
        self.db.execute(
            "INSERT INTO checkouts(id,deadline,offer,response) VALUES (?,?,?,?)",
            (
                session,
                deadline,
                json.dumps({"params": saved.params, "offer": q}),
                json.dumps(response),
            ),
        )
        return 201, response

    def cancel(self, response, code, text):
        # This fixed basket cannot be edited. Keep a terminal state even if
        # the original store facts later become true again.
        response["status"] = "canceled"
        response["messages"] = [{"type": "info", "code": code, "content": text}]
        self.db.execute(
            "UPDATE checkouts SET terminal=? WHERE id=?",
            (json.dumps(response), response["id"]),
        )
        return 200, response

    def complete(self, session, body):
        if (
            not isinstance(body, dict)
            or body.get("payment") != PAYMENT["payment"]
            or set(body) != {"payment"}
        ):
            return failure(
                400, "payment_failed", "Only the simulated instrument is supported."
            )
        instrument = body["payment"]["instruments"][0]
        if instrument["selected"] is not True:
            return failure(400, "payment_failed", "Select the test instrument.")
        row = self.db.execute(
            "SELECT * FROM checkouts WHERE id=?", (session,)
        ).fetchone()
        if not row:
            return unavailable("not_found", "Checkout not found. Start a new checkout.")
        if row["terminal"]:
            return 200, json.loads(row["terminal"])
        sale = self.db.execute(
            "SELECT receipt FROM orders WHERE checkout_id=?", (session,)
        ).fetchone()
        if sale:
            return 200, json.loads(sale["receipt"])
        response = json.loads(row["response"])
        if self.gateway.clock() >= row["deadline"]:
            return self.cancel(
                response, "expired", "Checkout expired. Start a fresh checkout."
            )
        # The persisted brief survives a restart. Older sessions without one
        # cannot establish what the shopper agreed to.
        saved = json.loads(row["offer"])
        if "params" not in saved or "offer" not in saved:
            return self.cancel(response, "offer_changed", "Request a new quote.")
        current = self.current(saved["params"])
        if (
            current != saved["offer"]
            or lines(self.db, current) != response["line_items"]
        ):
            return self.cancel(
                response,
                "offer_changed",
                "Price, availability or policy changed. Request a fresh offer.",
            )
        # This is a sale in the simulator, never a temporary hold. Roll back all
        # debits if inserting the order fails. A retry returns the saved receipt.
        claim_resources(self.db, current)
        order = "ord_" + secrets.token_hex(12)
        response["status"] = "completed"
        response["order"] = {
            "id": order,
            "permalink_url": "https://retailer.example/orders/" + order,
        }
        self.db.execute(
            "INSERT INTO orders VALUES (?,?,?)",
            (order, session, json.dumps(response)),
        )
        return 200, response
