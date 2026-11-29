-- Q10. Which kind of camp is worth organising? Units per camp, deferral rate, target hit rate.
SELECT organiser_type,
       COUNT(*)                                                    AS camps,
       ROUND(AVG(units_collected), 1)                              AS avg_units_per_camp,
       ROUND(100.0 * SUM(deferred) / SUM(registered_donors), 1)    AS deferral_pct,
       ROUND(100.0 * AVG(units_collected >= target_units), 1)      AS camps_hitting_target_pct,
       ROUND(1.0 * SUM(component_units) / SUM(units_collected), 2) AS components_per_bag,
       DENSE_RANK() OVER (ORDER BY AVG(units_collected) DESC)      AS rank_by_size
FROM dim_camp
GROUP BY organiser_type
ORDER BY rank_by_size;
