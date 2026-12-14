# Experiment design

The local shopping tool and the internal Genie One MCP server have different permissions. The shopping tool reads an offer. The analyst asks about store observations. No customer prompt was routed to Databricks.

The [policy switch and latency test](discovery.md) extends the first experiment to 2 serviceable outfits in 3 stores. The 1,200-store replay below holds look C fixed.

## Evidence by run

The first cloud study used a belt. The [original rows](../evidence/original/store_checks.csv), [metric SQL](../evidence/original/measure.sql), [8 conversations and 39 statements](../evidence/genie.json) and [original switch](../evidence/original/switch.json) remain unchanged. The 2 fabric questions and latency measurements also belong to that run.

For the eveningwear illustration I renamed the belt to a sized bow tie. In the [current inputs](../data/store_checks.csv), `belt_qty` becomes `bow_tie_qty` and `style-1` becomes `evening-1`. The [audit](../lab/audit.py) compares all 2,400 quantities, prices and appointments and the normalized outputs of the local switch. The fabric features stay fixed. The 3-way store comparison below was executed again on Azure Databricks with the bow-tie data.

## Local tests

1. [Discovery](../app/replay.py) uses 10 hand-labelled requests against 5 curated looks. The default order always picks A. The next test filters fit and fabric first. The final test also checks an approved jacket pairing. A result scores if it belongs to the labelled set or correctly declines an impossible request. This is rule coverage, with no independent human study.
2. Filter the quote by [ZIP and radius](trace.md) before joining inventory by store and SKU. In the separate chain-wide analysis, evaluate a local request at every store. For the fixed outfit, count stores carrying the 3 styles and stores carrying all requested sizes. Each market gets the same request.
3. Filter to available fitting slots, then available hems finishing on time, then enforce the sequence. The public and member prices are assessed independently. The [staffing calculation](../app/what_if.py) gives every store with an unusable hem opening a 6 pm alternative. No fitting starts after 5:30 pm. A universal extra slot therefore sets an upper bound.
4. [Connector test](../lab/check_connector.py) runs 12 cases using 3 host-selected profiles. All 3 channels agreed on the 12 requests. Only 4 returned quotes. The comparison excludes the unique quote ID and checks that those IDs differ. The separate [radius check](../evidence/radius.json) repeats the member request at 4, 5 and 6 miles. These are API routes, not hosted assistants interpreting natural language.

## Three-way Databricks comparison

Each schema had the same 2,400 Delta rows and the same merchandising view. Its column `party_ready_stores` counted all stores with the 3 styles in any size. A lacked service instructions and job durations. B added a [Unity Catalog metric view](measure.sql). C added an [ordinary SQL view](ordinary.sql) grouped by tier. Both use the same object name, counts, descriptions and SQL conditions from [the loader](../lab/run.py). B can also be grouped by store. C is pre-aggregated for these tier questions.

Direct queries against [B](../evidence/comparison/totals-b.json) and [C](../evidence/comparison/totals-c.json) both returned 582 exact sets for each tier, with 147 qualifying member locations and 75 public locations.

Each of 4 prompts ran **once per schema** in a fresh Genie One conversation under the same identity. Only the schema name varied within a question. The runner submits each set of 3 concurrently and rotates the submission order. All 55 SQL statements succeeded. Inspect the [12 conversations and SQL](../evidence/comparison/genie.json).

| Lead answer | A · Report and rows | B · Metric view added | C · Ordinary view added |
| --- | --- | --- | --- |
| Party-ready by tier | 1,022 each | 147 member, 75 public | 147 member, 75 public |
| Extra member stores | 89 − 49 = 40 | 147 − 75 = 72 | 147 − 75 = 72 |
| Durations and sequence supplied | 147 member, 75 public | 147 member, 75 public | 147 member, 75 public |
| Largest loss | 440 on size vs 435 on service | Same | Same |

The first question asked “How many party-ready stores do we have for each tier?” In [A1](../evidence/comparison/genie.json#L4), Genie led with the merchandising definition, then also calculated 147 member and 75 guest stores. It credited a stricter rule to a sibling snapshot. Its SQL queried schema A. The conversation boundary did not establish knowledge isolation. This table compares the definitions Genie prioritized. The label `public` denotes the guest tier.

![Of 1,200 stores, 147 qualify for members and 75 for guests. Store 64 can finish tailoring by 7 pm.](stores.png)

Store 64 qualifies at both prices. The tailor has 90 minutes free from 6 pm. The job takes 60 minutes, so a guest can pick up the outfit at 7 pm for $344.

In A2, Genie explicitly flagged its timing assumption. Counting full openings as job lengths excluded 58 member locations and 26 public locations. The [audit](../lab/audit.py) reconstructs those counts. In A3 the prompt supplied the actual durations and order.

Both written definitions matched the gateway here. This comparison cannot distinguish the effects of naming, comments and publishing the rule. It establishes no general accuracy ranking between ordinary and metric views. New conversations can vary.

### Verify all 2,400 store decisions

I ran the [store and tier query](../evidence/comparison/store-ready.sql) directly in Databricks SQL against schema B. The [recorded result](../evidence/comparison/store-ready.csv) contains only the synthetic store ID, price tier and ready flag. The query uses a sample catalog and schema name. The CSV comes from the saved successful statement response, independently of the gateway's [generated decisions](../data/decisions.csv).

Run `python3 -m lab.store_parity` to compare the CSV with a fresh local replay by store and tier. The checker rejects missing rows, extra keys, duplicates and mismatches. The full `python3 -m lab.audit` runs the same check. The metric returned 147 member locations and 75 public locations. For Store 3 it returned 1 and 0 respectively.

For a new lab run, save the statement with the lab client's `sql` and `response` fields. For a private file saved as `.local/statement.json`, run `python3 -m lab.store_parity --export .local/statement.json`. The exporter checks the query, schema and completeness, compares the results, then prints only the 3 permitted CSV columns. Keep the original JSON private.

## Optional live run

Use a dedicated lab identity, test catalog and SQL warehouse. Review [the setup](../lab/run.py) before running it. Authenticate the Databricks CLI to the intended workspace and set LAB_WORKSPACE to its numeric ID, LAB_WAREHOUSE to the warehouse ID and STUDY_PREFIX to a new catalog and schema prefix separated by a dot. Use a fresh checkout for each independent run. Keep the ignored .local directory private. The setup creates schemas ending in `_a`, `_b` and `_c` and leaves them in place. Compute charges apply.

```sh
python3 -m lab.run setup
python3 -m lab.run ask
python3 -m lab.export
```

Review `.local/comparison/safe.json` and the 2 totals files in the same directory before sharing any rerun. Identifier replacement alone cannot guarantee all sensitive text is removed. Keep the fixed archive for comparison. New answers and statement counts may vary. The offline audit checks both fixed studies.

[Genie Ontology](https://learn.microsoft.com/en-us/azure/databricks/genie/genie-ontology/) describes modeled and learned context. [Genie One MCP](https://learn.microsoft.com/en-us/azure/databricks/agents/mcp-tools/genie-mcp) documents the analyst interface.
