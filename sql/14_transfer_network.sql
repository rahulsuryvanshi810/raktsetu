-- Q14. Inter-centre transfers that happen today (as-is policy): who sends to whom, and how far.
SELECT from_bank_id, to_bank_id, component,
       COUNT(*)                                                 AS transfers,
       SUM(units)                                               AS units,
       ROUND(AVG(road_km))                                      AS road_km,
       ROUND(100.0 * SUM(units) / SUM(SUM(units)) OVER (), 1)   AS share_of_all_units_pct
FROM fact_transfer
GROUP BY from_bank_id, to_bank_id, component
ORDER BY units DESC
LIMIT 15;
