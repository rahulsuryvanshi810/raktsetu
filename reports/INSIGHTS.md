# RaktSetu - Findings and recommendations

Period: 01 Dec 2024 - 28 Nov 2026 · 10 blood centres · 40 hospitals · 162,014 donor visits · 344,520 blood units · 252,900 units requested.

*Synthetic data generated from documented rules (see `scripts/config.py`). The numbers below are produced by the simulation; they show the method, not the real state of any blood centre.*

## 1. Shortage and wastage happen at the same time
- The network filled **88.8%** of requested units; **28,341 units** were not available when asked for. In the same two years **63,250 units expired** on shelves.
- In **95.8%** of months (red cells, platelets, whole blood), one centre ran short while a different centre in the network let the same component expire.
- Red cells: 93.0% fill, 8.3% of produced units expired. Platelets: 69.4% fill, yet 31.1% expired (5-day shelf life).
- Highest fill: PUN-C (95.8%). Lowest: KAR (70.0%). Most expiry: PUN-C (26.2% of all its units, plasma included).

## 2. Platelets follow dengue, not the calendar of donation camps
- Dengue platelet demand in Sep-Oct is **22.7x** the Jan-Apr level.
- Platelet fill rate is 54.5% in Sep-Nov vs 85.1% in Jan-Apr; but 46.3% of platelets made in Jan-Apr expire (vs 8.7% in Sep-Nov).
- **Action:** prepare platelets on demand (only from triple bags when dengue cases rise) and plan more camps from August, not fewer.

## 3. The summer crunch is predictable
- Centres collect 44.0% fewer units per day in May than in February (51 camps in the two Mays vs 94 in the two Februaries: colleges are closed and regular donors travel).
- Red-cell fill falls to 86.2% in May-June vs 95.8% in Jan-Mar.
- 238 thalassaemia patients need blood every 3-4 weeks; 12.6% of their visits were short of blood overall and **23.7%** in May-June.
- **Action:** book corporate and housing-society camps for April-June in January; run the donor recall list (below) from mid-March.

## 4. Rare groups and rural centres
- Rh-negative patients got 73.2% of red cells asked for vs 92.3% for Rh-positive.
- 22.1% of O-negative red cells were given to patients of other groups (emergency substitution), which drains the only group O-negative patients can receive.
- The three whole-blood-only rural centres filled 82.5%; 5.1% of request lines had to be referred to a centre with a component lab.

## 5. Plasma surplus
- FFP is produced at 2.6x the rate it is used: 65,409 units are in freezers today and 33,424 expired. **Action:** send surplus plasma for fractionation.

## 6. Donors
- Only 43.0% of first-time donors gave again within 12 months; 33.7% of donors have given more than once.
- Women are 11.0% of donors and are deferred 15.0% of the time (mostly low haemoglobin) vs 4.6% overall.
- Replacement donors are 2.1x as likely as voluntary donors to test reactive for an infection marker.
- Donor-return model (Gradient boosting): ROC-AUC 0.703; the top 20% by score return 1.54x as often as average. 66,633 lapsed donors are eligible today; `data/donor_recall_list.csv` ranks the 3,000 to call first (score x shortage at their centre x scarcity of their group).

## 7. Demand forecast
- Weekly demand per centre and component (23 series), back-test on the last 13 weeks (Sep-Nov 2026, the dengue peak). WAPE: 8-week average 21.4%, same week last year 19.9%, **seasonal index 15.0%** (last year's shape x this year's growth), gradient boosting 21.6%.
- With only two years of history the tree model has seen one dengue peak and cannot extrapolate; the simple seasonal index wins and is used for the 8-week forecast (80% interval covered 79.9% of back-test weeks).
- Platelets are where the method matters: WAPE 37.6% with a moving average vs 18.1% with the seasonal index.

## 8. What a networked policy would change (same donations, same requests)
- Fill rate 88.8% -> **91.8%**; unfilled units 28,341 -> 20,858 (**-26.4%**); expired units 63,250 -> 55,996 (-11.5%).
- The cost: 21,906 units moved between centres over two years instead of 2,164.
- The policy: emergency calls to every centre within 260 km, compatible-group issue for routine requests when that group has more than 7 days of cover, and a nightly move of near-expiry units to centres below safe stock.
- Tonight's plan: 24 transfers, 261 units (`data/recommended_transfers.csv`).
