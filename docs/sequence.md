# How Store 3 produces a $299 quote

[Architecture](architecture.png) · [Editable SVG](figures/architecture.svg) · [Try the HTTP request](trace.md)

The demo uses a local shopper MCP server and a separate Genie One MCP server on Databricks. The personalized path reads published eligibility and ranking data. The store replay uses a separate metric view. A shopper never gets warehouse access.

## How discovery changes on a running gateway

```mermaid
sequenceDiagram
    participant J as Release job
    participant U as Unity Catalog metric view
    participant D as Delta features
    participant L as Lakebase
    participant G as Gateway
    participant A as Analyst via Genie One MCP
    J->>U: Evaluate the latest policy by profile and look
    U-->>D: Eligibility and kept purchases with revision
    J->>D: Compare all 40 rows against plain SQL
    J->>L: Trigger feature publication from Delta
    G->>L: Read the new revision
    L-->>G: Complete set of feature rows
    G->>G: Validate against export and swap local copy
    Note over G: Existing quotes must pass a revision check
    A->>U: Which looks qualify under this revision?
    U-->>A: C and E at 80%, E at 95% for the example pair
```

[Replay the measured switch](discovery.md). The following sequence shows revision 1. At revision 2 the same shopper receives look E for 30900 cents.

## Request and confirmation

```mermaid
sequenceDiagram
    autonumber
    participant A as Shopping assistant
    participant M as Retail MCP server
    participant G as Retailer gateway
    participant K as Wardrobe graph
    participant S as Store SQL
    participant W as Website or app
    A->>M: tools/call quote_outfit
    M->>G: POST /v1/quotes
    Note over G: Resolve the host-selected profile and benefit
    G->>K: Burgundy dinner jacket, relaxed cut, natural fabric and local scores
    K-->>G: Look C ahead of E, 3 sized SKUs per outfit
    G->>S: Store IDs, SKUs, tier, time window, cap
    S-->>G: Quantities, price, fee, starts, capacity and ready flag
    G-->>M: Quote ID, Store 3, 29900 cents, ready at minute 1110
    M-->>A: Conditional quote, expires in 90 seconds
    Note over A,W: Shopper chooses to continue with the retailer
    W->>G: POST /v1/quotes in retailer session
    G-->>W: Fresh quote after the same checks
    W->>G: POST /v1/holds with the new quote ID and confirm=true
    G->>S: Recompute under a transaction
    alt All terms unchanged
        S-->>G: Reserve all 3 items and both slots
        G-->>W: 200 held for 120 seconds
    else Revision, price, stock or slot changed
        S-->>G: Roll back
        G-->>W: 409 recheck
    end
```

[The connector](../app/connector.py) accepts a jacket, confirmed sizes, fit, fabric, budget and time window. Membership is absent from its tool schema. The demo host selects a synthetic persona. The [gateway](../app/gateway.py) checks a small, in-memory graph of approved pairings. The fixed replay prices look C. The personalized trial adds look E at stores 1–3. Store 3 joins T3-34x32, S3-M and BT3-16 on the same store ID. The quoted 30-inch inseam requires a standard hem, subject to the fitting.

## Checkout from a retailer quote

[Run the local client](checkout.md) to try the 2 UCP calls. The assistant channel supplies a retailer quote before either UCP operation. The client passes its ID in a retailer-specific header. Checkout leaves the separate website hold flow untouched.

```mermaid
sequenceDiagram
    participant C as Local UCP client
    participant G as Retailer gateway
    participant S as SQLite store
    C->>G: POST /v1/quotes on the assistant channel
    G-->>C: Quote ID, Store 3, $299, 6:30 pm pickup, 90 seconds
    Note over C: Review the price, items, store and times
    C->>G: POST /checkout-sessions with 3 item IDs and X-Retailer-Quote-Id
    G->>G: Load the original request and rank with active scores
    G->>S: Check sizes, prices and times against the saved offer
    break Quote expired or terms changed
        G-->>C: 200 error, no session, review a fresh quote
    end
    G-->>C: 201 ready_for_complete, original expiry
    C->>G: POST /checkout-sessions/{id}/complete with test instrument
    alt Key reused with a different payload or checkout path
        G-->>C: 409 protocol conflict
    else Same key, path and request bytes
        G-->>C: Original result, including any cancellation
    else New completion
        G->>S: Recheck with the active feature revision in a transaction
        alt Same offer and session valid
            G->>S: Deduct stock and both slots, save order and duplicate record, commit
            G-->>C: 200 completed with simulated order ID
        else Different offer or expired
            G-->>C: 200 canceled with explanation, no order
        end
    end
```

At 95%, the client needs a new checkout and approval for the $309 linen basket. The [recorded responses](../evidence/checkout.json) cover completion and cancellation. The separate quote handoff shown here is outside that recording. For production, the retailer would need to authenticate the platform and shopper, verify approvals and connect the [inventory, pricing and scheduling services](integration.md). The prototype skips profile discovery and account linking.

## Independent lab replay

```mermaid
sequenceDiagram
    participant L as Lab loader
    participant D as Delta store_checks
    participant V as Unity Catalog metric view
    participant G as Genie One MCP
    participant A as Analyst client
    L->>D: Load 1200 stores at 2 tiers without answer flags
    L->>V: Define party_ready_stores using the same READY SQL
    A->>G: genie_ask for counts by tier
    G-->>A: Conversation and response IDs
    G->>V: SQL with MEASURE(party_ready_stores) by tier
    V->>D: Evaluate sizes, job order, time and cost
    D-->>V: Qualifying store rows
    V-->>G: 147 member and 75 guest
    A->>G: genie_poll_response
    G-->>A: Final answer and query references
    A->>G: genie_get_query_result for each query item
    G-->>A: Statement status and result
```

The diagram follows the metric-backed arm. The [loader](../lab/run.py) writes one row per store and tier to each of 3 schemas. The [metric view](measure.sql) uses the same eligibility expression as the quote code. The [archived version](../evidence/original/measure.sql) used the belt quantity for the third item. The [Genie One MCP client](../lab/client.py) works under the analyst's workspace permissions. [The new comparison](../evidence/comparison/genie.json) includes ordinary SQL, the metric view and the report alone. No production event stream or live shopper calls feed the analyst session.
