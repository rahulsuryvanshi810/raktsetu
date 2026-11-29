# SQL analysis - questions and answers

Warehouse: SQLite (`data/raktsetu.db`, built by `scripts/build_sql.py`). Techniques: CTEs, joins, window functions (RANK, DENSE_RANK, NTILE, LAG, ROW_NUMBER, running SUM), CASE banding, HAVING, self-joins and correlated sub-queries.

## Q1. Network scorecard by component: how much was made, asked for, issued, and wasted?
[`sql/01_network_kpis.sql`](../sql/01_network_kpis.sql) · 4 rows

| component | units_produced | requested | issued | unfilled | fill_rate_pct | expired | expired_pct | total_wastage_pct |
|---|---|---|---|---|---|---|---|---|
| PRBC | 135065 | 129325 | 120329 | 8996 | 93.0 | 11274 | 8.3 | 10.7 |
| PLT | 54922 | 51267 | 35598 | 15669 | 69.4 | 17077 | 31.1 | 35.1 |
| FFP | 135065 | 51250 | 51250 | 0 | 100.0 | 33424 | 24.7 | 28.2 |
| WB | 19468 | 21058 | 17382 | 3676 | 82.5 | 1475 | 7.6 | 9.9 |

## Q2. Month by month: red cells collected vs requested, running balance and month-on-month change.
[`sql/02_monthly_supply_vs_demand.sql`](../sql/02_monthly_supply_vs_demand.sql) · 24 rows

| month | collected | requested | surplus | running_surplus | unfilled | collected_mom_pct |
|---|---|---|---|---|---|---|
| 2024-12 | 5970 | 5952 | 18 | 18 | 352 |  |
| 2025-01 | 7622 | 6014 | 1608 | 1626 | 417 | 27.7 |
| 2025-02 | 7198 | 5200 | 1998 | 3624 | 196 | -5.6 |
| 2025-03 | 7203 | 6218 | 985 | 4609 | 191 | 0.1 |
| 2025-04 | 4641 | 5996 | -1355 | 3254 | 551 | -35.6 |
| 2025-05 | 4102 | 5931 | -1829 | 1425 | 688 | -11.6 |
| 2025-06 | 4541 | 6193 | -1652 | -227 | 1242 | 10.7 |
| 2025-07 | 7210 | 6405 | 805 | 578 | 516 | 58.8 |
| 2025-08 | 8982 | 6449 | 2533 | 3111 | 223 | 24.6 |
| 2025-09 | 7279 | 6358 | 921 | 4032 | 88 | -19.0 |
| 2025-10 | 5131 | 6372 | -1241 | 2791 | 414 | -29.5 |
| 2025-11 | 5011 | 5776 | -765 | 2026 | 580 | -2.3 |

## Q3. Blood-centre league table: fill rate and red-cell expiry, ranked.
[`sql/03_centre_league_table.sql`](../sql/03_centre_league_table.sql) · 10 rows

| bank_id | bank_name | district | ownership | requested | fill_rate_pct | fill_rank | red_cell_expiry_pct | expiry_rank | got_by_transfer |
|---|---|---|---|---|---|---|---|---|---|
| PUN-C | Pune Central Blood Centre | Pune | Government | 42227 | 95.8 | 1 | 14.7 | 10 | 130 |
| SAT | Satara Civil Blood Centre | Satara | Government | 22146 | 93.5 | 2 | 9.3 | 7 | 0 |
| PCMC | Pimpri-Chinchwad Municipal Blood Centre | Pune | Municipal | 33510 | 92.5 | 3 | 7.6 | 6 | 290 |
| KOP | Kolhapur District Blood Centre | Kolhapur | Government | 36804 | 92.2 | 4 | 4.4 | 2 | 0 |
| ICH | Ichalkaranji Textile City Blood Centre | Kolhapur | Charitable trust | 7256 | 91.3 | 5 | 9.3 | 8 | 0 |
| SOL | Solapur Siddheshwar Blood Centre | Solapur | Government | 26436 | 87.4 | 6 | 7.4 | 5 | 0 |
| BAR | Baramati Rural Blood Centre | Pune | Charitable trust | 6592 | 86.6 | 7 | 7.4 | 4 | 0 |
| SAN | Sangli-Miraj Blood Centre | Sangli | Charitable trust | 31797 | 82.4 | 8 | 12.0 | 9 | 0 |
| PUN-H | Hadapsar Seva Blood Centre | Pune | Charitable trust | 38922 | 81.6 | 9 | 0.0 | 1 | 1744 |
| KAR | Karad Krishna Valley Blood Centre | Satara | Hospital-based (private) | 7210 | 70.0 | 10 | 5.5 | 3 | 0 |

## Q4. The paradox: months where one centre could not fill red-cell requests while ANOTHER centre within 260 km let red cells of the SAME blood group expire.
[`sql/04_short_here_expired_there.sql`](../sql/04_short_here_expired_there.sql) · 25 rows

| month | blood_group | short_centre | unfilled | expiring_centre | expired | road_km | units_that_could_have_moved |
|---|---|---|---|---|---|---|---|
| 2025-05 | B+ | PUN-H | 105 | PUN-C | 124 | 10.8 | 105 |
| 2025-05 | O+ | PUN-H | 104 | PUN-C | 156 | 10.8 | 104 |
| 2026-04 | O+ | PCMC | 120 | PUN-C | 96 | 15.1 | 96 |
| 2025-04 | B+ | SAN | 82 | PUN-C | 345 | 252.7 | 82 |
| 2025-04 | B+ | SAN | 82 | SAT | 89 | 137.2 | 82 |
| 2026-05 | O+ | PUN-H | 81 | PUN-C | 155 | 10.8 | 81 |
| 2026-11 | O+ | PUN-H | 80 | PCMC | 181 | 23.6 | 80 |
| 2025-10 | B+ | SAT | 78 | PUN-C | 172 | 120.3 | 78 |
| 2025-04 | O+ | PUN-H | 77 | PUN-C | 314 | 10.8 | 77 |
| 2026-01 | O+ | SOL | 155 | SAN | 67 | 208.6 | 67 |
| 2025-11 | O+ | KOP | 66 | PUN-C | 65 | 259.1 | 65 |
| 2025-11 | O+ | SAT | 94 | PUN-C | 65 | 120.3 | 65 |

## Q5. Stock position on the last day: days of cover for every centre x component x blood group.
[`sql/05_days_of_cover_today.sql`](../sql/05_days_of_cover_today.sql) · 128 rows

| bank_id | component | blood_group | units_on_shelf | avg_daily_demand | days_of_cover | expiring_48h | stock_status |
|---|---|---|---|---|---|---|---|
| PUN-C | PRBC | O- | 0 | 0.27 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PRBC | B- | 0 | 0.79 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PRBC | A- | 0 | 0.43 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PRBC | AB- | 0 | 0.31 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PLT | O+ | 0 | 7.99 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PLT | B+ | 0 | 6.54 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PLT | A+ | 0 | 4.57 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PLT | O- | 0 | 0.01 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PLT | B- | 0 | 0.17 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PLT | A- | 0 | 0.04 | 0.0 | 0 | 1 Stock-out |
| PUN-C | PLT | AB- | 0 | 0.26 | 0.0 | 0 | 1 Stock-out |
| PUN-H | PRBC | B+ | 0 | 9.59 | 0.0 | 0 | 1 Stock-out |

## Q6. First-expiry-first-out check: how old are units when issued? Quartiles via NTILE.
[`sql/06_age_at_issue_fefo.sql`](../sql/06_age_at_issue_fefo.sql) · 4 rows

| component | units_issued | avg_age_days | p25_days | median_days | p75_days | max_days |
|---|---|---|---|---|---|---|
| FFP | 31362 | 328.0 | 284.0 | 361.0 | 364.0 | 364.0 |
| PLT | 35526 | 2.2 | 1.0 | 2.0 | 3.0 | 4.0 |
| PRBC | 118030 | 19.5 | 9.0 | 19.0 | 30.0 | 41.0 |
| WB | 17171 | 14.2 | 5.0 | 13.0 | 23.0 | 34.0 |

## Q7. Where do O-negative red cells go? Universal-donor units given to other groups.
[`sql/07_o_negative_drain.sql`](../sql/07_o_negative_drain.sql) · 9 rows

| recipient_group | urgency | o_neg_units | share_pct |
|---|---|---|---|
| O- | Emergency | 622 | 39.7 |
| O- | Routine | 597 | 38.1 |
| B- | Emergency | 121 | 7.7 |
| O+ | Emergency | 106 | 6.8 |
| A- | Emergency | 79 | 5.0 |
| B+ | Emergency | 20 | 1.3 |
| A+ | Emergency | 14 | 0.9 |
| AB- | Emergency | 5 | 0.3 |
| AB+ | Emergency | 1 | 0.1 |

## Q8. Platelets by calendar month: dengue demand, fill rate, and how many platelets expired.
[`sql/08_platelet_seasonality.sql`](../sql/08_platelet_seasonality.sql) · 12 rows

| month_no | requested | dengue_requested | fill_rate_pct | produced | expired | expired_pct | demand_change_vs_prev_month |
|---|---|---|---|---|---|---|---|
| 1 | 2836 | 254 | 87.9 | 5656 | 2936 | 51.9 |  |
| 2 | 2762 | 185 | 85.7 | 4892 | 2317 | 47.4 | -74.0 |
| 3 | 2832 | 252 | 86.7 | 5167 | 2438 | 47.2 | 70.0 |
| 4 | 2974 | 209 | 80.5 | 3823 | 1355 | 35.4 | 142.0 |
| 5 | 2926 | 263 | 78.4 | 3317 | 935 | 28.2 | -48.0 |
| 6 | 3237 | 443 | 71.7 | 3660 | 1130 | 30.9 | 311.0 |
| 7 | 3841 | 1081 | 78.8 | 4556 | 1375 | 30.2 | 604.0 |
| 8 | 5339 | 2577 | 77.1 | 6246 | 1654 | 26.5 | 1498.0 |
| 9 | 7649 | 4934 | 61.4 | 5396 | 632 | 11.7 | 2310.0 |
| 10 | 8239 | 5284 | 48.7 | 4222 | 172 | 4.1 | 590.0 |
| 11 | 5384 | 2867 | 53.6 | 3436 | 332 | 9.7 | -2855.0 |
| 12 | 3248 | 646 | 78.2 | 4551 | 1801 | 39.6 | -2136.0 |

## Q9. Donor retention: of the donors who first gave in each quarter, how many gave again within 12 months?
[`sql/09_donor_retention_cohorts.sql`](../sql/09_donor_retention_cohorts.sql) · 5 rows

| cohort | new_donors | returned_within_12m | return_rate_pct |
|---|---|---|---|
| 2024-Q4 | 5970 | 3400 | 57.0 |
| 2025-Q1 | 21348 | 10700 | 50.1 |
| 2025-Q2 | 9202 | 3924 | 42.6 |
| 2025-Q3 | 15083 | 4911 | 32.6 |
| 2025-Q4 | 6126 | 1914 | 31.2 |

## Q10. Which kind of camp is worth organising? Units per camp, deferral rate, target hit rate.
[`sql/10_camp_organiser_ranking.sql`](../sql/10_camp_organiser_ranking.sql) · 6 rows

| organiser_type | camps | avg_units_per_camp | deferral_pct | camps_hitting_target_pct | components_per_bag | rank_by_size |
|---|---|---|---|---|---|---|
| Political / social group | 114 | 231.4 | 4.7 | 23.7 | 2.02 | 1 |
| Religious / festival | 175 | 145.6 | 4.6 | 28.6 | 2.16 | 2 |
| College | 194 | 100.0 | 4.6 | 27.8 | 2.08 | 3 |
| Corporate / IT park | 158 | 67.5 | 4.7 | 25.9 | 2.13 | 4 |
| Government office | 113 | 43.7 | 5.1 | 23.0 | 2.13 | 5 |
| Housing society | 212 | 39.1 | 4.4 | 28.8 | 2.07 | 6 |

## Q11. Infection-marker (TTI) reactivity: voluntary vs replacement donors.
[`sql/11_infection_markers_by_donor_type.sql`](../sql/11_infection_markers_by_donor_type.sql) · 2 rows

| donor_type | bags_tested | reactive | reactive_pct | hbv_pct | hcv_pct | hiv_pct | syphilis_pct |
|---|---|---|---|---|---|---|---|
| Replacement | 11799 | 376 | 3.19 | 1.6 | 0.47 | 0.271 | 0.68 |
| Voluntary | 142734 | 2180 | 1.53 | 0.78 | 0.25 | 0.124 | 0.31 |

## Q12. Thalassaemia patients who most often did not get the blood they needed.
[`sql/12_thalassaemia_patients_short.sql`](../sql/12_thalassaemia_patients_short.sql) · 20 rows

| patient_id | blood_group | age | hospital_name | visits | short_visits | short_pct | short_in_may_june |
|---|---|---|---|---|---|---|---|
| T194 | O- | 4 | Satara General Hospital | 34 | 16 | 47.1 | 4 |
| T178 | B- | 3 | Satara General Hospital | 28 | 16 | 57.1 | 4 |
| T192 | O- | 2 | Satara General Hospital | 26 | 13 | 50.0 | 3 |
| T222 | B- | 4 | Solapur General Hospital | 35 | 12 | 34.3 | 4 |
| T234 | O- | 21 | Solapur General Hospital | 30 | 11 | 36.7 | 2 |
| T054 | A- | 25 | Pune General Hospital | 25 | 11 | 44.0 | 2 |
| T047 | B+ | 8 | Pune General Hospital | 31 | 10 | 32.3 | 4 |
| T150 | O+ | 23 | Sangli General Hospital | 32 | 9 | 28.1 | 3 |
| T085 | A- | 11 | Pimpri-Chinchwad General Hospital | 25 | 9 | 36.0 | 3 |
| T017 | B- | 16 | Pune General Hospital | 33 | 8 | 24.2 | 3 |
| T163 | B+ | 5 | Sangli General Hospital | 33 | 8 | 24.2 | 3 |
| T035 | A+ | 12 | Pune General Hospital | 31 | 8 | 25.8 | 2 |

## Q13. Hospitals: emergency fill rate and median turnaround (median via ROW_NUMBER).
[`sql/13_hospital_turnaround.sql`](../sql/13_hospital_turnaround.sql) · 15 rows

| hospital_id | hospital_name | bank_id | emergency_units | emergency_fill_pct | median_tat_minutes | units_from_other_centres |
|---|---|---|---|---|---|---|
| H36 | Karad Maternity & Child Hospital | KAR | 1204 | 72.0 | 40.0 | 0 |
| H35 | Karad Multispeciality Hospital | KAR | 2526 | 76.5 | 40.0 | 0 |
| H34 | Karad General Hospital | KAR | 3147 | 82.3 | 39.0 | 0 |
| H17 | Baramati Maternity & Child Hospital | BAR | 1133 | 88.3 | 40.0 | 41 |
| H31 | Satara Multispeciality Hospital | SAT | 3303 | 89.0 | 40.0 | 165 |
| H33 | Satara Trauma & Ortho Centre | SAT | 2557 | 89.0 | 39.0 | 81 |
| H16 | Baramati Multispeciality Hospital | BAR | 1994 | 89.1 | 40.0 | 93 |
| H28 | Sangli Maternity & Child Hospital | SAN | 1721 | 89.1 | 39.0 | 0 |
| H40 | Solapur Trauma & Ortho Centre | SOL | 2467 | 89.5 | 41.0 | 0 |
| H29 | Sangli Trauma & Ortho Centre | SAN | 2451 | 89.7 | 40.0 | 0 |
| H30 | Satara General Hospital | SAT | 4323 | 90.3 | 41.0 | 231 |
| H39 | Solapur Maternity & Child Hospital | SOL | 1602 | 90.6 | 40.0 | 0 |

## Q14. Inter-centre transfers that happen today (as-is policy): who sends to whom, and how far.
[`sql/14_transfer_network.sql`](../sql/14_transfer_network.sql) · 12 rows

| from_bank_id | to_bank_id | component | transfers | units | road_km | share_of_all_units_pct |
|---|---|---|---|---|---|---|
| PUN-C | PUN-H | PLT | 332 | 973 | 11.0 | 45.0 |
| PUN-C | PUN-H | PRBC | 218 | 478 | 11.0 | 22.1 |
| PCMC | PUN-H | PLT | 105 | 290 | 24.0 | 13.4 |
| PUN-C | PCMC | PRBC | 96 | 203 | 15.0 | 9.4 |
| PUN-H | PUN-C | PLT | 50 | 119 | 11.0 | 5.5 |
| PUN-C | PCMC | PLT | 34 | 77 | 15.0 | 3.6 |
| PUN-H | PCMC | PLT | 6 | 8 | 24.0 | 0.4 |
| PCMC | PUN-C | PLT | 6 | 7 | 15.0 | 0.3 |
| PCMC | PUN-H | PRBC | 2 | 3 | 24.0 | 0.1 |
| PCMC | PUN-C | PRBC | 1 | 2 | 15.0 | 0.1 |
| PUN-H | PCMC | PRBC | 1 | 2 | 24.0 | 0.1 |
| PUN-H | PUN-C | PRBC | 1 | 2 | 11.0 | 0.1 |

## Q15. Who can we call? Donors eligible to give today who have not given for 6+ months.
[`sql/15_lapsed_donor_pool.sql`](../sql/15_lapsed_donor_pool.sql) · 60 rows

| home_bank_id | blood_group | eligible_lapsed_donors | of_which_repeat_donors | avg_days_since_last |
|---|---|---|---|---|
| PUN-C | O- | 175 | 61 | 408.0 |
| KOP | O- | 138 | 45 | 406.0 |
| PUN-C | B- | 136 | 39 | 426.0 |
| KOP | B- | 111 | 28 | 389.0 |
| PUN-C | A- | 106 | 30 | 438.0 |
| PCMC | O- | 106 | 37 | 400.0 |
| PUN-H | O- | 104 | 24 | 408.0 |
| SOL | O- | 103 | 39 | 398.0 |
| PUN-H | B- | 95 | 31 | 400.0 |
| SOL | B- | 89 | 28 | 434.0 |
| SAN | O- | 89 | 29 | 397.0 |
| KOP | A- | 84 | 29 | 414.0 |
