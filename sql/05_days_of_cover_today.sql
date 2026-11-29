-- Q5. Stock position on the last day: days of cover for every centre x component x blood group.
SELECT s.bank_id, s.component, s.blood_group, s.units_on_shelf,
       ROUND(s.avg_daily_demand, 2)                                         AS avg_daily_demand,
       ROUND(s.units_on_shelf / MAX(s.avg_daily_demand, 0.05), 1)           AS days_of_cover,
       s.expiring_48h,
       CASE
           WHEN s.units_on_shelf = 0                                  THEN '1 Stock-out'
           WHEN s.units_on_shelf / MAX(s.avg_daily_demand, 0.05) < 2  THEN '2 Critical (<2 days)'
           WHEN s.units_on_shelf / MAX(s.avg_daily_demand, 0.05) < 5  THEN '3 Low (2-5 days)'
           WHEN s.units_on_shelf / MAX(s.avg_daily_demand, 0.05) > 20 THEN '5 Over-stocked (>20 days)'
           ELSE '4 Healthy'
       END                                                                  AS stock_status
FROM fact_stock_daily s
WHERE s.stock_date = (SELECT MAX(stock_date) FROM fact_stock_daily)
  AND s.component IN ('PRBC', 'PLT', 'WB')
ORDER BY stock_status, days_of_cover;
