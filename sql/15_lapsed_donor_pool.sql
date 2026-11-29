-- Q15. Who can we call? Donors eligible to give today who have not given for 6+ months.
SELECT home_bank_id, blood_group,
       COUNT(*)                                 AS eligible_lapsed_donors,
       SUM(donations >= 2)                      AS of_which_repeat_donors,
       ROUND(AVG(days_since_last))              AS avg_days_since_last
FROM dim_donor
WHERE donations > 0 AND eligible_now = 1 AND days_since_last > 180
GROUP BY home_bank_id, blood_group
HAVING blood_group LIKE '%-' OR COUNT(*) >= 1500
ORDER BY blood_group LIKE '%-' DESC, eligible_lapsed_donors DESC;
