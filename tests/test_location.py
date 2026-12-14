import json
import math
import unittest
from pathlib import Path
from unittest.mock import patch

from app import gateway
from app.location import nearby_stores
from app.personalized import Snapshot, archive, local_store
from app.server import Gateway


class LocationTests(unittest.TestCase):
    def setUp(self):
        self.db = local_store()
        self.addCleanup(self.db.close)
        self.features = Snapshot()
        self.features.activate(archive(1), 1)
        self.api = Gateway(self.db, features=self.features)

    def request(self, **body):
        return self.api.request("/v1/quotes", "member", "web", body)

    def test_inclusive_boundary_and_zip_change(self):
        stores = nearby_stores("60601", 5)
        self.assertEqual(list(stores), [1, 2, 3])
        self.assertEqual([round(x, 1) for x in stores.values()], [0.9, 2.4, 4.1])
        self.assertIn(3, nearby_stores("60601", stores[3]))
        self.assertNotIn(3, nearby_stores("60601", math.nextafter(stores[3], 0)))
        self.assertEqual(list(nearby_stores("60614", 5)), [1, 34, 3])
        self.assertEqual(self.request(zip_code="60614", radius_miles=5)[1]["store"], 34)

    def test_filter_before_inventory(self):
        with patch("app.gateway.facts", wraps=gateway.facts) as facts:
            self.assertEqual(
                self.request(radius_miles=0.5)[1]["status"], "no_nearby_stores"
            )
            facts.assert_not_called()
            self.assertEqual(
                self.request(radius_miles=4)[1]["status"], "no_complete_offer"
            )
            for call in facts.call_args_list:
                self.assertEqual(list(call.args[2]), [1, 2])
        self.assertEqual(self.request(radius_miles=5)[1]["ready"], 1110)
        self.assertEqual(self.request(radius_miles=6)[1]["ready"], 1080)
        self.features.activate(archive(2), 2)
        self.assertEqual(self.request(radius_miles=6)[1]["store"], 3)

    def test_invalid_area(self):
        for radius in [None, False, math.nan, math.inf, "5", 0, -1, 26]:
            self.assertEqual(
                self.request(radius_miles=radius), (400, {"error": "invalid_radius"})
            )
        for code in ["00000", "6060", 60601, None, []]:
            self.assertEqual(
                self.request(zip_code=code), (400, {"error": "unsupported_zip"})
            )

    def test_hold_preserves_search(self):
        quote = self.request(zip_code="60601", radius_miles=6)[1]
        self.assertEqual(quote["store"], 34)
        status, held = self.api.request(
            "/v1/holds",
            "member",
            "web",
            {"quote_id": quote["quote_id"], "confirm": True},
        )
        self.assertEqual(status, 200)
        self.assertEqual(held["store"], 34)

    def test_recorded_radius_cases(self):
        path = Path(__file__).resolve().parents[1] / "evidence/radius.json"
        cases = json.loads(path.read_text())
        self.assertEqual([c["input"]["radius_miles"] for c in cases], [4, 5, 6])
        api = Gateway(self.db)
        for case in cases:
            for channel in ("web", "mobile", "assistant"):
                status, quote = api.request(
                    "/v1/quotes", case["profile"], channel, case["input"]
                )
                self.assertEqual(status, 200)
                quote.pop("quote_id", None)
                self.assertEqual(quote, case[channel])
