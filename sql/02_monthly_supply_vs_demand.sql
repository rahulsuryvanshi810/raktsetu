-- Q2. Month by month: red cells collected vs requested, running balance and month-on-month change.
WITH supply AS (
    SELECT strftime('%Y-%m', collected_date) AS month, COUNT(*) AS collected
    FROM fact_blood_unit
    WHERE source = 'Collected' AND component IN ('PRBC', 'WB')
    GROUP BY month
), demand AS (
    SELECT strftime('%Y-%m', request_date) AS month,
           SUM(units_requested) AS requested, SUM(units_unfilled) AS unfilled
    FROM fact_request
    WHERE component IN ('PRBC', 'WB')
    GROUP BY month
)
SELECT d.month,
       s.collected,
       d.requested,
       s.collected - d.requested                                              AS surplus,
       SUM(s.collected - d.requested) OVER (ORDER BY d.month)                 AS running_surplus,
       d.unfilled,
       ROUND(100.0 * (s.collected - LAG(s.collected) OVER (ORDER BY d.month))
             / LAG(s.collected) OVER (ORDER BY d.month), 1)                   AS collected_mom_pct
FROM demand d
JOIN supply s USING (month)
ORDER BY d.month;
