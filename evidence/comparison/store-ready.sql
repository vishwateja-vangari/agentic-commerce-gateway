-- Recorded Databricks SQL statement. Substitute your catalog and schema.
SELECT store_id, tier, MEASURE(party_ready_stores) AS ready
FROM sample_catalog.lab_b.outfit_service
GROUP BY store_id, tier
ORDER BY store_id, tier;
