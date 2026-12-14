"""Exercise the socket boundary with an actual SQLite failure and a retry."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import HTTPServer

from app.gateway import database
from app.server import Gateway
from lab.rollout import Quiet, call


class HoldHTTPTest(unittest.TestCase):
    def test_rollback_sends_json_and_allows_retry(self):
        db = database()
        self.addCleanup(db.close)
        with (
            HTTPServer(("127.0.0.1", 0), Quiet) as server,
            ThreadPoolExecutor(1) as client,
        ):
            server.timeout = 5
            server.gateway = Gateway(db)

            def exchange(**kwargs):
                pending = client.submit(call, server, **kwargs)
                server.handle_request()
                return pending.result(timeout=6)

            q = exchange()
            args = {
                "route": "holds",
                "body": {"quote_id": q["quote_id"], "confirm": True},
            }
            db.execute(
                "CREATE TRIGGER reject BEFORE UPDATE ON workshop BEGIN SELECT RAISE(ABORT,'conflict'); END"
            )
            self.assertEqual(exchange(**args), {"http": 409, "status": "recheck"})
            db.execute("DROP TRIGGER reject")
            self.assertEqual(exchange(**args)["status"], "held")
