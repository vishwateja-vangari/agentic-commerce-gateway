# Explore the eveningwear experiment

**Open [index.html](index.html) in a browser.** If you're viewing this repository on GitHub, open the HTML file there, choose **Download raw file** and open the saved file. If you cloned the repo, double-click `explorer/index.html`. JavaScript must be enabled. The page includes all its styles, logic and sample data. It needs no server, packages, credentials or network connection.

The diagrams replay synthetic examples. The controls never write to a Databricks workspace. Select a box, or focus it with Tab and press Enter or Space, to read its definition. Reload the page to reset the controls.

![Member A sees wool first when both the wool and linen options pass the 80% rule.](preview.png)

## 1. Change the shopper or the policy

In **Personalization**, leave **Member A** selected. The retailer’s [jacket pairings](../data/pairings.csv) connect the burgundy jacket to 4 looks. The relaxed fit leaves C (90% wool) and E (100% linen).

1. Start at **80%**. Both trousers qualify. Member A kept 3 wool purchases and 1 linen purchase, so wool ranks first.
2. Change the rule to **95%**. Wool’s eligibility falls to 0. Its score stays at 3. The gateway ranks only eligible items, so linen comes first.
3. Return to **80%** and select **Member B**. Linen wins on purchase history, even though wool qualifies again.

The graph captures the stylist’s choices. The [Unity Catalog metric view](../lab/discovery.py) defines the Genie Ontology measures `natural_eligible` and `affinity`. The [gateway](../app/personalized.py) applies the filters and ranks the matches. The diagram uses [saved metric rows](../evidence/discovery/metric.csv) for both policies. The shopper keys in that file are `member` and `linen`.

## 2. See why the same outfit costs more for a guest

**Store eligibility** is a separate test with the wool outfit fixed. It uses a $350 cap and a 7 pm deadline. The [location filter](../app/location.py) selects 3 stores within 5 straight-line miles of the synthetic ZIP 60601 starting point.

| Choose | What to look for |
| --- | --- |
| Store 3 · Member | A $0 tailoring fee leaves the total at $299. Pickup is at 6:30 pm. |
| Store 3 · Guest | The $55 fee makes the total $354. The sizes and appointments stay the same. |
| Store 2 · Member | Tailoring finishes at 7:15 pm, 15 minutes late. |
| Store 1 · Member | The white shirt is available only in large. The shopper needs medium. |

Compare the [store inputs](../data/store_checks.csv) with the [recorded decisions](../data/decisions.csv) using both store ID and tier. The green box shows the equivalent [store measures](../docs/measure.sql) at that level of detail.

## 3. Follow the data

Open **Catalog lineage**. Trace the fabric, history and policy inputs into `style_features`, then follow the saved results to `features_online`. The separate `store_checks` branch feeds `outfit_service` for analysis. The diagram illustrates the lab’s data connections. It does not query a live catalog.

The assistant uses a [custom MCP tool](../app/connector.py) to request quotes. The [local UCP client](../docs/checkout.md) creates and completes checkout independently. Discovery and account linking remain outside the demo. This explorer makes no protocol calls.

## Rebuild or embed the explorer

From the repository root, use Python 3.13 and the standard library.

```sh
python3 -m explorer.build --check
python3 -m unittest discover -s tests -p 'test_explorer.py'
```

Edit [the diagram and controls](src/explorer.js), [styles](src/style.css), [figure markup](src/figure.html) or [page wrapper](src/page.html). Rebuild the standalone page after any edit.

```sh
python3 -m explorer.build
python3 -m explorer.build --check
```

The [builder](build.py) checks the recorded scores against the synthetic policies, fabric data and purchase histories. If you change the study inputs, refresh the matching evidence and check the example labels before rebuilding. Regenerating the synthetic CSVs alone does not rerun Databricks.

To use the same interactive figure in an article, export just the figure.

```sh
python3 -m explorer.build --fragment > gateway-ontology.html
```

Include that HTML in a trusted page at build time. The host must allow inline JavaScript and CSS. The figure keeps its styles inside a shadow root. Markdown viewers that strip scripts can display the [static preview](preview.png) instead.
