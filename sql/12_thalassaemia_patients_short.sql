-- Q12. Thalassaemia patients who most often did not get the blood they needed.
SELECT p.patient_id, p.blood_group, p.age, h.hospital_name,
       COUNT(*)                                                              AS visits,
       SUM(r.units_issued < r.units_requested)                               AS short_visits,
       ROUND(100.0 * SUM(r.units_issued < r.units_requested) / COUNT(*), 1)  AS short_pct,
       SUM(CASE WHEN CAST(strftime('%m', r.request_date) AS INT) IN (5, 6)
                 AND r.units_issued < r.units_requested THEN 1 ELSE 0 END)   AS short_in_may_june
FROM fact_request r
JOIN dim_thalassaemia_patient p ON p.patient_id = r.patient_id
JOIN dim_hospital h ON h.hospital_id = p.hospital_id
GROUP BY p.patient_id
ORDER BY short_visits DESC, visits DESC
LIMIT 20;
