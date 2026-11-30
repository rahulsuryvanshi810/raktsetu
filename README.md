# RaktSetu · Blood Bank Supply Chain Analytics

**Why do hospitals run short of blood while blood centres throw units away?**

RaktSetu (*rakt* = blood, *setu* = bridge) is an end-to-end data analytics project on a network of
**10 blood centres and 40 hospitals in western Maharashtra** (Pune, Pimpri-Chinchwad, Baramati,
Kolhapur, Ichalkaranji, Sangli, Satara, Karad, Solapur) over two years (Dec 2024 – Nov 2026).
Every blood bag is traced from the donor's chair to a patient, an expiry bin, or a lab discard.

**[Live dashboard →](https://rahulsuryvanshi810.github.io/raktsetu/)** · [Findings](reports/INSIGHTS.md) · [SQL answers](reports/SQL_RESULTS.md) · [Power BI](powerbi/README.md) · [Tableau](tableau/calculated_fields.md)

![Overview](reports/screenshots/overview.png)

| | |
|---|---|
| **Tools** | Python (pandas, NumPy, scikit-learn) · SQL (SQLite: CTEs, window functions) · Power BI (PBIP/TMDL, DAX, RLS, what-if) · Tableau (LOD, table calcs, parameters) · JavaScript + ECharts · pytest · GitHub Actions |
| **Scale** | 162,014 donor visits · 344,520 blood units · 252,900 units requested · 966 donation camps · 111,478 donors · 238 thalassaemia patients |
| **Model** | 17-table star schema: 8 fact tables (units, requests, donations, daily stock, transfers, forecast, policy scenario, plans) + 9 dimensions |

---

## Key findings

| # | Finding | Number |
|---|---|---|
| 1 | **Shortage and wastage at the same time.** The network filled 88.8% of requested units (28,341 short) while 63,250 units expired. In 95.8% of months one centre ran short while another let the same component expire. | 88.8% fill · 63k expired |
| 2 | **Platelets follow dengue, not the camp calendar.** Dengue platelet demand peaks at 22.7× the Jan–Apr level; platelet fill falls to 54.5% in Sep–Nov, yet 46.3% of platelets made in Jan–Apr expire (5-day shelf life). | 54.5% vs 46.3% |
| 3 | **A predictable summer crunch.** Colleges close and camps dry up: red-cell fill drops to 86.2% in May–June and 23.7% of thalassaemia transfusion visits are short. | 23.7% short |
| 4 | **Rare groups lose out.** Rh-negative patients get 73.2% of the red cells they need vs 92.3% for Rh-positive; 22.1% of O-negative units are used for other groups in emergencies. | 73% vs 92% |
| 5 | **Plasma surplus.** FFP is produced at 2.6× the rate it is used: send surplus to fractionation instead of letting it expire. | 2.6× |
| 6 | **Donors don't come back.** Only 43% of first-time donors give again within 12 months; political-rally and college camps bring the least loyal donors. A return model (gradient boosting, ROC-AUC 0.70) ranks 66,633 eligible lapsed donors to call. | 43% return |
| 7 | **Forecasting: simple beats fancy here.** On the 2026 dengue peak, a seasonal index (WAPE 15.0%) beat a moving average (21.4%) and gradient boosting (21.6%): two years of history is one dengue season for an ML model. | WAPE 15% |
| 8 | **A networked policy** (wider emergency calls, compatible-group issue when stock allows, nightly moves of near-expiry units) replayed on the same donations and requests: **−26% units short, −11% units expired**, fill rate 88.8% → 91.8%. | −26% short |

Full write-up with recommendations: **[reports/INSIGHTS.md](reports/INSIGHTS.md)**.

---

## What is in the project

```
raktsetu/
├── scripts/
│   ├── config.py          every business rule the data comes from (blood groups, shelf lives, seasons…)
│   ├── generate_data.py   donors, camps, donations, units, hospital requests
│   ├── engine.py          day-by-day inventory engine (FEFO, substitution, transfers, expiry) + policy what-if
│   ├── analyze.py         KPIs, demand forecast + back-test, donor-return model, recall list, transfer plan
│   ├── build_sql.py       SQLite warehouse + runs the 15 SQL questions
│   └── build_bi_files.py  writes the Power BI project (TMDL) and Tableau workbook
├── data/                  star schema as CSV (17 tables) + forecast, recall list, tonight's transfer plan
├── sql/                   15 business questions in SQL
├── powerbi/               RaktSetu.pbip (open in Power BI Desktop), 92 DAX measures, theme, Power Query
├── tableau/               RaktSetu.twb, flat extract, 16 calculated fields
├── docs/                  the live web dashboard (GitHub Pages)
├── reports/               findings, SQL answers, screenshots
└── tests/                 18 data-quality and business-rule tests
```

### 1. Data generation and the inventory engine (Python)
Unit-level blood bank records are confidential health data, so the data is **synthetic, generated
from documented rules** in [`scripts/config.py`](scripts/config.py): Indian blood-group mix, donor
deferral (15% for women, mostly low haemoglobin), infection-marker positivity (2× for replacement
donors), shelf lives (red cells 35/42 days by bag type, platelets 5, plasma 1 year), the 90/120-day
donation gap, camp seasonality (summer holidays, Shivaji Jayanti, Independence Day, Ganeshotsav,
Diwali), dengue seasonality, demand growth, and thalassaemia patients transfused every 3–4 weeks.

The engine ([`engine.py`](scripts/engine.py)) replays two years day by day: units clear testing,
are issued **first-expiry-first-out**, compatible groups are substituted in emergencies (ABO/Rh
rules for red cells, reversed rules for plasma), centres phone each other when they run out, and
whatever is left expires. **Shortage and wastage are outcomes of the rules, not typed-in numbers.**
The same engine re-runs with a different policy to measure what would change.

### 2. SQL (15 questions)
[`sql/`](sql) answers business questions with CTEs, joins, `RANK`, `DENSE_RANK`, `NTILE`, `LAG`,
`ROW_NUMBER` (median), running sums, `CASE` banding and self-joins, e.g.
*Q4: which centre was short of O+ red cells in the same month another centre within 260 km let O+ expire?*
Answers: [reports/SQL_RESULTS.md](reports/SQL_RESULTS.md).

### 3. Power BI
[`powerbi/RaktSetu/RaktSetu.pbip`](powerbi) is a full Power BI Project (TMDL): 17 tables + Date +
what-if table, 34 relationships (one inactive, used with `USERELATIONSHIP` for expiry dates),
**92 DAX measures** in 6 folders (time intelligence, rolling 12 months, days of cover, safety-stock
what-if, scenario comparison, back-test WAPE, dynamic labels), a **row-level-security role** so each
centre manager sees only their centre, a custom theme, and a 6-page report:
Network overview · Stock & expiry · Shortages · Donors & camps · Forecast & action plan · Network policy.

### Power BI report

| | |
|---|---|
| ![Network overview](reports/screenshots/powerbi-1-network-overview.png) | ![Stock & expiry](reports/screenshots/powerbi-2-stock-expiry.png) |
| ![Shortages](reports/screenshots/powerbi-3-shortages.png) | ![Donors & camps](reports/screenshots/powerbi-4-donors-camps.png) |
| ![Forecast & plan](reports/screenshots/powerbi-5-forecast-plan.png) | ![Network policy](reports/screenshots/powerbi-6-network-policy.png) |

### 4. Tableau
[`tableau/RaktSetu.twb`](tableau) with a flat request-level extract, 16 calculated fields
(LOD: `{FIXED [hospital_name] : …}`, table calcs: `RANK`, `RUNNING_SUM`, `LOOKUP` year-on-year),
3 parameters (target fill rate, Top N, metric swap) and a sheet plan in
[calculated_fields.md](tableau/calculated_fields.md).

### 5. Analytics and ML
- **Demand forecast**: weekly units per centre × component (23 series), 13-week back-test against
  three baselines, 80% prediction interval (covered 79.9% of back-test weeks), 8 weeks ahead.
- **Donor-return model**: logistic regression vs gradient boosting (ROC-AUC 0.68 / 0.70, top-20% lift
  1.5×) → [`data/donor_recall_list.csv`](data/donor_recall_list.csv), ranked by return probability ×
  shortage at the donor's centre × scarcity of their blood group.
- **Transfer plan**: tonight's moves of near-expiry units to centres below safe stock →
  [`data/recommended_transfers.csv`](data/recommended_transfers.csv).

### 6. Web dashboard
[Live on GitHub Pages](https://rahulsuryvanshi810.github.io/raktsetu/): 7 pages, filters for centre /
component / period, light and dark themes, hover tooltips, and a table view behind every chart.

| | |
|---|---|
| ![Stock](reports/screenshots/stock.png) | ![Shortages](reports/screenshots/shortage.png) |
| ![Donors](reports/screenshots/donors.png) | ![Network plan](reports/screenshots/network.png) |

### 7. Data quality
[`tests/test_data.py`](tests/test_data.py): 18 tests: keys and foreign keys, no unit issued after
expiry, every red-cell unit ABO/Rh-compatible with its patient, reactive bags never issued, donation
gaps respected, request arithmetic, units ↔ requests ↔ transfers ↔ stock reconciliation, and the
policy comparison uses identical demand. They run on every push (GitHub Actions).

---

## Run it

```bash
pip install -r requirements.txt
python scripts/generate_data.py   # ~1 min: data + both policy runs
python scripts/analyze.py         # findings, forecast, models, dashboard data
python scripts/build_sql.py       # SQLite warehouse + SQL answers
python scripts/build_bi_files.py  # Power BI project + Tableau workbook (paths point to your copy)
pytest -q
```
Open `docs/index.html` in a browser, or `powerbi/RaktSetu/RaktSetu.pbip` in Power BI Desktop and
click **Refresh**.

## Data dictionary (main tables)

| Table | Grain | Key columns |
|---|---|---|
| `fact_blood_unit` | one blood component bag | component, blood_group, collected/expiry dates, status (Issued / Expired / Discarded / In stock), current centre, request line, age at outcome |
| `fact_request` | one hospital request line | patient category, urgency, component, patient group, units requested / issued / substituted / via transfer / unfilled, turnaround minutes |
| `fact_donation` | one donor visit | source (camp / walk-in), donor type, deferral reason, haemoglobin, bag type, infection-marker result |
| `fact_stock_daily` | centre × component × group × day | units on shelf, expiring in 48 h, average daily demand |
| `fact_transfer` | one inter-centre movement | from, to, units, reason, road km |
| `fact_policy_scenario` | policy × month × component | requested, issued, unfilled, expired, transferred |
| `dim_donor`, `dim_camp`, `dim_blood_centre`, `dim_hospital`, `dim_component`, `dim_blood_group`, `dim_thalassaemia_patient`, `dim_distance` | | |

## Honest limitations
- The data is simulated. The patterns are realistic because the rules are, but the exact numbers
  describe this simulation, not any real blood centre. Centre and hospital names are fictional.
- The ML models find patterns that the generator put there (e.g. corporate-camp donors are more
  loyal); the point is the method, which transfers to real data unchanged.
- Costs (₹ per wasted unit) are assumed processing charges, used only to put wastage in rupees.

---
MIT licensed · Built by **Rahul Suryavanshi** · [GitHub](https://github.com/rahulsuryvanshi810) · [LinkedIn](https://www.linkedin.com/in/rahul-suryvanshi-92546932a)
