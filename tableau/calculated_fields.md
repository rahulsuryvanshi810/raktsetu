# Tableau calculated fields

`scripts/build_bi_files.py` reads every **bold name** + code block below and writes it into
`RaktSetu.twb`, so the workbook opens with all of them ready. Data source: `requests_flat.csv`
(one row per request line, joined to centre, hospital, component and blood group).

Parameters: `p.Target Fill Rate` (0.70-1.00, default 0.90), `p.Top N` (5-40), `p.Metric`
(Units short / Units requested / Fill rate).

## Basic aggregates

**Fill Rate** - share of requested units that were issued
```
SUM([units_issued]) / SUM([units_requested])
```

**Units Short** - units asked for but not available
```
SUM([units_requested]) - SUM([units_issued])
```

**Substitution Rate** - issued units that were a compatible (not identical) blood group
```
SUM([units_substituted]) / SUM([units_issued])
```

**Transfer Share** - issued units that had to come from another centre
```
SUM([units_via_transfer]) / SUM([units_issued])
```

**Median Emergency TAT** - minutes from request to issue, emergencies only
```
MEDIAN(IF [urgency] = "Emergency" THEN [tat_minutes] END)
```

## Row-level flags

**Is Emergency**
```
[urgency] = "Emergency"
```

**Dengue Season** - August to November
```
MONTH([request_date]) >= 8 AND MONTH([request_date]) <= 11
```

**Season** - label used for colour
```
IF MONTH([request_date]) >= 4 AND MONTH([request_date]) <= 6 THEN "Summer lean (Apr-Jun)"
ELSEIF MONTH([request_date]) >= 8 AND MONTH([request_date]) <= 11 THEN "Dengue season (Aug-Nov)"
ELSE "Regular" END
```

## Level of detail (LOD)

**Centre Share of Demand** - this centre's share of all units requested in the network
```
SUM([units_requested]) / MIN({FIXED : SUM([units_requested])})
```

**Hospital Fill Rate (LOD)** - fill rate of each hospital, independent of the view
```
{FIXED [hospital_name] : SUM([units_issued]) / SUM([units_requested])}
```

**Fill Gap vs Network** - centre fill rate minus the whole network's fill rate
```
SUM([units_issued]) / SUM([units_requested]) - MIN({FIXED : SUM([units_issued]) / SUM([units_requested])})
```

## Parameters and table calculations

**Below Target Fill** - flag centres / hospitals under the target parameter
```
SUM([units_issued]) / SUM([units_requested]) < [p.Target Fill Rate]
```

**Selected Metric** - swap the measure with the p.Metric parameter
```
CASE [p.Metric]
WHEN "Units short" THEN SUM([units_requested]) - SUM([units_issued])
WHEN "Units requested" THEN SUM([units_requested])
ELSE SUM([units_issued]) / SUM([units_requested])
END
```

**Fill Rate Rank** - rank of each mark by fill rate (table calculation)
```
RANK(SUM([units_issued]) / SUM([units_requested]))
```

**Running Units Short** - cumulative shortage over time (table calculation along month)
```
RUNNING_SUM(SUM([units_requested]) - SUM([units_issued]))
```

**Fill Rate vs Same Month Last Year** - points of change (table calculation along month)
```
SUM([units_issued]) / SUM([units_requested]) - LOOKUP(SUM([units_issued]) / SUM([units_requested]), -12)
```

## Suggested sheets

1. **Map** - `lat`/`lon` of centres, size = Units Short, colour = Fill Rate (red-green, centre at the target parameter).
2. **Calendar heatmap** - month (columns) x component (rows), colour = Fill Rate, label = Units Short.
3. **Season bars** - Season x component, Fill Rate, with a reference line at `p.Target Fill Rate`.
4. **Hospital league** - hospital_name sorted by Hospital Fill Rate (LOD), filter `Fill Rate Rank <= p.Top N`.
5. **Rh-negative** - rh x patient_group, Fill Rate and Substitution Rate.
6. **Story** - 5 points: the paradox, dengue platelets, summer crunch, rare groups, the network policy.
