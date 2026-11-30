# Power BI - RaktSetu

## Open it
1. Open `RaktSetu/RaktSetu.pbip` in Power BI Desktop (free, Windows).
2. If your copy of the repo is not at the path in `DataFolder`, go to **Home → Transform data → Edit parameters**
   and set `DataFolder` to your `raktsetu\data\` folder (ending with `\`). Or run `python scripts/build_bi_files.py`,
   which writes your path in automatically.
3. Click **Refresh now**. The model loads ~1 million rows in about a minute.
4. **File → Save as → .pbix** if you want a single file to share.

## Model
- **Facts:** Blood Units (unit-level, 345k rows), Requests, Donations, Daily Stock, Transfers, Forecast, Policy Scenario,
  Recommended Transfers, Donor Recall List.
- **Dimensions:** Centres, Hospitals, Donors, Camps, Components, Blood Groups, Thalassaemia Patients, Date (DAX calendar
  with Season and Fiscal Year), Safety Stock Days (what-if parameter, 1-10 days).
- **Relationships:** 34, single direction, star shaped. `Blood Units[status_date] → Date` is inactive and is switched on
  with `USERELATIONSHIP` in the wastage measures, so expiry is counted in the month it happened.
- **Row-level security:** role *Centre Manager* filters `Centres[manager_email] = USERPRINCIPALNAME()`.
  Test it with **Modeling → View as → Centre Manager** + *Other user* `manager.kop@raktsetu.example`.

## Measures (92, in `measures.dax`)
| Folder | Examples |
|---|---|
| 1 Demand & fill | Fill Rate %, Emergency Fill Rate %, Median TAT Emergency (min), Fill Rate vs LY %, Units Requested Rolling 12M, Rh Negative Fill Rate %, Thalassaemia Short Visits % |
| 2 Supply & donors | Deferral %, Female Deferral %, TTI Reactive %, Camp Share %, Avg Units per Camp, Donor Return 12M %, Eligible Lapsed Donors, Collections Growth % |
| 3 Stock & wastage | Units Expired (USERELATIONSHIP), Expiry Rate %, Wasted Value (₹), Days of Cover, Shelves Below Safety Stock (what-if), Units Needed for Safety Stock, O Neg Given to Other Groups % |
| 4 Transfers & policy | Scenario Fill As-is % vs Smart %, Scenario Unfilled Cut %, Scenario Expired Cut %, Recommended Transfer Units |
| 5 Forecast & recall | Forecast Units, Forecast Low/High, Back-test WAPE %, Avg Return Probability % |
| 6 Labels | Selected Centre, Headline (dynamic title), Fill Rate Colour / Cover Colour (conditional formatting) |

## Report pages
1. **Network overview** - KPI cards, units short vs expired by month, fill rate by centre, centre scorecard
2. **Stock & expiry** - days-of-cover matrix (centre × blood group), stock trend, expiry by month, age at issue, safety-stock slicer
3. **Shortages** - by patient category, blood group, calendar month; hospital table
4. **Donors & camps** - collections by source, camp types, voluntary vs replacement, deferral reasons, donor segments
5. **Forecast & action plan** - actual vs back-test vs forecast, tonight's transfer plan, donor recall list
6. **Network policy (what-if)** - as-is vs network policy, transfers today

Formatting is built in: branded header band, styled KPI cards, dropdown slicers, and the days-of-cover matrix coloured by the **Cover Colour** measure. Screenshots: `reports/screenshots/powerbi-*.png`.

Tip: apply **Cover Colour** as conditional formatting (Format → Cell elements → Background → Field value) on the
days-of-cover matrix, and use **Headline** as a dynamic title.

`power_query.m` has every query as plain M if you prefer to build the model by hand.
