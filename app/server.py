"""Loopback-only API. Demo identities and a simulated service day. Simulated checkout only."""

import json
import secrets
import sqlite3
import time
from contextlib import nullcontext
from dataclasses import dataclass, replace
from http.server import BaseHTTPRequestHandler

from .checkout import QUOTE_HEADER, Checkout, failure, lines
from .gateway import GUEST, MEMBER, quote, release_expired, reserve
from .location import LocationError

# Public test fixtures, not secrets or an authentication implementation.
PERSONAS = {
    "guest": GUEST,
    "linen": replace(MEMBER, subject="linen"),
    "member": MEMBER,
    "standard": replace(MEMBER, subject="standard", benefit=False),
}
# One process, one serial HTTP handler. Bound both the quote and retry records.
QUOTE_TTL = 90
HOLD_TTL = 120
RETRY_GRACE = 210
MAX_RECORDS = 4096
CHANNELS = {"web", "mobile", "assistant"}


@dataclass(frozen=True)
class SavedQuote:
    persona: str
    channel: str
    params: dict
    offer: dict
    line_items: list
    expiry: float


class Gateway:
    def __init__(self, db, clock=time.time, features=None):
        self.features = features
        self.db, self.clock = db, clock
        self.quotes = {}
        self.completed = {}
        self.checkout = Checkout(self, QUOTE_TTL, MAX_RECORDS)

    def _prune(self):
        now = self.clock()
        for token in release_expired(self.db, now):
            self.completed[token] = (409, {"error": "hold_expired"})
        # Entries share a fixed time to live.
        while self.quotes:
            token = next(iter(self.quotes))
            if now < self.quotes[token].expiry + RETRY_GRACE:
                break
            del self.quotes[token]
            self.completed.pop(token, None)

    def checkout_request(self, path, headers, raw):
        try:
            self._prune()
            return self.checkout.handle(path, headers, raw)
        except sqlite3.Error:
            return failure(503, "unavailable", "Store temporarily unavailable.")

    def request(self, route, persona, channel, body):
        try:
            return self._request(route, persona, channel, body)
        except sqlite3.IntegrityError:
            return 409, {"status": "recheck"}
        except sqlite3.Error:
            return 503, {"error": "store_unavailable"}

    def _request(self, route, persona, channel, body):
        self._prune()
        if persona not in PERSONAS or channel not in CHANNELS:
            return 403, {"error": "unknown_demo_context"}
        session = PERSONAS[persona]
        if type(body) is not dict:
            return 400, {"error": "expected_object"}
        if route == "/v1/quotes":
            if set(body) - {
                "jacket",
                "fit",
                "fabric",
                "sizes",
                "cap_cents",
                "zip_code",
                "radius_miles",
                "arrival",
                "deadline",
            }:
                return 400, {"error": "unknown_input"}
            params = dict(body)
            params["cap"] = params.pop("cap_cents", 35000)
            if (
                any(
                    type(params.get(k, 0)) is not int
                    for k in ("cap", "arrival", "deadline")
                )
                or not (
                    0 < params["cap"] <= 1000000
                    and 0
                    <= params.get("arrival", 960)
                    < params.get("deadline", 1140)
                    <= 1440
                )
                or ("fit" in params and params["fit"] is None)
                or ("fabric" in params and params["fabric"] is None)
                or any(
                    v is not None and type(v) is not str
                    for k, v in params.items()
                    if k in ("jacket", "sizes", "fit", "fabric")
                )
            ):
                return 400, {"error": "invalid_input"}
            params["profile"] = persona
            try:
                q = quote(self.db, session, features=self.features, **params)
            except LocationError as error:
                return 400, {"error": str(error)}
            if q["status"] != "quoted":
                return 200, q
            if len(self.quotes) >= MAX_RECORDS:
                return 503, {"error": "quote_capacity"}
            token = secrets.token_urlsafe(18)
            # Capture each price too. A change in one item may offset another.
            items = (
                lines(self.db, q)
                if persona == "member" and self.features is not None
                else []
            )
            self.quotes[token] = SavedQuote(
                persona, channel, params, q, items, self.clock() + QUOTE_TTL
            )
            return 200, {
                **q,
                "items": list(q["items"]),
                "quote_id": token,
                "expires_in_seconds": QUOTE_TTL,
            }
        if route != "/v1/holds":
            return 404, {"error": "unknown_route"}
        if channel == "assistant":
            return 403, {"error": "retailer_confirmation_required"}
        if (
            set(body) != {"quote_id", "confirm"}
            or body.get("confirm") is not True
            or type(body["quote_id"]) is not str
        ):
            return 400, {"error": "explicit_choice_required"}
        token = body["quote_id"]
        entry = self.quotes.get(token)
        if not entry or entry.persona != persona or entry.channel != channel:
            return 403, {"error": "reopen_on_retailer_and_requote"}
        if token in self.completed:
            return self.completed[token]
        # Prevent a release from changing between revalidation and commit.
        source = self.features
        if source is not None and not hasattr(source, "guard"):
            return 409, {"status": "recheck"}
        with source.guard() if source is not None else nullcontext():
            if self.clock() >= entry.expiry:
                return 409, {"error": "expired"}
            result = reserve(
                self.db,
                session,
                entry.offer,
                token=token,
                hold_deadline=self.clock() + HOLD_TTL,
                features=source,
                **entry.params,
            )
            if result["status"] == "held":
                result["hold_duration_seconds"] = HOLD_TTL
        response = (200 if result["status"] == "held" else 409, result)
        self.completed[token] = response
        return response


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if (
                not 0 < size <= 4096
                or self.headers.get_content_type() != "application/json"
            ):
                raise ValueError
            if self.path.startswith("/checkout-sessions") and any(
                len(self.headers.get_all(name, [])) > 1
                for name in (
                    "Content-Length",
                    "Content-Type",
                    "UCP-Agent",
                    "Request-Id",
                    "Idempotency-Key",
                    QUOTE_HEADER,
                    "X-Demo-Persona",
                    "X-Demo-Channel",
                )
            ):
                raise ValueError
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError
            if self.path.startswith("/checkout-sessions"):
                status, result = self.server.gateway.checkout_request(
                    self.path, self.headers, raw
                )
            else:
                body = json.loads(raw)
                status, result = self.server.gateway.request(
                    self.path,
                    self.headers.get("X-Demo-Persona", "guest"),
                    self.headers.get("X-Demo-Channel", "web"),
                    body,
                )
        except (ValueError, RecursionError):
            if self.path.startswith("/checkout-sessions"):
                status, result = failure(
                    400, "invalid", "Send unambiguous headers and a small JSON body."
                )
            else:
                status, result = 400, {"error": "small_json_object_required"}
        data = json.dumps(result).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    from .personalized import main

    main()
