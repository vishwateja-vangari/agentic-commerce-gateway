"""Compare actual HTTP web/mobile responses with an MCP client over stdio."""

import argparse
import asyncio
import json
import sys
from http.server import HTTPServer
from threading import Thread
from urllib.request import Request, urlopen

from mcp import Client, StdioServerParameters

from app.gateway import database
from app.server import Gateway, Handler

CASES = {
    "guest": [
        ({}, "ask_jacket_and_sizes"),
        ({"jacket": "burgundy", "sizes": "34x30/M/16"}, "no_complete_offer"),
        ({"jacket": "burgundy", "sizes": "34x30/M/16", "cap_cents": 35400}, "quoted"),
    ],
    "standard": [({}, "no_complete_offer"), ({"cap_cents": 35400}, "quoted")],
    "member": [
        ({}, "quoted"),
        ({"deadline": 1109}, "no_complete_offer"),
        ({"deadline": 1110}, "quoted"),
        ({"cap_cents": 29899}, "no_complete_offer"),
        ({"sizes": "36x30/M/16"}, "verify_sizes"),
        ({"fabric": "linen"}, "verify_store_range"),
        ({"fit": "slim", "fabric": "linen"}, "no_style_match"),
    ],
}


def direct(port, persona, channel, body):
    req = Request(
        f"http://127.0.0.1:{port}/v1/quotes",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Demo-Persona": persona,
            "X-Demo-Channel": channel,
        },
    )
    with urlopen(req, timeout=5) as r:
        return json.load(r)


async def main(radius=False):
    matrix = CASES
    if radius:
        matrix = {
            "member": [
                ({"zip_code": "60601", "radius_miles": n}, status)
                for n, status in [
                    (4, "no_complete_offer"),
                    (5, "quoted"),
                    (6, "quoted"),
                ]
            ]
        }
    rows = []
    with HTTPServer(("127.0.0.1", 0), Handler) as server:

        def serve():
            db = database()
            server.gateway = Gateway(db)
            try:
                server.serve_forever()
            finally:
                db.close()

        thread = Thread(target=serve, daemon=True)
        thread.start()
        try:
            for persona, cases in matrix.items():
                cfg = StdioServerParameters(
                    command=sys.executable,
                    args=[
                        "-m",
                        "app.connector",
                        "--demo-persona",
                        persona,
                        "--port",
                        str(server.server_port),
                    ],
                )
                async with Client(cfg) as client:
                    tools = await client.list_tools()
                    assert [t.name for t in tools.tools] == ["quote_outfit"]
                    assert "member" not in str(tools.tools[0].input_schema)
                    for body, expected in cases:
                        mcp = (
                            await client.call_tool("quote_outfit", body)
                        ).structured_content
                        responses = [
                            direct(server.server_port, persona, k, body)
                            for k in ("web", "mobile")
                        ] + [mcp]
                        assert all(r and r["status"] == expected for r in responses), (
                            responses
                        )
                        if expected == "quoted":
                            assert len({r.pop("quote_id") for r in responses}) == 3
                            assert mcp["total_cents"] == (
                                29900 if persona == "member" else 35400
                            )
                        assert responses[0] == responses[1] == responses[2]
                        if radius:
                            n = body["radius_miles"]
                            assert mcp.get("store") == {4: None, 5: 3, 6: 34}[n]
                        rows.append(
                            {
                                "profile": persona,
                                "input": body,
                                "web": responses[0],
                                "mobile": responses[1],
                                "assistant": responses[2],
                            }
                        )
        finally:
            server.shutdown()
            thread.join()
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--radius", action="store_true", help="Check 4, 5 and 6 miles")
    asyncio.run(main(parser.parse_args().radius))
