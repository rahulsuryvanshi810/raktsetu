-- Q13. Hospitals: emergency fill rate and median turnaround (median via ROW_NUMBER).
WITH em AS (
    SELECT hospital_id, tat_minutes,
           ROW_NUMBER() OVER (PARTITION BY hospital_id ORDER BY tat_minutes) AS rn,
           COUNT(*)     OVER (PARTITION BY hospital_id)                      AS n
    FROM fact_request
    WHERE urgency = 'Emergency' AND tat_minutes IS NOT NULL
), med AS (
    SELECT hospital_id, AVG(tat_minutes) AS median_tat
    FROM em WHERE rn IN ((n + 1) / 2, (n + 2) / 2) GROUP BY hospital_id
)
SELECT h.hospital_id, h.hospital_name, h.bank_id,
       SUM(r.units_requested)                                         AS emergency_units,
       ROUND(100.0 * SUM(r.units_issued) / SUM(r.units_requested), 1) AS emergency_fill_pct,
       ROUND(m.median_tat)                                            AS median_tat_minutes,
       SUM(r.units_via_transfer)                                      AS units_from_other_centres
FROM fact_request r
JOIN dim_hospital h USING (hospital_id)
JOIN med m USING (hospital_id)
WHERE r.urgency = 'Emergency'
GROUP BY h.hospital_id
ORDER BY emergency_fill_pct
LIMIT 15;
