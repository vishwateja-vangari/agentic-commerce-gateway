# Follow the shopper's quote

Web, mobile and MCP accept `zip_code` and `radius_miles`. The demo defaults to 60601 and 5 miles for the saved example. It also supports 60614. The synthetic directory accepts a positive radius up to 25 miles and rejects unknown ZIPs. It sorts straight-line distances from the ZIP point and compares the unrounded distance with the inclusive radius. Production callers should confirm the starting point, travel limit and ability to reach the fitting.

The linked member has confirmed 34 × 30 / M / 16 and saved a burgundy velvet dinner jacket. The default brief asks for natural fabric and a relaxed fit. The approved pairing selects look C. Its starting inseam is 32 inches.

| Store | Distance | Requested sizes | Fitting | Hem | Decision |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.9 mi | Shirt missing in M | 4 pm | 5 pm | Cannot supply the complete outfit |
| 2 | 2.4 mi | All available | 5:30 pm | 6:15 pm | Would finish at 7:15 pm |
| 3 | 4.1 mi | All available | 4:30 pm | 5:30 pm | Ready at 6:30 pm if a standard hem is sufficient |

Store 3 charges $55 for the hem, so a guest pays $354. A member with the waiver pays $299. Both amounts include the 3 items and applicable tax. A guest must provide jacket and sizes. An unpriced outfit or unsupported size returns a verification status.

At 4 miles only stores 1 and 2 enter the checks, so the member gets no complete offer. At 6 miles Store 34 (5.6 miles) wins on the earlier pickup time of 6 pm. These [3 searches](../evidence/radius.json) use wool. Store 34 lacks the requested linen sizes. An empty search returns `no_nearby_stores` without querying stock. The gateway reuses the original search at confirmation.

[Try UCP checkout](checkout.md) to create a simulated order from the selected retailer quote and its 3 item IDs. The following hold is an independent website or app operation. Checkout doesn't consume a hold.

## Try a hold

Run `python3 -m app.server --revision 1` and execute this snippet from a second terminal with Python. It uses the last demo slot for 120 seconds. The default revision 2 would return linen for $309.

```python
import json
from urllib.request import Request, urlopen

def post(route, **data):
    request = Request(
        "http://127.0.0.1:8765/v1/" + route,
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json",
                 "X-Demo-Persona": "member", "X-Demo-Channel": "web"},
    )
    with urlopen(request, timeout=5) as response:
        return json.load(response)

q = post("quotes", zip_code="60601", radius_miles=5, cap_cents=35000, deadline=1140)
assert q["store"] == 3 and q["total_cents"] == 29900
choice = dict(quote_id=q["quote_id"], confirm=True)
held = post("holds", **choice)
assert held["items"] == ["T3-34x32", "S3-M", "BT3-16"]
assert post("holds", **choice) == held
print(held)
```

For `POST /v1/holds`, a quote is valid for 90 seconds in the original channel and profile. Missing confirmation returns 400. A wrong profile or channel returns 403. Changed or expired offers and integrity conflicts return 409. Database outages return 503. The [UCP checkout](checkout.md) uses its own response rules.

A successful hold lasts 120 seconds from confirmation. The next request at or after expiry releases the stock and appointments. A retry during the hold returns the original result without extending its duration. After release it returns 409 with `hold_expired`. After 5 minutes from quote issue, the record is discarded and the unknown token returns 403. The demo caps retained quotes at 4,096 and returns 503 at capacity. Restarting the standalone server clears the web and mobile quote cache. SQLite retains reserved units until the hold expires, along with orders and UCP duplicate records.

## Compare the channels

The HTTP headers select guest, standard, member or linen and web, mobile or assistant. To test a guest, specify `"jacket":"burgundy","sizes":"34x30/M/16"` in the quote body. Set cap_cents to 35400 for the public offer. The 12 exact requests and normalized results are in [channels.json](../evidence/channels.json).

For a local MCP host, start the HTTP server and launch `uv run --python 3.13 --no-project --with-requirements requirements-mcp.txt python -m app.connector` from the repository root. Append `--demo-persona member` to simulate a linked member. The model has no argument for setting its own membership. The only tool is quote_outfit.
