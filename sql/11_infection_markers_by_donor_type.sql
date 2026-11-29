-- Q11. Infection-marker (TTI) reactivity: voluntary vs replacement donors.
SELECT donor_type,
       COUNT(*)                                                         AS bags_tested,
       SUM(tti_result <> 'Non-reactive')                                AS reactive,
       ROUND(100.0 * SUM(tti_result <> 'Non-reactive') / COUNT(*), 2)   AS reactive_pct,
       ROUND(100.0 * SUM(tti_result = 'HBV') / COUNT(*), 2)             AS hbv_pct,
       ROUND(100.0 * SUM(tti_result = 'HCV') / COUNT(*), 2)             AS hcv_pct,
       ROUND(100.0 * SUM(tti_result = 'HIV') / COUNT(*), 3)             AS hiv_pct,
       ROUND(100.0 * SUM(tti_result = 'Syphilis') / COUNT(*), 2)        AS syphilis_pct
FROM fact_donation
WHERE status = 'Collected'
GROUP BY donor_type;
