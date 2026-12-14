# Synthetic data dictionary

The fixture models 1 local service day. Times are integer minutes after midnight in each store's local time. 960 means 4 pm and 1140 means 7 pm. Amounts are integer US cents inclusive of tax. Quantities are 0 or 1. Empty profile values mean the guest has supplied no saved information.

Run `python3 -m app.generate --out .local/rebuilt` from the project root to write a separate copy. The generator builds an in-memory SQLite database using seed 471 and exports each table in a stable order. The simulator and live lab loader use that same generator logic. Editing a CSV alone does not change the running demo. For different conditions edit [the fixture](../app/gateway.py) or [the staffing trial](../app/what_if.py) and rerun. The [manifest](manifest.json) covers all 15 CSVs.

| File | Rows | Meaning |
| --- | ---: | --- |
| [looks.csv](looks.csv) | 5 | Merchandising rank, look code, trouser cut and fabric, 3 SKU codes, shirt material, hem support and store replay flag. |
| [pairings.csv](pairings.csv) | 10 | Each edge connects a jacket color to a stylist-approved look at the listed revision. |
| [profiles.csv](profiles.csv) | 4 | Saved jacket, confirmed waist × target inseam / shirt / bow tie neck size and standard hem waiver by synthetic persona. |
| [fibers.csv](fibers.csv) | 10 | Natural-fiber percentage of the trousers for 5 looks and 5 threshold controls. Only looks A through E participate in discovery. |
| [policies.csv](policies.csv) | 2 | Inclusive minimum natural-fiber percentage by revision. |
| [retained.csv](retained.csv) | 4 | Synthetic kept wool and linen purchases per profile. The member and linen profiles have reversed counts. |
| [zip_points.csv](zip_points.csv) | 2 | Illustrative ZIP starting points for 60601 and 60614. No actual shopper address or official centroid data. |
| [store_locations.csv](store_locations.csv) | 1,200 | Fictional latitude and longitude by store ID. [Location generator](../app/location.py) places 4 stores in the demo market and the rest on a grid outside its search area. |
| [nearby.csv](nearby.csv) | 15 | Requested sizes, available units and prices for C and E across 3 stores within 5 miles of the 60601 point. Each store has 5 distinct SKUs because the looks share a bow tie. |
| [briefs.csv](briefs.csv) | 10 | Requested jacket, fit and fabric, acceptable look codes, then each of the 3 ranking outputs. A dash means abstain. |
| [stock.csv](stock.csv) | 7,200 | Each store has 6 inventory rows, the requested and alternate sizes of the trousers, shirt and bow tie. |
| [price.csv](price.csv) | 3,600 | All-in price for each of the 3 requested SKUs at each store. The other sizes have no active offer. |
| [workshop.csv](workshop.csv) | 1,200 | Each store's offered fitting and hem start, available minutes for each and public hem fee in cents. |
| [store_checks.csv](store_checks.csv) | 2,400 | Eveningwear replay by tier and store. Compare the [original Databricks inputs](../evidence/original/store_checks.csv). Excludes answer flags. |
| [decisions.csv](decisions.csv) | 2,400 | Expected outcome per tier and store. Join to the inputs by both keys. Kept outside the lab. |

### What varies

For each style the generator samples absent, alternate size only or requested size with probabilities 6%, 16% and 78%. When the requested size is available the alternate is also stocked. The public fee comes from $35, $45, $55 or $65. A member's standard hem costs $0. The local narrative uses explicit rows for stores 1–3. All other rows use the seeded draws. There is no real-world demand weighting.

Look C combines relaxed black wool tuxedo trousers (34 × 32) at $145, a white pleated cotton shirt (M) at $89 and a black silk bow tie at $65. The bow tie fits a 16-inch neck. The alternate SKU fits a 17-inch neck. A 30-inch inseam is the requested result after alteration. The jacket is already owned. The 2 tiers share stock and capacity. They represent separate evaluations of the same market, never 2 bookings.

### How to read the snapshot

- `trouser_qty`, `shirt_qty` and `bow_tie_qty` refer to the exact starting sizes. `styles_present` allows any size for each style.
- `fit_start` and `hem_start` are fixed offered times. `fit_free` and `hem_free` describe capacity from those starts. The jobs take 30 and 60 minutes respectively. The demo cannot slide a start within an opening.
- `arrival`, `deadline` and `cap_cents` come from the request. `apparel_cents` is the sum of the 3 prices. `fee_cents` applies the benefit. `graph_revision` and `rule_revision` identify the definitions used.
- In the answer file `exact_set` requires all 3 requested variants. `time_ok` requires both jobs in order within the window. `ready` requires both flags and the budget check. `finish_minute` is the arithmetic end of the proposed hem even for an infeasible row. `total_cents` is apparel plus fee.

Filter Store 64 in [store_checks.csv](store_checks.csv). Its 90-minute opening starts at 1080. The 60-minute hem finishes at 1140. Compare the result with [the independent calculation](../lab/audit.py).
