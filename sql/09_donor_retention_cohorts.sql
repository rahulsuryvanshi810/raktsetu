-- Q9. Donor retention: of the donors who first gave in each quarter, how many gave again within 12 months?
WITH ok AS (
    SELECT donor_id, donation_date FROM fact_donation WHERE status = 'Collected'
), first AS (
    SELECT donor_id, MIN(donation_date) AS first_date FROM ok GROUP BY donor_id
), back AS (
    SELECT DISTINCT f.donor_id
    FROM first f JOIN ok o ON o.donor_id = f.donor_id
    WHERE o.donation_date > f.first_date AND o.donation_date <= date(f.first_date, '+365 days')
)
SELECT strftime('%Y', f.first_date) || '-Q' || ((CAST(strftime('%m', f.first_date) AS INT) + 2) / 3) AS cohort,
       COUNT(*)                                                     AS new_donors,
       SUM(b.donor_id IS NOT NULL)                                  AS returned_within_12m,
       ROUND(100.0 * SUM(b.donor_id IS NOT NULL) / COUNT(*), 1)     AS return_rate_pct
FROM first f
LEFT JOIN back b USING (donor_id)
WHERE f.first_date <= date((SELECT MAX(donation_date) FROM ok), '-365 days')
GROUP BY cohort
ORDER BY cohort;
