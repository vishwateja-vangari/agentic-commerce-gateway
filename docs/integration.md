# Taking a fitting request into production

The local server uses fixture identities, a small wardrobe graph and SQLite. The [2 UCP checkout operations](checkout.md) use simulated payment. Orders and duplicate records persist in the standalone demo. A retailer would need the integrations below for real identities, payment and store bookings.

| Boundary | Data passed | Who decides |
| --- | --- | --- |
| Channel to gateway | Shopper intent, location, spend and time window, account grant | Authenticate the channel and verify the shopper grant independently. |
| Profile to styling | Consented jacket, confirmed sizes and explicit preferences | The shopper can correct an old purchase or decline personalization. |
| [Lakebase to gateway](discovery.md) | Release ID, profile key, eligible flag and score per look | Check completeness and source age before switching. Require current consent before using history. Expire stale copies and reject stale holds. |
| Styling to store | Approved outfit, size-specific SKUs, target inseam, allowed service and catalog revision | Merchandising owns pairings. The tailor confirms whether the actual garment needs only a standard hem. |
| Store to pricing and appointments | Candidate stores, exact items, benefit eligibility, job lengths and deadline | Current inventory, fee, tax and appointment authorities return time-stamped facts and expiries. |
| Quote to confirmation | Quote ID, customer, channel, items, total, slot IDs and conditions | Retailer rechecks terms, requires explicit agreement and obtains resource holds. |
| Decisions to analysts | Redacted inputs, exclusions, versions and outcomes | Replay the rule using facts at quote time. Count offers, exposures, appointments and sales separately. |

## Keep the quote small

Use a location index to select reachable stores before batching the inventory and calendar requests. A missing result indicates uncertainty. The demo conservatively requests verification if a join is incomplete. A production system could still show independently verified alternatives. Use timezone-aware timestamps and add transfer or pickup buffers where needed.

The fixture fixes 1 start per job. With multiple starts, enumerate valid fitting and tailoring pairs, bind the selected pair to the quote and count qualifying stores distinctly. Translate job lengths into the same units as the calendars. A free interval may cover several jobs. Avoid consuming an entire day of capacity when reserving a single appointment.

## Handle a failed hold

The local API reserves 3 items and both slots in a single transaction for 120 seconds. Release is lazy on the next request. A real deployment needs independent expiration and reconciliation. In separate systems use a shared request ID and short resource holds. If the tailor declines, release any inventory and fitting holds. Resolve a timeout by reading the original request before retrying. Reconcile orphaned reservations. Reconfirm changed price, location, service or pickup time.

The assistant can only quote. Exchange a single-use handoff for a retailer session and revalidate benefit eligibility there. Avoid profile data in URLs. Use narrowly scoped tools, isolated tenant access, audit logs and rate limits. Keep the analyst's Databricks permissions separate.

## Measure actual value

Start with a shadow replay for standard hems in a small market. Check quote-to-replay disagreement by channel and rule version. After validating reliability, compare against the existing booking flow on paid orders, on-time handoffs, labor costs, returns and contribution per eligible request. The simulated counts are potential availability, not customer demand.
