-- Q1. Network scorecard by component: how much was made, asked for, issued, and wasted?
WITH made AS (
    SELECT component,
           COUNT(*)                                             AS units_produced,
           SUM(status = 'Expired')                              AS expired,
           SUM(status LIKE 'Discarded%')                        AS discarded
    FROM fact_blood_unit
    WHERE source = 'Collected'
    GROUP BY component
), asked AS (
    SELECT component,
           SUM(units_requested)                                 AS requested,
           SUM(units_issued)                                    AS issued,
           SUM(units_unfilled)                                  AS unfilled
    FROM fact_request
    GROUP BY component
)
SELECT m.component,
       m.units_produced,
       a.requested,
       a.issued,
       a.unfilled,
       ROUND(100.0 * a.issued / a.requested, 1)                 AS fill_rate_pct,
       m.expired,
       ROUND(100.0 * m.expired / m.units_produced, 1)           AS expired_pct,
       ROUND(100.0 * (m.expired + m.discarded) / m.units_produced, 1) AS total_wastage_pct
FROM made m
JOIN asked a USING (component)
ORDER BY a.requested DESC;
