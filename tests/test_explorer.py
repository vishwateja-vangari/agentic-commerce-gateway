import json
import re
import unittest
from unittest.mock import patch

from explorer import build


class ExplorerTests(unittest.TestCase):
    def test_offline_page_contains_the_same_figure_and_data(self):
        html = build.PAGE.read_text(encoding="utf-8")
        self.assertEqual(html.count(build.figure()), 1)
        match = re.search(
            r'<script type="application/json" class="fixture">(.*?)</script>', html
        )
        self.assertIsNotNone(match)
        self.assertEqual(json.loads(match[1]), build.fixture())
        self.assertNotRegex(html, r'(?i)(?:src|href)\s*=\s*["\x27](?:https?:|file:|/)')
        self.assertNotRegex(
            html, r"adb-\d+|/Users/|\.azuredatabricks\.net|\.local/|<!-- DATA -->"
        )
        self.assertIn("default-src 'none'", html)

    def test_switching_policy_keeps_purchase_counts(self):
        data = build.fixture()
        self.assertEqual(data["policy"], {"1": 80, "2": 95})
        self.assertEqual(data["fiber"], {"C": 90, "E": 100})
        for profile, wool, linen in [("member", 3, 1), ("linen", 1, 3)]:
            for revision, eligible in [("1", 1), ("2", 0)]:
                scores = data["scores"]
                self.assertEqual(scores[profile + revision + "C"], [eligible, wool])
                self.assertEqual(scores[profile + revision + "E"], [1, linen])

    def test_stores_and_fees(self):
        data = build.fixture()
        self.assertEqual(data["distances"], {"1": 0.9, "2": 2.4, "3": 4.1})
        self.assertEqual(len(data["decisions"]), 6)
        for key, row in data["decisions"].items():
            inputs = data["checks"][key]
            self.assertEqual(
                row["total_cents"], inputs["apparel_cents"] + inputs["fee_cents"]
            )
            self.assertEqual(row["ready"], int(key == "member3"))
        self.assertEqual(data["decisions"]["member1"]["exact_set"], 0)
        self.assertEqual(data["decisions"]["member2"]["finish_minute"], 1155)
        self.assertEqual(data["decisions"]["member3"]["total_cents"], 29900)
        self.assertEqual(data["decisions"]["public3"]["total_cents"], 35400)

    def test_incomplete_or_duplicate_evidence_fails_the_build(self):
        rows = [{"candidate": "C", "pct": "90"}]
        for invalid in [rows, rows * 2]:
            with (
                patch("explorer.build.csv.DictReader", return_value=invalid),
                self.assertRaises(ValueError),
            ):
                build.subset("data/fibers.csv", ("candidate",), (("C", "E"),), ("pct",))
