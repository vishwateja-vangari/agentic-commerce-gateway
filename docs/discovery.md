# The same request under 2 fabric policies

The 3-store trial adds stock and prices for look E to the original look C fixture. Both use the same bow tie, tailor, benefit and time window. Look C uses 90% wool trousers and look E uses 100% linen. The retailer's example percentage applies to the trousers when a shopper requests “natural.” A request naming a fabric uses its family label. This demo cannot certify that a garment is free of a particular fiber.

The [2 releases](../evidence/discovery/switch.json) change the wool-preferring member's quote from $299 to $309. A member with the reverse purchase history gets linen at both thresholds. The public control uses a $400 cap so both fees are visible. The original 1,200-store study fixes look C and uses a $350 cap.

## Replay without a workspace

Use Python 3.13 at the repository root. The first command checks the recorded rows and quote behavior. The second starts the local HTTP server with revision 2. Use revision 1 to try the earlier decision.

```sh
python3 -m unittest discover -s tests
python3 -m app.personalized --revision 2
```

From another terminal, try the member below. Change the persona to `linen` or the cap to 30000. The persona header is a fixture for a loopback demo. A retailer must derive the subject and permissions from its authenticated session.

```sh
curl -s http://127.0.0.1:8765/v1/quotes \
  -H 'Content-Type: application/json' -H 'X-Demo-Persona: member' \
  -H 'X-Demo-Channel: web' \
  -d '{"jacket":"burgundy","fit":"relaxed","fabric":"natural","sizes":"34x30/M/16","cap_cents":35000,"arrival":960,"deadline":1140}'
```

The next commands start their own temporary servers. The first compares the HTTP and MCP responses with the recorded switch. The second writes new local timing samples to `.local/discovery/offline/` and omits direct Lakebase reads.

```sh
uv run --python 3.13 --no-project --with-requirements requirements-mcp.txt python -m lab.rollout
python3 -m lab.benchmark
```

## From a metric view to a quote

1. [The loader](../lab/discovery.py) creates synthetic fiber, retained-order and policy tables. A view selects the greatest policy revision. A [Unity Catalog metric view](https://learn.microsoft.com/en-us/azure/databricks/genie/genie-ontology/) defines eligibility and affinity at shopper × candidate × revision. Use [MEASURE](https://learn.microsoft.com/en-us/azure/databricks/uc-semantics/metric-views/query) at this grain. Aggregating across looks loses the individual decisions.
2. The job materializes the 2 measures in a Delta table keyed by revision, shopper and candidate. It compares all 40 rows with a separate SQL expression over the same inputs. Both queries repeat the same formula over the same input view. Matching results are a sanity check. The [metric](../evidence/discovery/metric.csv), [SQL](../evidence/discovery/sql.csv) and [Lakebase](../evidence/discovery/online.csv) exports include both revisions. This comparison checks agreement. The boundary tests check the expected definition independently.
3. [Triggered publication](../lab/publish.py) sends the Delta table to the [online feature store](https://learn.microsoft.com/en-us/azure/databricks/machine-learning/feature-store/online-feature-store). The reader polls every 3 seconds for the complete revision. The [gateway](../app/personalized.py) swaps a validated, immutable mapping under a lock. The runner explicitly activates it. There is no automatic cache invalidation in this example.
4. The gateway applies jacket pairings, requested fit and fabric constraints before using kept purchases as a descending score. Ties use catalog order. The first feasible outfit wins, then the earliest hem start, lowest total and store ID break ties between stores. Live availability and prices are simulated in SQLite. The store hold compares the full quote including its revision under a transaction.
5. [Genie One](../evidence/discovery/genie.json) separately read the same metric view at each revision. The 2 questions explicitly name the view. They check the interpretation of a known measure. They do not test autonomous discovery of the right table.

## Reading the measurements

The original benchmark ran on a local Mac outside the Azure workspace. The physical location of the client was not recorded. Each direct read includes the network round trip over a warm connection to the Lakebase endpoint in **Azure Central US**. About 21 ms at p95 is specific to that path. Measure again in the deployment region. The baseline, cached Lakebase and cached SQL values near 1 ms are effectively tied.

The single rollout took about 49 seconds including process launches. About 42 seconds went to triggered publication and verification, including connection setup and a check every 3 seconds. This is an observed first response, not a service guarantee.

For the [original live run](../evidence/original/switch.json), the [propagation record](../evidence/discovery/propagation.json) covers 1 change. The timer starts before the duplicate-revision check and ends at the first successful revision 2 web response. Publication time includes submission, connection setup, polling and verification. Activation measures local validation and the pointer swap. These phases overlap with the end-to-end timer. They are not separate totals to add together.

[Raw HTTP timings](../evidence/discovery/timings.csv) cover 9 paths, each with 20 discarded warmups and 250 measured quotes. [The harness](../lab/benchmark.py) shuffles the order each round with seed 216. It checks the price, look, revision, pickup and store on every response. [Percentiles](../evidence/discovery/latency.json) use nearest rank. The fixed path selects C through the original graph. Cached paths load identical values from different sources. Direct reads fetch 10 rows per shopper on a warm TLS connection to Lakebase.

The timer includes the local HTTP round trip, ranking and SQLite checks. It excludes authentication, model generation, MCP, production inventory networks and cold starts. Serial requests to a tiny fixture cannot establish throughput or a production service level. The 2 Genie timings include CLI and polling overhead and cover different work.

## Optional live run in Azure Databricks

Use an isolated lab and a clean checkout. This run creates billable resources and writes new evidence files. Provision a SQL warehouse, a standard Unity Catalog catalog with permission to create a fresh schema, and an enabled Lakebase Autoscaling online store with the default production branch and primary endpoint. The CLI user needs feature publishing, pipeline creation, Genie One MCP and Postgres access. Use a current Databricks CLI authenticated to that workspace. The same principal must be able to read the synced table. Set these environment variables before starting.

| Variable | Value |
| --- | --- |
| LAB_WAREHOUSE | SQL warehouse ID |
| LAB_WORKSPACE | Numeric workspace ID for Genie One |
| DISCOVERY_SCHEMA | Standard catalog and unused schema separated by a dot, both simple lowercase SQL identifiers |
| LAKEBASE_PROJECT | Online store project ID |
| PGSSLROOTCERT | Optional absolute path to a trusted CA bundle if the system trust store is unavailable |

The lab uses the standard catalog as the logical Postgres database name and the same schema name for the synced table. Check the effective logical database name if your setup uses a different mapping. Use a clean work directory for every fresh run. The release files under `.local/discovery/` are private and write-once. A retry with a saved revision 2 assumes publication succeeded. Check the pipeline and rerun publication if needed.

```sh
uv venv --python 3.13 .local/discovery/venv
source .local/discovery/venv/bin/activate
uv pip install -r requirements-mcp.txt -r requirements-online.txt
python -m lab.discovery setup
python -m lab.discovery 1
python -m lab.ask_policy 1
python -m lab.publish 1
python -m lab.rollout --live
python -m lab.ask_policy 2
python -m lab.benchmark --live
python -m lab.release_evidence
```

The rollout builds and publishes revision 2 while the HTTP server and MCP client remain open. The live rollout, benchmark and export commands stage the new quotes, feature rows, timing samples and de-identified Genie responses under `.local/discovery/review/`. Check all outputs for private names, links and run-specific differences before sharing them. The tracked archive stays unchanged. Use the workspace's cleanup process for the experiment's synced table, triggered pipeline and schema after review.

## Production boundary

Reloading an identical revision leaves the expiry unchanged. The snapshot expires 15 minutes after first activation in this process and the service returns `verify_policy` if no usable release exists. The sample keeps all 40 synthetic rows in process. For a large catalog, store item facts and permissioned shopper features separately, fetch only relevant keys and enforce revocations independently. Validate release freshness at the source, supervise reloads on every replica and log the revision returned with each quote. Treat binding price, inventory and appointment availability as live checks at confirmation.
