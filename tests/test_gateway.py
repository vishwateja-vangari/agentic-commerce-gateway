import unittest
from unittest.mock import patch

from app import gateway
from app.server import Gateway


class GatewayTest(unittest.TestCase):
    def setUp(self):
        self.db = gateway.database()
        self.addCleanup(self.db.close)
        self.now = 1
        self.api = Gateway(self.db, lambda: self.now)

    def q(self, p="member", ch="web", **body):
        return self.api.request("/v1/quotes", p, ch, body)

    def hold(self, q, p="member", ch="web", confirm=True):
        return self.api.request(
            "/v1/holds", p, ch, {"quote_id": q["quote_id"], "confirm": confirm}
        )

    def test_brief(self):
        q = self.q()[1]
        self.assertEqual(
            (
                q["look"],
                q["store"],
                q["fitting"],
                q["hem"],
                q["ready"],
                q["total_cents"],
            ),
            ("C", 3, 990, 1050, 1110, 29900),
        )
        self.assertEqual(q["items"], ["T3-34x32", "S3-M", "BT3-16"])

    def test_guest_and_consent(self):
        self.assertEqual(self.q("guest")[1]["status"], "ask_jacket_and_sizes")
        self.assertEqual(
            self.q("guest", jacket="burgundy")[1]["status"], "ask_jacket_and_sizes"
        )
        self.assertEqual(self.q("guest", benefit=True)[0], 400)
        self.assertEqual(self.q("standard")[1]["status"], "no_complete_offer")
        self.assertEqual(self.q("standard", cap_cents=35400)[1]["fee_cents"], 5500)

    def test_sizes(self):
        self.assertEqual(self.q(sizes="36x30/M/16")[1]["status"], "verify_sizes")
        self.assertEqual(self.q(jacket="tan")[1]["status"], "verify_store_range")
        self.assertEqual(
            self.q(fit="slim", fabric="linen")[1]["status"], "no_style_match"
        )

    def test_no_blending(self):
        rows = gateway.facts(self.db, "member", gateway.nearby_stores())
        self.assertEqual([r["styles_present"] for r in rows], [1, 1, 1])
        self.assertEqual([r["exact_set"] for r in rows], [0, 1, 1])
        self.assertEqual([r["ready"] for r in rows], [0, 0, 1])

    def test_invalid_input(self):
        for body in [
            {"arrival": True},
            {"deadline": 800},
            {"fit": []},
            {"cap_cents": 1.2},
            {"tier": "member"},
        ]:
            self.assertEqual(self.q(**body)[0], 400)

    def test_boundary(self):
        self.assertEqual(self.q(deadline=1110, cap_cents=29900)[1]["status"], "quoted")
        for body in [{"deadline": 1109}, {"cap_cents": 29899}, {"arrival": 991}]:
            self.assertEqual(self.q(**body)[1]["status"], "no_complete_offer")

    def test_order(self):
        self.db.execute("UPDATE workshop SET hem_start=1019 WHERE store_id=3")
        self.assertEqual(self.q()[1]["status"], "no_complete_offer")
        self.db.execute("UPDATE workshop SET hem_start=1020 WHERE store_id=3")
        self.assertEqual(self.q()[1]["ready"], 1080)

    def test_channels(self):
        quotes = [self.q(ch=ch)[1] for ch in ("web", "mobile", "assistant")]
        self.assertEqual(len({q.pop("quote_id") for q in quotes}), 3)
        self.assertTrue(all(q == quotes[0] for q in quotes))

    def test_confirmation(self):
        q = self.q()[1]
        self.assertEqual(self.hold(q, confirm=False)[0], 400)
        self.assertEqual(self.hold(q, ch="mobile")[0], 403)
        self.assertEqual(self.hold(q, p="standard")[0], 403)
        self.assertEqual(self.hold(self.q(ch="assistant")[1], ch="assistant")[0], 403)

    def test_expiry(self):
        q = self.q()[1]
        self.now += 90
        self.assertEqual(self.hold(q)[0], 409)

    def test_competing_claims(self):
        q = self.q()[1]
        other = self.q(ch="mobile")[1]
        held = self.hold(q)
        self.assertEqual(held[1]["status"], "held")
        self.assertEqual(self.hold(q), held)
        self.assertEqual(self.hold(other, ch="mobile")[0], 409)
        self.assertEqual(
            tuple(
                self.db.execute(
                    "SELECT fit_free,hem_free FROM workshop WHERE store_id=3"
                ).fetchone()
            ),
            (0, 0),
        )

    def change(self, sql):
        q = self.q()[1]
        with self.db:
            self.db.execute(sql)
        self.assertEqual(self.hold(q)[0], 409)
        self.assertEqual(
            self.db.execute(
                "SELECT qty FROM stock WHERE store_id=3 AND sku='BT3-16'"
            ).fetchone()[0],
            1,
        )

    def test_price(self):
        self.change("UPDATE price SET cents=cents+100 WHERE store_id=3 AND sku='S3-M'")

    def test_tailor(self):
        self.change("UPDATE workshop SET hem_free=59 WHERE store_id=3")

    def test_shirt(self):
        self.change("UPDATE stock SET qty=0 WHERE store_id=3 AND sku='S3-M'")

    def test_revision(self):
        q = self.q()[1]
        with patch.object(gateway, "GRAPH", "evening-2"):
            self.assertEqual(self.hold(q)[0], 409)

    def test_missing_data(self):
        self.db.execute("DELETE FROM price WHERE sku='S3-M' AND store_id=1")
        self.assertEqual(self.q()[1]["status"], "verify_store_data")

    def test_rollback(self):
        q = self.q()[1]
        self.db.execute(
            "CREATE TRIGGER reject BEFORE UPDATE ON workshop BEGIN SELECT RAISE(ABORT,'conflict'); END"
        )
        self.assertEqual(self.hold(q), (409, {"status": "recheck"}))
        self.assertEqual(self.q()[1]["status"], "quoted")

    def test_capacity_and_retention(self):
        with patch("app.server.MAX_RECORDS", 1):
            q = self.q()[1]
            self.assertEqual(self.q()[0], 503)
            held = self.hold(q)
            self.now += 100
            self.assertEqual(self.hold(q), held)
            self.now += 200
            self.assertEqual(self.hold(q)[0], 403)
            self.assertEqual((len(self.api.quotes), len(self.api.completed)), (0, 0))

    def test_bow_tie_size(self):
        self.assertEqual(self.q(sizes="34x30/M/17")[1]["status"], "verify_sizes")
        q = self.q()[1]
        with self.db:
            self.db.execute("UPDATE stock SET qty=0 WHERE store_id=3 AND sku='BT3-16'")
        self.assertEqual(self.hold(q)[0], 409)
        remaining = self.db.execute(
            "SELECT sum(qty) FROM stock WHERE store_id=3 AND sku IN ('S3-M','T3-34x32','BT3-17')"
        ).fetchone()[0]
        self.assertEqual(remaining, 3)

    def test_invalid_filter(self):
        for k in ["fit", "fabric"]:
            self.assertEqual(self.q(**{k: None})[0], 400)

    def test_hold_expires_and_restores_exact_minutes_once(self):
        with self.db:
            self.db.execute(
                "UPDATE workshop SET fit_free=45,hem_free=90 WHERE store_id=3"
            )
        q = self.q()[1]
        held = self.hold(q)
        self.assertEqual(held[1]["hold_duration_seconds"], 120)
        self.now += 119
        self.assertEqual(self.hold(q), held)
        self.assertEqual(self.q()[1]["status"], "no_complete_offer")
        self.now += 1
        self.assertEqual(self.hold(q), (409, {"error": "hold_expired"}))
        self.assertEqual(self.q()[1]["status"], "quoted")
        self.assertEqual(
            tuple(
                self.db.execute(
                    "SELECT fit_free,hem_free FROM workshop WHERE store_id=3"
                ).fetchone()
            ),
            (45, 90),
        )
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM holds").fetchone()[0], 0)
        for sku in q["items"]:
            self.assertEqual(
                self.db.execute(
                    "SELECT qty FROM stock WHERE store_id=3 AND sku=?", (sku,)
                ).fetchone()[0],
                1,
            )

    def test_unavailable_store(self):
        q = self.q()[1]
        with patch(
            "app.server.reserve",
            side_effect=gateway.sqlite3.OperationalError("private database details"),
        ):
            self.assertEqual(self.hold(q), (503, {"error": "store_unavailable"}))
        self.assertEqual(self.hold(q)[0], 200)

    def test_expiry_rollback(self):
        q = self.q()[1]
        self.assertEqual(self.hold(q)[0], 200)
        self.now += 120
        self.db.execute(
            "CREATE TRIGGER fail_release BEFORE DELETE ON holds BEGIN SELECT RAISE(ABORT,'conflict'); END"
        )
        self.assertEqual(self.q()[0], 409)
        self.assertEqual(
            self.db.execute(
                "SELECT qty FROM stock WHERE store_id=3 AND sku='S3-M'"
            ).fetchone()[0],
            0,
        )
        self.db.execute("DROP TRIGGER fail_release")
        self.assertEqual(self.q()[1]["status"], "quoted")
