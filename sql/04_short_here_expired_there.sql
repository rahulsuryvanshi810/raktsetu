-- Q4. The paradox: months where one centre could not fill red-cell requests while ANOTHER centre
--     within 260 km let red cells of the SAME blood group expire.
WITH short AS (
    SELECT strftime('%Y-%m', request_date) AS month, bank_id, patient_group AS blood_group,
           SUM(units_unfilled) AS unfilled
    FROM fact_request
    WHERE component = 'PRBC'
    GROUP BY 1, 2, 3 HAVING SUM(units_unfilled) > 0
), expired AS (
    SELECT strftime('%Y-%m', status_date) AS month, current_bank_id AS bank_id, blood_group,
           COUNT(*) AS expired
    FROM fact_blood_unit
    WHERE component = 'PRBC' AND status = 'Expired'
    GROUP BY 1, 2, 3
)
SELECT s.month, s.blood_group,
       s.bank_id                       AS short_centre,
       s.unfilled,
       e.bank_id                       AS expiring_centre,
       e.expired,
       d.road_km,
       MIN(s.unfilled, e.expired)      AS units_that_could_have_moved
FROM short s
JOIN expired e      ON e.month = s.month AND e.blood_group = s.blood_group AND e.bank_id <> s.bank_id
JOIN dim_distance d ON d.from_bank_id = e.bank_id AND d.to_bank_id = s.bank_id
WHERE d.road_km <= 260
ORDER BY units_that_could_have_moved DESC
LIMIT 25;
