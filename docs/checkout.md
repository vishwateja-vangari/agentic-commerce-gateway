# Try the 2 UCP checkout operations

Can the retailer still sell the exact outfit the shopper approved? Run the [client](../lab/checkout.py) from the repository root with Python 3.13. It starts a temporary HTTP server on 127.0.0.1, uses the [recorded feature releases](../evidence/discovery/online.csv) and closes the server when it finishes. The demo needs no packages, account or credentials.

```sh
python3 -m lab.checkout
python3 -m lab.checkout --json
python3 -m unittest discover -s tests -p 'test_checkout.py' -v
```

The [11 archived UCP exchanges](../evidence/checkout.json) include headers, request body hashes, JSON bodies, HTTP status and the exact results. This recording starts with item IDs. It predates the retailer quote header. The new handoff and regression cases have not been run. The current client records only the 2 UCP operations in its JSON trace and omits the preceding retailer quote requests. The client uses 2 independent stores so the first purchase doesn't consume the second shopper’s last fitting slot.

| Calls | Test | Expected result |
| --- | --- | --- |
| 1–3 | Create $299 wool checkout, complete it, duplicate completion | 201 ready, then 200 completed twice with the same order ID |
| 4–5 | Open another wool checkout and raise the threshold to 95% | 201 ready, then 200 canceled with an explanation and no order |
| 6–8 | Open a fresh $309 linen checkout and simulate approval | 201 ready, then 200 completed twice with a new order ID |
| 9 | Repeat the canceled completion | 200 with the original cancellation |
| 10 | Request a basket the retailer can no longer offer | 200 with `ucp.status: error`, a message and no checkout |
| 11 | Reuse the original create key with the items reordered | 409 protocol conflict |

**HTTP 200 alone never confirms a purchase.** The client looks for checkout status `completed` and an order ID. A changed or expired offer ends this fixed basket with `status: canceled` and an explanatory message. The retailer cannot silently substitute another outfit. The payment instrument and the decision to approve the replacement are both scripted.

## How the retailer decides

The [checkout handler](../app/checkout.py) implements a local subset of the [UCP 2026-08-25 checkout REST binding](https://ucp.dev/2026-08-25/specification/shopping/checkout/rest/). The client first requests a quote through the retailer’s assistant channel. The example uses Member A, ZIP 60601, a 5-mile radius, a $350 cap and a 4 pm to 7 pm window. MCP remains read-only. A hold and a checkout are independent alternatives.

1. **Review the retailer quote.** `POST /v1/quotes` returns a `quote_id`, items, store, total and appointments. The gateway retains the request, offer and line prices. The demo client checks the selected terms against its scripted choice.
2. **Create a checkout.** Send `POST /checkout-sessions` with 3 item IDs, quantity 1 each and the retailer’s `X-Retailer-Quote-Id` header. This private header is specific to this integration. The [gateway](../app/checkout.py) recalculates the offer using the original shopper constraints. A match returns HTTP 201, `ready_for_complete`, USD amounts in cents and the remaining time on the original 90-second quote. Nothing is reserved.
3. **Complete the purchase.** Send `POST /checkout-sessions/{id}/complete` with the test instrument. The gateway locks the feature revision and rechecks the persisted terms inside a SQLite transaction. A change in revision, store, selected items, line prices, total or appointments cancels checkout. On success it deducts the 3 units, books 30 fitting minutes and 60 tailoring minutes, and records the order and receipt together. A database failure rolls everything back.

If pickup changes from 6:30 pm to 6:45 pm before creation, the retailer requires a fresh quote even when the deadline is 7 pm. A missing or malformed reference returns HTTP 400. An unknown, expired, wrong-member or changed quote returns HTTP 200 with `ucp.status: error` and no checkout ID. A client must present the revised terms and obtain approval again. Shopper approval is scripted in this demo.

Unopened quotes live in memory. A server restart requires a new quote for a new checkout. Created sessions persist the shopper constraints with the offer. Older sessions missing those constraints cannot complete a new sale.

## Duplicate requests and expiry

Use UUID v4 values for `Request-Id` and `Idempotency-Key`. Give each attempt a fresh request ID. An exact retry with the same key returns the saved result. The key is scoped to the client and operation. The gateway compares the path and a SHA-256 digest of the exact body bytes, prefixed at creation by the quote ID and a null separator. A different quote ID, item order, whitespace or checkout path under the same key returns HTTP 409. The trace’s `body_sha256` covers only the body.

The [UCP idempotency requirements](https://ucp.dev/2026-08-25/specification/signatures/) specify at least 24 hours of storage. The standalone server keeps successful operations and business outcomes for 48 hours. A duplicate create after 90 seconds can recover the original 201 with its original expiry. It cannot renew the checkout. A new completion on an expired checkout returns a cancellation. Storage failure returns HTTP 503 and rolls back changes. The [tests](../tests/test_checkout.py) exercise restart, expiry, changed prices, lost stock, lost appointment slots and forced database failures.

The deliberate duplicates test the server. A platform recovering a lost response should first follow [UCP's Get Checkout guidance](https://ucp.dev/2026-08-25/specification/shopping/checkout/). This 2-operation prototype omits Get Checkout and lost-response recovery.

## Check the JSON against the specification

This optional step needs [uv](https://docs.astral.sh/uv/), curl and network access on first use. It reads the saved trace locally and downloads pinned schemas from ucp.dev into the ignored `.local/ucp` directory. It doesn't send the trace anywhere.

```sh
uv run --python 3.13 --no-project --with jsonschema==4.26.0 python -m lab.validate_checkout
python3 -m lab.checkout --json > .local/my-checkout.json
uv run --python 3.13 --no-project --with jsonschema==4.26.0 python -m lab.validate_checkout .local/my-checkout.json
```

The [checker](../lab/validate_checkout.py) applies the `ucp_request` field annotations for create and complete to the [checkout schema](https://ucp.dev/2026-08-25/schemas/shopping/checkout.json) and its nested item schemas. It checks the checkout and [error](https://ucp.dev/2026-08-25/schemas/common/types/error_response.json) response shapes, the HTTP status for each outcome, order presence and duplicate behavior. A matching schema alone cannot establish protocol conformance.

## What this demo leaves out

Keep the server on loopback. The fixture uses plain HTTP, an unsigned `UCP-Agent` profile string and example URLs. These identify test data and provide no authentication. The test instrument represents simulated approval. Never supply actual payment or customer data. The standalone `python3 -m app.server` uses `.local/store.sqlite3` for the synthetic store, sessions, orders and duplicate records. It stops accepting new operations at 4,096 active replay records instead of evicting unexpired results. The self-contained lab client and tests use disposable stores.

The prototype omits discovery, catalog access, account linking, capability negotiation, transport security, message signatures, real payments, fulfillment extensions and order tracking. Store and appointment details stay inside the retailer. There is no hosted assistant connection or claim of full UCP conformance.
