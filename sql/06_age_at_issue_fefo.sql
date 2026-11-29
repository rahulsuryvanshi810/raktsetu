-- Q6. First-expiry-first-out check: how old are units when issued? Quartiles via NTILE.
WITH issued AS (
    SELECT component, age_at_outcome_days AS age,
           NTILE(4) OVER (PARTITION BY component ORDER BY age_at_outcome_days) AS quartile
    FROM fact_blood_unit
    WHERE status = 'Issued' AND source = 'Collected'
)
SELECT component,
       COUNT(*)                                       AS units_issued,
       ROUND(AVG(age), 1)                             AS avg_age_days,
       MAX(CASE WHEN quartile = 1 THEN age END)       AS p25_days,
       MAX(CASE WHEN quartile = 2 THEN age END)       AS median_days,
       MAX(CASE WHEN quartile = 3 THEN age END)       AS p75_days,
       MAX(age)                                       AS max_days
FROM issued
GROUP BY component;
