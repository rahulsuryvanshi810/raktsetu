-- Q7. Where do O-negative red cells go? Universal-donor units given to other groups.
SELECT r.patient_group                                       AS recipient_group,
       r.urgency,
       COUNT(*)                                              AS o_neg_units,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)    AS share_pct
FROM fact_blood_unit u
JOIN fact_request r ON r.line_id = u.line_id
WHERE u.blood_group = 'O-' AND u.component = 'PRBC' AND u.status = 'Issued'
GROUP BY r.patient_group, r.urgency
ORDER BY o_neg_units DESC;
