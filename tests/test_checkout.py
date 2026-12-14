"""UCP fixture boundaries, stale offers, competing checkouts and failure recovery."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from app.personalized import Snapshot, archive, local_store
from app.server import Gateway
from lab.checkout import APPROVE, LINEN, WOOL, basket, run

CREATE = "/checkout-sessions"
HEADERS = {
    "UCP-Agent": 'profile="https://platform.example/.well-known/ucp"',
    "Request-Id": str(uuid4()),
    "Idempotency-Key": str(uuid4()),
}


class CheckoutTest(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.keys = {}
        self.quote_ids = {}
        self.db = local_store()
        self.addCleanup(self.db.close)
        self.features = Snapshot(clock=lambda: self.now)
        self.features.activate(archive(1, "online"), 1)
        self.api = Gateway(self.db, lambda: self.now, features=self.features)

    def post(self, path=CREATE, body=None, key="first"):
        return self.raw(
            path, json.dumps(basket(WOOL) if body is None else body).encode(), key
        )

    def remember_quote(self, key, **brief):
        _, offer = self.api.request("/v1/quotes", "member", "assistant", brief)
        # An unavailable store can't issue a quote. A well-formed unknown
        # reference lets the unavailable-create case reach the handler.
        self.quote_ids[key] = offer.get("quote_id", "x" * 24)
        return offer

    def raw(self, path, raw, key):
        headers = {
            **HEADERS,
            "Request-Id": str(uuid4()),
            "Idempotency-Key": self.keys.setdefault(key, str(uuid4())),
        }
        if path == CREATE:
            if key not in self.quote_ids:
                self.remember_quote(key)
            headers["X-Retailer-Quote-Id"] = self.quote_ids[key]
        return self.api.checkout_request(path, headers, raw)

    def canceled(self, result, reason="offer_changed"):
        http, data = result
        self.assertEqual(http, 200)
        self.assertEqual(data["ucp"]["status"], "success")
        self.assertEqual(data["status"], "canceled")
        self.assertEqual(data["messages"][0]["code"], reason)
        self.assertNotIn("order", data)

    def start(self, key="first"):
        code, session = self.post(key=key)
        self.assertEqual(code, 201)
        return CREATE + "/" + session["id"] + "/complete"

    def state(self):
        return (
            tuple(
                r[0]
                for r in self.db.execute(
                    "SELECT qty FROM stock WHERE store_id=3 AND sku IN (?,?,?) ORDER BY sku",
                    WOOL,
                )
            ),
            tuple(
                self.db.execute(
                    "SELECT fit_free,hem_free FROM workshop WHERE store_id=3"
                ).fetchone()
            ),
            self.db.execute("SELECT count(*) FROM orders").fetchone()[0],
        )

    def test_order_consumes_resources_once_even_after_hold_timeout(self):
        before = self.state()
        path = self.start()
        self.assertEqual(self.state(), before)
        self.assertEqual(path, self.start())
        response = self.post(path, APPROVE, "pay")
        self.assertEqual(response[0], 200)
        self.assertTrue(response[1]["order"]["id"])
        self.assertEqual(self.state(), ((0, 0, 0), (0, 0), 1))
        self.now = 300
        self.assertEqual(self.post(path, APPROVE, "pay"), response)
        self.assertEqual(self.post(path, APPROVE, "new-key"), response)
        self.assertEqual(self.state(), ((0, 0, 0), (0, 0), 1))

    def test_pickup_change_before_create_requires_another_quote(self):
        for deadline in (1110, 1140):
            offer = self.remember_quote(str(deadline), deadline=deadline)
            self.assertEqual(offer["ready"], 1110)
        with self.db:
            self.db.execute("UPDATE workshop SET hem_start=1065 WHERE store_id=3")
        before = self.state()
        for key in ("1110", "1140"):
            status, result = self.post(key=key)
            self.assertEqual((status, result["ucp"]["status"]), (200, "error"))
            self.assertNotIn("id", result)
        self.assertEqual(self.state(), before)
        revised = self.remember_quote("later", deadline=1140)
        self.assertEqual(revised["ready"], 1125)
        self.assertEqual(self.post(key="later")[0], 201)

    def test_original_radius_survives_both_checkout_steps(self):
        offer = self.remember_quote("wider", radius_miles=6, deadline=1080)
        self.assertEqual((offer["store"], offer["ready"]), (34, 1080))
        path = self.start("wider")
        self.assertEqual(self.post(path, APPROVE, "pay")[1]["status"], "completed")

    def test_item_price_changes_before_create_even_when_total_is_unchanged(self):
        self.remember_quote("first")
        with self.db:
            self.db.execute(
                "UPDATE price SET cents=cents+CASE sku WHEN 'S3-M' THEN 100 ELSE -100 END "
                "WHERE store_id=3 AND sku IN ('S3-M','BT3-16')"
            )
        self.assertEqual(self.post()[1]["ucp"]["status"], "error")

    def test_creation_requires_original_member_quote_and_binds_retry(self):
        raw = json.dumps(basket(WOOL)).encode()
        self.assertEqual(self.api.checkout_request(CREATE, HEADERS, raw)[0], 400)
        _, other = self.api.request("/v1/quotes", "linen", "assistant", {})
        self.quote_ids["other"] = other["quote_id"]
        self.assertEqual(
            self.post(body=basket(LINEN), key="other")[1]["ucp"]["status"], "error"
        )
        self.start()
        self.remember_quote("first")
        self.assertEqual(self.post()[0], 409)

    def test_checkout_does_not_extend_quote_lifetime(self):
        self.remember_quote("first")
        self.now = 80
        path = self.start()
        self.now = 90
        self.canceled(self.post(path, APPROVE, "pay"), "expired")
        self.quote_ids["expired"] = self.quote_ids["first"]
        self.assertEqual(self.post(key="expired")[1]["ucp"]["status"], "error")

    def test_key_conflicts_and_competing_baskets(self):
        a, b = self.start(), self.start("other")
        self.assertEqual(self.post(body=basket(LINEN))[0], 409)
        self.assertEqual(self.post(a, APPROVE, "pay")[0], 200)
        self.assertEqual(self.post(b, APPROVE, "pay")[0], 409)
        self.canceled(self.post(b, APPROVE, "second"))
        self.assertEqual(self.state()[-1], 1)

    def test_retailer_hold_blocks_sale_then_expires(self):
        path = self.start()
        status, quote = self.api.request("/v1/quotes", "member", "web", {})
        self.assertEqual(status, 200)
        status, hold = self.api.request(
            "/v1/holds",
            "member",
            "web",
            {"quote_id": quote["quote_id"], "confirm": True},
        )
        self.assertEqual(status, 200)
        self.canceled(self.post(path, APPROVE, "pay"))
        self.assertEqual(self.state()[-1], 0)
        self.now = hold["hold_duration_seconds"]
        fresh = self.start("fresh")
        self.assertEqual(self.post(fresh, APPROVE, "approved-again")[0], 200)
        self.assertEqual(self.state(), ((0, 0, 0), (0, 0), 1))

    def test_expired_feature_snapshot_blocks_unexpired_session(self):
        self.now = 890
        path = self.start()
        self.now = 900
        self.canceled(self.post(path, APPROVE, "pay"))
        self.assertEqual(self.state()[-1], 0)

    def test_expired(self):
        path = self.start()
        self.now = 90
        self.canceled(self.post(path, APPROVE, "pay"), "expired")
        self.now = 91
        self.assertEqual(path, self.start())
        self.canceled(self.post(path, APPROVE, "another"), "expired")
        self.assertEqual(self.state()[-1], 0)

    def test_client_cannot_override_offer(self):
        for body in (
            {},
            [],
            basket(WOOL[:2]),
            basket(WOOL[:2] + WOOL[:1]),
            basket(["unknown", *WOOL[1:]]),
            {**basket(WOOL), "currency": "USD"},
            {**basket(WOOL), "tier": "member"},
        ):
            self.assertEqual(self.post(body=body)[0], 400)
        for qty in (True, 0, 2, "1", 1.0):
            body = basket(WOOL)
            body["line_items"][0]["quantity"] = qty
            self.assertEqual(self.post(body=body)[0], 400)
        body = basket(WOOL)
        body["line_items"][0]["item"]["price"] = 1
        self.assertEqual(self.post(body=body)[0], 400)
        status, body = self.post(body=basket(LINEN))
        self.assertEqual((status, body["ucp"]["status"]), (200, "error"))
        self.assertNotIn("id", body)

    def test_missing_and_unsupported_headers(self):
        for name in HEADERS:
            headers = HEADERS.copy()
            del headers[name]
            self.assertIn(
                self.api.checkout_request(CREATE, headers, b"{}")[0], (400, 403)
            )
        for override in (
            {"UCP-Agent": "other"},
            {"X-Demo-Channel": "assistant"},
            {"X-Demo-Persona": "guest"},
        ):
            self.assertEqual(
                self.api.checkout_request(CREATE, {**HEADERS, **override}, b"{}")[0],
                403,
            )

    def test_only_test_approval_accepted(self):
        path = self.start()
        for body in (
            {},
            [],
            {"payment": {"instruments": []}},
            {**APPROVE, "extra": "value"},
        ):
            self.assertEqual(self.post(path, body, "pay")[0], 400)
        for change in (
            {"type": "card"},
            {"selected": 1},
            {"credential": {}},
            {"id": "other"},
        ):
            item = {**APPROVE["payment"]["instruments"][0], **change}
            self.assertEqual(
                self.post(path, {"payment": {"instruments": [item]}}, "pay")[0], 400
            )
        status, missing = self.post(CREATE + "/chk_unknown/complete", APPROVE, "pay")
        self.assertEqual((status, missing["messages"][0]["code"]), (200, "not_found"))
        self.assertEqual(self.state()[-1], 0)

    def test_changed_facts(self):
        for update in (
            "UPDATE price SET cents=cents+100 WHERE store_id=3 AND sku='S3-M'",
            "UPDATE price SET cents=cents+CASE sku WHEN 'S3-M' THEN 100 ELSE -100 END WHERE store_id=3 AND sku IN ('S3-M','BT3-16')",
            "UPDATE stock SET qty=0 WHERE store_id=3 AND sku='S3-M'",
            "UPDATE workshop SET hem_free=0 WHERE store_id=3",
            "UPDATE workshop SET fit_start=fit_start+5 WHERE store_id=3",
        ):
            with self.subTest(update=update):
                path = self.start(update)
                self.db.execute(update)
                self.db.commit()
                before = self.state()
                self.canceled(self.post(path, APPROVE, update))
                self.assertEqual(self.state(), before)
                self.db.execute(
                    "UPDATE price SET cents=CASE sku WHEN 'S3-M' THEN 8900 ELSE 6500 END WHERE store_id=3 AND sku IN ('S3-M','BT3-16')"
                )
                self.db.execute(
                    "UPDATE stock SET qty=1 WHERE store_id=3 AND sku='S3-M'"
                )
                self.db.execute(
                    "UPDATE workshop SET hem_free=60,fit_start=990 WHERE store_id=3"
                )
                self.db.commit()

    def test_switch_does_not_substitute_linen(self):
        path = self.start()
        self.features.activate(archive(2, "online"), 2)
        self.canceled(self.post(path, APPROVE, "pay"))
        self.assertEqual(self.state()[-1], 0)
        self.assertEqual(self.post(body=basket(LINEN), key="linen")[0], 201)

    def test_rollback_then_retry(self):
        path = self.start()
        before = self.state()
        self.db.execute(
            "CREATE TRIGGER reject BEFORE INSERT ON orders BEGIN SELECT RAISE(ABORT,'conflict'); END"
        )
        self.assertEqual(self.post(path, APPROVE, "pay")[0], 503)
        self.assertEqual(self.state(), before)
        self.db.execute("DROP TRIGGER reject")
        self.assertEqual(self.post(path, APPROVE, "pay")[0], 200)

    def test_raw_body_including_whitespace_and_order(self):
        path = self.start()
        self.assertEqual(self.post(body=basket(WOOL[::-1]))[0], 409)
        self.assertEqual(
            self.raw(CREATE, json.dumps(basket(WOOL)).encode() + b" ", "first")[0], 409
        )
        receipt = self.post(path, APPROVE, "pay")
        self.assertEqual(
            self.raw(path, json.dumps(APPROVE, indent=1).encode(), "pay")[0], 409
        )
        self.assertEqual(self.post(path, APPROVE, "pay"), receipt)
        self.assertEqual(self.state()[-1], 1)

    def test_persistent_replay_after_restart_and_expired_offer(self):
        with TemporaryDirectory() as directory:
            file = Path(directory) / "store.sqlite3"
            first = local_store(file)
            try:
                self.api = Gateway(first, lambda: self.now, features=self.features)
                initial = self.post()
                path = self.start()
                receipt = self.post(path, APPROVE, "paid")
                missing = self.post(key="after-sale")
            finally:
                first.close()
            self.now = 24 * 60 * 60 + 1
            second = local_store(file)
            try:
                self.api = Gateway(second, lambda: self.now, features=self.features)
                self.assertEqual(self.post(), initial)
                self.assertEqual(self.post(path, APPROVE, "paid"), receipt)
                self.assertEqual(self.post(key="after-sale"), missing)
                self.assertEqual(
                    second.execute("SELECT count(*) FROM orders").fetchone()[0], 1
                )
                self.assertEqual(
                    second.execute(
                        "SELECT qty FROM stock WHERE store_id=3 AND sku='S3-M'"
                    ).fetchone()[0],
                    0,
                )
            finally:
                second.close()

    def test_unavailable_create_replay_and_retention(self):
        first = self.post(body=basket(LINEN))
        self.assertEqual(first[1]["ucp"]["status"], "error")
        self.now = 48 * 60 * 60 - 1
        self.features.activate(archive(2, "online"), 2)
        self.assertEqual(self.post(body=basket(LINEN)), first)
        self.now += 1
        self.remember_quote("first")
        self.assertEqual(self.post(body=basket(LINEN))[0], 201)

    def test_cancellation_survives_price_reversal(self):
        path = self.start()
        for cents in [8999, 8900]:
            with self.db:
                self.db.execute(
                    "UPDATE price SET cents=? WHERE store_id=3 AND sku='S3-M'", (cents,)
                )
            self.canceled(self.post(path, APPROVE, str(cents)))
        self.assertEqual(self.state()[-1], 0)

    def test_replay_write_failure_rolls_back_sale(self):
        path = self.start()
        before = self.state()
        self.db.execute(
            "CREATE TRIGGER fail BEFORE INSERT ON ucp_replays BEGIN SELECT RAISE(ABORT,'full'); END"
        )
        self.assertEqual(self.post(path, APPROVE, "pay")[0], 503)
        self.assertEqual(self.state(), before)
        self.db.execute("DROP TRIGGER fail")
        self.assertIn("order", self.post(path, APPROVE, "pay")[1])

    def test_full_replay_store_keeps_previous_outcomes(self):
        self.api.checkout.capacity = 1
        first = self.post()
        self.assertEqual(self.post(key="different")[0], 503)
        self.assertEqual(self.post(), first)

    def test_invalid_identifiers_are_rejected(self):
        for name in ("Request-Id", "Idempotency-Key"):
            headers = {**HEADERS, name: "short"}
            self.assertEqual(self.api.checkout_request(CREATE, headers, b"{}")[0], 400)

    def test_http_and_recorded_trace(self):
        for events in (run(), json.loads(Path("evidence/checkout.json").read_text())):
            self.assertEqual(
                [e["status"] for e in events],
                [201, 200, 200, 201, 200, 201, 200, 200, 200, 200, 409],
            )
            self.assertEqual(
                events[4]["response"]["messages"][0]["code"], "offer_changed"
            )
            self.canceled((events[4]["status"], events[4]["response"]))
            self.assertEqual(events[8]["response"], events[4]["response"])
            self.assertEqual(events[9]["response"]["ucp"]["status"], "error")
            self.assertEqual(events[10]["response"]["code"], "idempotency_conflict")
            for i, price in ((0, 29900), (5, 30900)):
                create, complete, retry = events[i : i + 3]
                self.assertEqual(
                    complete["path"],
                    CREATE + "/" + create["response"]["id"] + "/complete",
                )
                self.assertEqual(complete["response"]["totals"][-1]["amount"], price)
                self.assertEqual(complete["response"], retry["response"])
                self.assertEqual(
                    complete["headers"]["Idempotency-Key"],
                    retry["headers"]["Idempotency-Key"],
                )
