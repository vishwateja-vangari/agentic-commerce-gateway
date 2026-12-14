import csv
import json
import unittest
from pathlib import Path

from app.personalized import Snapshot, archive, local_store, validate
from app.server import Gateway
from lab.benchmark import summarize
from lab.discovery import FABRICS, HISTORY

DATA = Path(__file__).resolve().parents[1] / "evidence/discovery"


class Discovery(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.cache = Snapshot(clock=lambda: self.now)
        self.db = local_store()
        self.addCleanup(self.db.close)
        self.api = Gateway(self.db, clock=lambda: self.now, features=self.cache)

    def activate(self, v):
        self.cache.activate(archive(v, "online"), v)

    def offer(self, persona="member", **opts):
        return self.api.request("/v1/quotes", persona, "web", opts)[1]

    def test_raw_rows(self):
        for v, minimum in ((1, 80), (2, 95)):
            actual = validate(archive(v, "online"), v)
            self.assertEqual(actual, validate(archive(v, "sql"), v))
            self.assertEqual(actual, validate(archive(v, "metric"), v))
            for (p, c), (eligible, score) in actual.items():
                self.assertEqual(eligible, int(FABRICS[c] >= minimum))
                wool, linen = HISTORY[p]
                self.assertEqual(
                    score, wool if c in ("B", "C", "D") else linen if c == "E" else 0
                )

    def test_no_partial_or_reordered_release(self):
        self.activate(1)
        rows = archive(2)
        for bad in [rows[1:], rows + [rows[0]], archive(1)]:
            with self.assertRaises(ValueError):
                self.cache.activate(bad, 2)
            self.assertEqual(self.offer()["feature_revision"], 1)
        self.activate(2)
        with self.assertRaises(ValueError):
            self.activate(1)
        rows[0][-1] = "99"
        with self.assertRaises(ValueError):
            self.cache.activate(rows, 2)

    def test_expired(self):
        self.assertEqual(self.offer()["status"], "verify_policy")
        self.activate(1)
        self.now = 900
        self.assertEqual(self.offer()["status"], "verify_policy")

    def test_hard_limits(self):
        self.activate(1)
        self.assertEqual(self.offer()["look"], "C")
        self.assertEqual(self.offer("linen")["look"], "E")
        self.assertEqual(self.offer("linen", cap_cents=30000)["look"], "C")
        self.assertEqual(self.offer("standard")["status"], "no_complete_offer")
        self.activate(2)
        self.assertEqual(self.offer()["total_cents"], 30900)
        self.assertEqual(self.offer(cap_cents=30000)["status"], "no_complete_offer")
        self.assertEqual(self.offer(deadline=1109)["status"], "no_complete_offer")
        self.assertEqual(self.offer(feature_revision=1)["error"], "unknown_input")

    def test_sold_out(self):
        self.activate(1)
        self.db.execute("update stock set qty=0 where sku='T3-34x32'")
        self.assertEqual(self.offer()["look"], "E")
        self.db.execute("update stock set qty=0 where sku='BT3-16'")
        self.assertEqual(self.offer()["status"], "no_complete_offer")

    def test_hold_after_change(self):
        self.activate(1)
        old = self.offer()
        self.activate(2)

        def hold(q):
            return self.api.request(
                "/v1/holds",
                "member",
                "web",
                {"quote_id": q["quote_id"], "confirm": True},
            )

        self.assertEqual(hold(old), (409, {"status": "recheck"}))
        self.assertEqual(hold(self.offer())[1]["status"], "held")

    def test_evidence(self):
        with (DATA / "timings.csv").open() as f:
            reader = csv.reader(f)
            next(reader)
            timings = list(reader)
        self.assertEqual(
            summarize(timings), json.loads((DATA / "latency.json").read_text())
        )
        answers = json.loads((DATA / "genie.json").read_text())
        self.assertEqual(answers[0]["question"], answers[1]["question"])
        self.assertNotRegex(json.dumps(answers), r"https?://|/Users/|@|[a-f0-9]{24,}")
        for r in json.loads((DATA / "switch.json").read_text())["releases"]:
            self.activate(r["revision"])
            q = self.offer()
            del q["quote_id"]
            for channel in ("web", "mobile", "assistant"):
                self.assertEqual(q, r["channels"][channel])

    def test_same_data_cannot_extend_freshness(self):
        self.activate(1)
        self.now = 899
        self.activate(1)
        self.now = 900
        self.assertEqual(self.offer()["status"], "verify_policy")
        self.activate(2)
        self.assertEqual(self.offer()["feature_revision"], 2)

    def test_fractional_features_rejected(self):
        for col, value in [(2, 1.9), (3, True), (4, -0.1), (4, None)]:
            batch = archive(1, "online")
            batch[0][col] = value
            with self.assertRaises(ValueError):
                self.cache.activate(batch, 1)

    def test_hold_checks_current_provider_even_when_outfit_is_same(self):
        self.activate(1)
        old = self.offer("linen")
        self.api.features = Snapshot()
        self.api.features.activate(archive(2), 2)
        current = self.offer("linen")
        self.assertEqual(current["items"], old["items"])
        self.assertEqual(
            self.api.request(
                "/v1/holds",
                "linen",
                "web",
                {"confirm": True, "quote_id": old["quote_id"]},
            ),
            (409, {"status": "recheck"}),
        )

    def test_expired_policy_blocks_still_valid_quote(self):
        self.activate(1)
        self.now = 890
        old = self.offer()
        self.now = 900
        self.assertEqual(
            self.api.request(
                "/v1/holds",
                "member",
                "web",
                {"confirm": True, "quote_id": old["quote_id"]},
            ),
            (409, {"status": "recheck"}),
        )
