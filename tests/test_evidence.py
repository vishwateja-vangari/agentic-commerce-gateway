import json
import unittest

from app.replay import replay, results
from app.what_if import compare
from lab.audit import ROOT, audit, decision, read
from lab.run import ddl
from lab.store_parity import compare as compare_store_results


class Evidence(unittest.TestCase):
    def test_archive(self):
        self.assertEqual(audit()["statements"], 39)

    def test_databricks_store_export(self):
        decisions = list(replay())
        rows = [
            (str(r["store_id"]), r["tier"], str(int(r["ready"]))) for r in decisions
        ]
        self.assertEqual(compare_store_results(rows, decisions), 2400)
        store, tier, flag = rows[0]
        for bad in (
            rows[1:],
            rows + [rows[0]],
            [(store, tier, str(1 - int(flag))), *rows[1:]],
        ):
            with self.assertRaises(ValueError):
                compare_store_results(bad, decisions)

    def test_no_identifiers(self):
        self.assertNotRegex(
            json.dumps(read("genie.json")),
            r"@[a-z]|https?://|[a-f0-9]{24,}|/Users/|\d{14,}",
        )

    def test_store64(self):
        rows = [r for r in replay() if r["store_id"] == 64]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertTrue(decision(row))
            self.assertFalse(decision(row, True))

    def test_ddl(self):
        self.assertIn(
            ddl("sample_catalog.lab_b"), (ROOT / "docs/measure.sql").read_text()
        )

    def test_matrix(self):
        self.assertEqual(
            results()["correct"], {"generic": 2, "preferences": 7, "personal": 10}
        )

    def test_staffing(self):
        self.assertEqual(compare(), read("what-if.json"))

    def test_public_data(self):
        from app.generate import artifacts

        for name, payload in artifacts():
            self.assertEqual((ROOT / "data" / name).read_bytes(), payload, name)

    def test_original_measure(self):
        self.assertIn(
            ddl("sample_catalog.lab_b").replace("bow_tie_qty", "belt_qty"),
            (ROOT / "evidence/original/measure.sql").read_text(),
        )

    def test_normalized_channel_fixtures(self):
        from app.gateway import database
        from app.server import Gateway

        db = database()
        self.addCleanup(db.close)
        api = Gateway(db)
        for case in read("channels.json"):
            for route in ("web", "mobile", "assistant"):
                status, result = api.request(
                    "/v1/quotes", case["profile"], route, case["input"]
                )
                self.assertEqual(status, 200)
                result.pop("quote_id", None)
                self.assertEqual(result, case[route])

    def test_store_decisions_from_raw_inventory(self):
        """Rebuild look C decisions from the input CSVs without the SQL join."""
        import csv

        def load(name):
            with (ROOT / "data" / f"{name}.csv").open() as f:
                return list(csv.DictReader(f))

        keys = ("T3-34x32", "S3-M", "BT3-16")
        alternate = ("T3-36x32", "S3-L", "BT3-17")
        qty = {(r["store_id"], r["sku"]): int(r["qty"]) for r in load("stock")}
        cents = {(r["store_id"], r["sku"]): int(r["cents"]) for r in load("price")}
        slots = {
            r["store_id"]: {k: int(v) for k, v in r.items()} for r in load("workshop")
        }
        flags = {(r["store_id"], r["tier"]): r for r in load("decisions")}
        self.assertEqual(
            (len(qty), len(cents), len(slots), len(flags)), (7200, 3600, 1200, 2400)
        )
        for row in load("store_checks"):
            store, tier = row["store_id"], row["tier"]
            sold = flags[store, tier]
            w = slots[store]
            available = [qty[store, sku] for sku in keys]
            any_size = all(
                qty[store, k] or qty[store, a] for k, a in zip(keys, alternate)
            )
            self.assertEqual(
                [int(row[k]) for k in ("trouser_qty", "shirt_qty", "bow_tie_qty")],
                available,
            )
            self.assertEqual(int(row["styles_present"]), any_size)
            self.assertEqual(int(sold["exact_set"]), all(available))
            finish = w["hem_start"] + 60
            works = (
                960 <= w["fit_start"] <= w["hem_start"] - 30
                and w["fit_free"] >= 30
                and w["hem_free"] >= 60
                and finish <= 1140
            )
            cost = sum(cents[store, k] for k in keys) + (
                w["public_fee"] if tier == "public" else 0
            )
            self.assertEqual(
                (
                    int(sold["finish_minute"]),
                    int(sold["time_ok"]),
                    int(sold["total_cents"]),
                ),
                (finish, works, cost),
            )
            self.assertEqual(
                int(sold["ready"]), all(available) and works and cost <= 35000
            )

    def test_three_way_comparison(self):
        from lab.run import ordinary_ddl

        observed = audit()
        self.assertEqual(
            (observed["comparison_chats"], observed["comparison_statements"]), (12, 55)
        )
        self.assertIn(
            ordinary_ddl("sample_catalog.lab_c"),
            (ROOT / "docs/ordinary.sql").read_text(),
        )
        self.assertNotRegex(
            json.dumps(read("comparison/genie.json")),
            r"@[a-z]|https?://|[a-f0-9]{24,}|/Users/|\d{14,}",
        )

    def test_ordinary_view_counts(self):
        from app.gateway import database
        from lab.run import ordinary_ddl, totals

        db = database()
        self.addCleanup(db.close)
        rows = list(replay())
        keys = list(rows[0])
        db.execute("CREATE TABLE store_checks (" + ", ".join(keys) + ")")
        db.executemany(
            "INSERT INTO store_checks VALUES (" + ", ".join("?" for _ in keys) + ")",
            [tuple(r[k] for k in keys) for r in rows],
        )
        # Drop Databricks-specific column comments. Execute the original SELECT in SQLite.
        query = (
            ordinary_ddl("main")
            .split(") AS\n", 1)[1]
            .replace("main.store_checks", "store_checks")
        )
        db.execute("CREATE VIEW outfit_service AS " + query)
        result = [[str(v) for v in r] for r in db.execute(totals("main", False))]
        self.assertEqual(result, read("comparison/totals-c.json"))
