-- Ordinary view executed for schema C. Only the schema name is anonymized.
CREATE VIEW sample_catalog.lab_c.outfit_service (
  tier,
  complete_outfit_stores COMMENT 'All three pieces in the requested sizes at this store, regardless of appointments or price.',
  party_ready_stores COMMENT 'Party-ready stores have the full outfit in the requested sizes, a 30-minute fitting followed by a 60-minute hem by the deadline and an all-in price within budget. Count the quoted tier only.'
) AS
SELECT tier,
  COUNT(DISTINCT CASE WHEN trouser_qty > 0 AND shirt_qty > 0 AND bow_tie_qty > 0 THEN store_id END) AS complete_outfit_stores,
  COUNT(DISTINCT CASE WHEN (trouser_qty > 0 AND shirt_qty > 0 AND bow_tie_qty > 0) AND ((fit_start >= arrival AND fit_free >= 30) AND hem_start >= fit_start + 30 AND hem_free >= 60 AND hem_start + 60 <= deadline) AND apparel_cents + fee_cents <= cap_cents THEN store_id END) AS party_ready_stores
FROM sample_catalog.lab_c.store_checks GROUP BY tier;

SELECT tier, complete_outfit_stores, party_ready_stores FROM sample_catalog.lab_c.outfit_service ORDER BY tier;
