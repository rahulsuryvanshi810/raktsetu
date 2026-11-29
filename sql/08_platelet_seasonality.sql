-- Q8. Platelets by calendar month: dengue demand, fill rate, and how many platelets expired.
WITH dem AS (
    SELECT CAST(strftime('%m', request_date) AS INT) AS month_no,
           SUM(units_requested) AS requested,
           SUM(CASE WHEN patient_category = 'Dengue' THEN units_requested ELSE 0 END) AS dengue_requested,
           SUM(units_issued) AS issued
    FROM fact_request WHERE component = 'PLT' GROUP BY 1
), sup AS (
    SELECT CAST(strftime('%m', collected_date) AS INT) AS month_no,
           COUNT(*) AS produced, SUM(status = 'Expired') AS expired
    FROM fact_blood_unit WHERE component = 'PLT' AND source = 'Collected' GROUP BY 1
)
SELECT d.month_no, d.requested, d.dengue_requested,
       ROUND(100.0 * d.issued / d.requested, 1)                  AS fill_rate_pct,
       s.produced, s.expired,
       ROUND(100.0 * s.expired / s.produced, 1)                  AS expired_pct,
       d.requested - LAG(d.requested) OVER (ORDER BY d.month_no) AS demand_change_vs_prev_month
FROM dem d JOIN sup s USING (month_no)
ORDER BY d.month_no;
