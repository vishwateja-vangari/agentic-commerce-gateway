"""Read-only MCP bridge for the local HTTP simulator. One host-selected demo persona."""

import argparse
import json
from urllib.request import Request, urlopen

from mcp.server import MCPServer

from .location import DEFAULT_MILES, DEFAULT_ZIP

mcp = MCPServer("Store service demo")
persona = "guest"
port = 8765


@mcp.tool()
def quote_outfit(
    jacket: str | None = None,
    sizes: str | None = None,
    fit: str = "relaxed",
    fabric: str = "natural",
    cap_cents: int = 35000,
    arrival: int = 960,
    deadline: int = 1140,
    zip_code: str = DEFAULT_ZIP,
    radius_miles: float = DEFAULT_MILES,
) -> dict[str, object]:
    """Quote a party outfit and tailoring. Local minutes, all-in cents, straight-line miles from the ZIP point. Use confirmed sizes only (waist x inseam/shirt/bow tie). No reservations."""
    body = json.dumps(
        {
            "jacket": jacket,
            "sizes": sizes,
            "fit": fit,
            "fabric": fabric,
            "cap_cents": cap_cents,
            "arrival": arrival,
            "deadline": deadline,
            "zip_code": zip_code,
            "radius_miles": radius_miles,
        }
    ).encode()
    req = Request(
        f"http://127.0.0.1:{port}/v1/quotes",
        data=body,
        headers={
            "Content-Type": "application/json",
            "X-Demo-Persona": persona,
            "X-Demo-Channel": "assistant",
        },
    )
    with urlopen(req, timeout=4) as response:
        return json.load(response)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "--demo-persona",
        default="guest",
        choices=("guest", "member", "standard", "linen"),
    )
    cli.add_argument("--port", type=int, default=8765)
    args = cli.parse_args()
    persona, port = args.demo_persona, args.port
    mcp.run(transport="stdio")
