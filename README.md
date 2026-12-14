# Building a Personalized Agentic Commerce Gateway with UCP and Databricks Genie Ontology

A shopper has a burgundy velvet dinner jacket, a party tonight and $350. Can a store put together an outfit and finish the alterations by 7 pm? A Databricks Genie Ontology metric view supplies the fabric eligibility and purchase counts used to rank 2 outfits. The gateway finds stores within 5 miles of a simulated starting point for ZIP 60601 before checking prices, sizes and appointments.

![Burgundy velvet dinner jacket, black wool tuxedo trousers, white pleated shirt and black silk bow tie](docs/outfit.png)

The catalog, 1,200 stores and customer histories are synthetic. I ran 2 store comparisons in Azure Databricks. The [latest comparison](docs/experiment.md) added an ordinary SQL view. **Genie One returned 72 extra stores with either written service definition and 40 when it inferred job lengths.** This is 1 conversation per question and schema. The quote service and channel tests run locally. There are no live orders, hosted assistants or payment integrations.

## Try UCP checkout locally

Run `python3 -m lab.checkout` from the repository root with Python 3.13. The first $299 wool order returns the same ID on a deliberate duplicate. In a separate checkout the fabric rule changes to 95%. The retailer returns HTTP 200 with `status: canceled` and no order. The client opens a new checkout for $309 linen and simulates separate approval. Only a `completed` checkout with an order ID confirms a sale.

The client requests a quote for Member A through the assistant channel, then uses 2 UCP REST operations with simulated payment. MCP only quotes. The retailer requires its own `X-Retailer-Quote-Id` header at checkout creation. It uses the saved request to check the items, store, prices and appointments again. A change from 6:30 pm to 6:45 pm calls for another review even if the deadline is 7 pm.

**Evidence scope.** The [11 recorded UCP exchanges](evidence/checkout.json) start with item IDs. They cover completion, cancellation and retries. The quote handoff and its new regression cases are outside that recording and have not been run. [Checkout steps](docs/checkout.md) · [Checkout code](app/checkout.py) · [Regression cases](tests/test_checkout.py)

## Verify the store decisions

Run `python3 -m lab.store_parity` offline. It compares every store and tier in the [recorded Databricks SQL result](evidence/comparison/store-ready.csv) with a fresh gateway replay. All 2,400 matched. The [metric query](evidence/comparison/store-ready.sql) and [experiment notes](docs/experiment.md) explain how the evidence was collected.

## Try the interactive diagram

Open [explorer/index.html](explorer/index.html) in your browser after cloning the repo. On GitHub, use **Download raw file** and open the saved HTML. The page runs offline with no setup or Databricks account.

Keep Member A selected and change the fabric rule from 80% to 95%. The jacket still matches both outfits. Wool keeps its score of 3 but loses eligibility, so the gateway recommends linen. Select **Store eligibility** to see why the same $299 wool outfit puts a guest over budget at Store 3.

[Walkthrough and rebuild instructions](explorer/README.md) · [Editable source](explorer/src/) · [Data loader](explorer/build.py)

## How far will the shopper travel?

The [store search](app/location.py) measures straight-line miles from a synthetic ZIP point. Use `python3 -m app.server --revision 1` for the article’s 80% rule and $299 wool outfit. The member gets no offer at 4 miles, Store 3 at 5 miles (6:30 pm pickup), or Store 34 at 6 miles (6 pm pickup). Store 34 lacks the linen outfit selected under the default 95% rule. See the [nearby stores](docs/trace.md) and [web, mobile and MCP results](evidence/radius.json).

## Watch the recommendation change

The same member received a $299 wool quote under an 80% natural-fiber rule and a $309 linen quote when the threshold rose to 95%. Both were ready by 6:30 pm at Store 3. A second shopper with the reverse purchase history saw linen at both thresholds. The gateway rejected the old quote at confirmation.

[Replay the change](docs/discovery.md) · [See the 3 channels](evidence/discovery/switch.json) · [Inspect the 2 Genie answers](evidence/discovery/genie.json)

The recorded quote timings use 3 preselected stores and exclude ZIP search, assistant responses and checkout. In 1 live rollout, the first updated quote arrived after about 49 seconds. The baseline and cached results all took about 1 ms at p95. Reading Lakebase per request took about 21 ms including the network trip from the local benchmark machine to Azure Central US. These [serial HTTP measurements](evidence/discovery/latency.json) use simulated stores. The 80 matching SQL and metric rows are a sanity check of the same formula over the same input.

### Which results came from Databricks?

The first cloud run used a belt. I renamed it to a sized bow tie in the synthetic data. The [audit](lab/audit.py) confirms all quantities, prices and appointments are unchanged. The illustrated version uses `jacket: burgundy` and `34x30/M/16`. The original feature and timing runs used `blazer: navy` and a size 36 belt.

The [original store comparison](evidence/genie.json) has 8 conversations. The new [bow-tie comparison](evidence/comparison/genie.json) has 12, including 4 for the ordinary SQL view. Both ran on Azure Databricks. The [2 fabric checks](evidence/discovery/genie.json), publication timings and direct Lakebase readings are from the original run. The local eveningwear replay uses the recorded features.

## Start here

Use Python 3.13 from the repository root. The data generator, replay, audit and tests use only the standard library.

```sh
python3 -m app.generate --check
python3 -m app.replay
python3 -m lab.audit
python3 -m unittest discover -s tests -v
```

To generate the full fixture in a new folder, run `python3 -m app.generate --out .local/rebuilt`. To regenerate the tracked tables, run `python3 -m app.generate`. The [data dictionary](data/README.md) explains the columns and links to each table. [The generator](app/generate.py) writes 15 CSVs and a manifest with row counts and SHA-256 checksums. The live Genie answers are separate from generated data.

Keep raw workspace exports, configuration and logs in the ignored `.local/` directory. Share only reviewed files tracked by Git. The [evidence directory](evidence/) contains the records used in the article.

## Follow the 5 experiments

| Question | Recorded result | Inspect |
| --- | --- | --- |
| How does purchase history change the recommendation? | At 80%, A saw wool and B saw linen. At 95%, both saw linen. Separately, approved pairings matched 10/10 briefs. | [Policy switch](evidence/discovery/switch.json) and [10 briefs](data/briefs.csv) |
| Can the store supply the whole outfit? | Within 5 miles, stores 2 and 3 have the sizes. Store 1 lacks the medium shirt. | [Inventory](data/stock.csv) and [replay](evidence/replay.json) |
| Can it finish by 7 pm within $350? | Store 3 meets the deadline. Store 2 finishes at 7:15 pm. | [Store checks](data/store_checks.csv), [decisions](data/decisions.csv) and [staffing scenario](evidence/what-if.json) |
| Can the retailer keep the pickup promise? | The gateway canceled a stale wool checkout. All 3 channels agreed on 12 requests, including 4 that produced quotes. | [Checkout](evidence/checkout.json), [channel responses](evidence/channels.json) and [3 radius checks](evidence/radius.json) |
| Which definition did Genie prioritize? | The report led with 1,022 per tier. Both views led with 147 member and 75 guest stores. | [12 conversations and 55 statements](evidence/comparison/genie.json), [metric view](docs/measure.sql), [ordinary view](docs/ordinary.sql) |

In the report-only schema, Genie also calculated 147 and 75 in the same answer and cited another snapshot. The 12 conversations shared an identity. The comparison shows which answer came first. It establishes no accuracy advantage over SQL. The data uses “public” for the guest price.

The [chain-wide replay](evidence/replay.json) tests the same request locally at each of 1,200 synthetic locations, independently of the shopper's radius. 1,022 have all styles and 582 have the sizes. 147 meet the member requirements and 75 meet the guest requirements. An extra 6 pm tailoring slot raises those counts to 388 and 195.

![Store 64 is one of 75 stores that can meet the $350 budget and 7 pm deadline for both members and guests.](docs/stores.png)

The 10 discovery requests test the author's own rules. In the stock simulation, each requested item independently has a 78% chance of being stocked in the right size, except at stores 1–3 where the inputs are fixed by hand. This drives the lost-size count.

These are checks against explicit rules. They do not estimate real preference accuracy, conversion, staffing costs or revenue.

## How a quote works

![Metric view to Lakebase, gateway quote, UCP checkout and store replay](docs/architecture.png)

Azure Databricks published the ranking inputs. The local gateway replays them against simulated SQLite stores. Dashed lines show proposed store APIs. The [checkout sequence](docs/sequence.md#checkout-from-a-retailer-quote) shows where the retailer checks the original quote.

[Follow the API calls and Genie query](docs/sequence.md) · [View the diagrams and their editable SVGs](docs/figures/README.md)

The [gateway](app/gateway.py) applies fit, fabric and jacket pairings, then checks size-specific stock, price, fitting and tailor availability at the same store. The original store replay covers look C. The [personalized service](app/personalized.py) also checks look E in the demo market. The [HTTP example](docs/trace.md) explains quote expiry and confirmation. The [integration notes](docs/integration.md) describe what changes when several services own the reservation.

This fixture hardcodes size string `34x30/M/16`, serviceable looks C and E, and alternate sizes constructed from SKU prefixes. The original catalog-order baseline uses look C for store checks and pins the archived 80% eligibility flags. It is used by the fixed replay and 12 channel cases.

Start `python3 -m app.server` and run this request in another terminal. Both server entry points default to revision 2 (95%).

```sh
curl -s http://127.0.0.1:8765/v1/quotes \
  -H 'Content-Type: application/json' \
  -H 'X-Demo-Persona: member' -H 'X-Demo-Channel: web' \
  -d '{"zip_code":"60601","radius_miles":5,"cap_cents":35000,"arrival":960,"deadline":1140}'
```

Expect Store 3, a 4:30 pm fitting, tailoring at 5:30 pm and a conditional 6:30 pm pickup for **$309 in linen**. Restart with `python3 -m app.server --revision 1` for the illustrated **$299 wool** quote. The service uses local minutes since midnight and integer cents.

Demo headers allow any caller to choose a persona and channel. The MCP host supplies its persona on startup. Keep this demo on loopback. Production needs the retailer's signed-in session and verified permissions.

Quotes are valid for 90 seconds. A confirmed hold reserves 3 items, 30 minutes for the fitting and 60 minutes for tailoring for 120 seconds. The next request after expiry restores the units and minutes. Each store has just 1 offered start per job. The separate UCP checkout uses the same inventory and slots. It creates a simulated order without a hold. The standalone server stores inventory, appointments, orders and 48-hour duplicate records in `.local/store.sqlite3`. The replay commands start isolated stores.

## Run the channel integration

With [uv](https://docs.astral.sh/uv/) installed, run the following command. It uses the pinned [MCP SDK](requirements-mcp.txt), starts a temporary HTTP server and compares 2 HTTP clients with a stdio MCP client. The MCP server exposes only `quote_outfit`.

```sh
uv run --python 3.13 --no-project --with-requirements requirements-mcp.txt python -m lab.check_connector
uv run --python 3.13 --no-project --with-requirements requirements-mcp.txt python -m lab.check_connector --radius
```

## Inspect the Databricks experiment

[Experiment design and optional live run](docs/experiment.md) covers the 3 schemas, checks and limitations. A live run creates Unity Catalog objects and incurs compute charges. The local replay needs no workspace access.
