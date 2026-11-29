-- Q3. Blood-centre league table: fill rate and red-cell expiry, ranked.
WITH fill AS (
    SELECT bank_id, SUM(units_requested) AS requested, SUM(units_issued) AS issued,
           SUM(units_via_transfer) AS got_by_transfer
    FROM fact_request GROUP BY bank_id
), rbc AS (
    SELECT bank_id, COUNT(*) AS rbc_units, SUM(status = 'Expired') AS rbc_expired
    FROM fact_blood_unit
    WHERE source = 'Collected' AND component IN ('PRBC', 'WB')
    GROUP BY bank_id
)
SELECT c.bank_id, c.bank_name, c.district, c.ownership,
       f.requested,
       ROUND(100.0 * f.issued / f.requested, 1)                       AS fill_rate_pct,
       RANK() OVER (ORDER BY 1.0 * f.issued / f.requested DESC)       AS fill_rank,
       ROUND(100.0 * r.rbc_expired / r.rbc_units, 1)                  AS red_cell_expiry_pct,
       RANK() OVER (ORDER BY 1.0 * r.rbc_expired / r.rbc_units)       AS expiry_rank,
       f.got_by_transfer
FROM dim_blood_centre c
JOIN fill f USING (bank_id)
JOIN rbc r USING (bank_id)
ORDER BY fill_rank;
