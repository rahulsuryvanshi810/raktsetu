"""Power BI report layout and formatting for RaktSetu (legacy report.json format inside the PBIP).

Design: 1280 x 720 pages on a warm grey canvas, a deep-red header band with page title and
context line, a row of dropdown slicers, white KPI cards, and white rounded chart panels with a
soft shadow. Colours carry meaning: blue = units short, orange = units expired, fill-rate bars
coloured red / amber / green by the 'Fill Rate Colour' measure, days-of-cover cells by 'Cover Colour'.
"""
import json

INK, INK2, CANVAS, PANEL, LINE, BRAND, BRAND_DARK = "#1F1F24", "#605E5C", "#F3EFEE", "#FFFFFF", "#E6DFDD", "#B3261E", "#7F1D1D"
SHORT, EXPIRED, SMART = "#2A6FDB", "#E8711C", "#1E9E6A"
COMP = {"PRBC": "#2A6FDB", "FFP": "#E8711C", "PLT": "#1E9E6A", "WB": "#E39B17"}


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def col(hex_):
    return {"solid": {"color": lit(f"'{hex_}'")}}


def num(v):
    return lit(f"{v}D")


def text(s):
    return lit("'" + s.replace("'", "''") + "'")


def measure_ref(name):
    return {"expr": {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}}}


# friendly column headers in tables
NICE = {"bank_name": "Blood centre", "district": "District", "hospital_name": "Hospital", "beds": "Beds",
        "from_bank_id": "From", "to_bank_id": "To", "component": "Component", "blood_group": "Group",
        "units": "Units", "earliest_expiry": "Earliest expiry", "road_km": "Road km", "rank": "Rank",
        "donor_id": "Donor", "home_bank_id": "Centre", "days_since_last": "Days since last donation",
        "p_return": "Return probability", "reason": "Reason", "component_name": "Component",
        "patient_category": "Patient category", "organiser_type": "Camp organiser", "segment": "Donor segment",
        "deferral_reason": "Deferral reason", "donor_type": "Donor type", "source": "Source",
        "Units Unfilled": "Units short", "Units Requested": "Units requested", "Fill Rate %": "Fill rate",
        "Units Produced": "Units produced", "Expiry Rate %": "Expiry rate", "Wasted Value (₹)": "Wasted value (₹)",
        "Units via Transfer": "Via transfer", "Emergency Fill Rate %": "Emergency fill",
        "Median TAT Emergency (min)": "Median emergency TAT (min)", "Units Transferred": "Units",
        "Avg Transfer Distance km": "Avg km", "Units Expired": "Units expired",
        "Scenario Unfilled As-is": "Short today", "Scenario Unfilled Smart": "Short (network policy)",
        "Scenario Expired As-is": "Expired today", "Scenario Expired Smart": "Expired (network policy)",
        "Actual Weekly Units": "Actual", "Back-test Forecast": "Back-test", "Forecast Units": "Forecast",
        "Forecast Low": "Low (80%)", "Forecast High": "High (80%)", "Donations Collected": "Bags collected"}

M = lambda p: ("Measure", "_Measures", p)
C = lambda e, p: ("Column", e, p)


def _field(kind, entity, prop, alias):
    return {kind: {"Expression": {"SourceRef": {"Source": alias}}, "Property": prop}, "Name": f"{entity}.{prop}"}


def panel(title=None, title_size=12, title_color=INK, bg=PANEL, border=True, shadow=True):
    vc = {"background": [{"properties": {"show": lit("true"), "color": col(bg), "transparency": num(0)}}],
          "border": [{"properties": {"show": lit("true" if border else "false"), "color": col(LINE), "radius": num(10)}}],
          "dropShadow": [{"properties": {"show": lit("true" if shadow else "false"), "color": col("#000000"),
                                         "transparency": num(88), "preset": lit("'BottomRight'")}}],
          "padding": [{"properties": {"top": num(8), "bottom": num(6), "left": num(10), "right": num(10)}}]}
    if title:
        vc["title"] = [{"properties": {"show": lit("true"), "text": text(title), "fontColor": col(title_color),
                                       "fontSize": num(title_size), "fontFamily": text("Segoe UI Semibold"),
                                       "alignment": lit("'left'")}}]
    else:
        vc["title"] = [{"properties": {"show": lit("false")}}]
    return vc


def visual(vid, vtype, x, y, w, h, roles, title=None, objects=None, vc=None):
    aliases, frm, select, proj = {}, [], [], {}
    for role, fields in roles.items():
        proj[role] = []
        for kind, ent, prop in fields:
            if ent not in aliases:
                aliases[ent] = f"t{len(aliases)}"
                frm.append({"Name": aliases[ent], "Entity": ent, "Type": 0})
            sel = _field(kind, ent, prop, aliases[ent])
            if sel["Name"] not in [s["Name"] for s in select]:
                select.append(sel)
            proj[role].append({"queryRef": f"{ent}.{prop}"})
    sv = {"visualType": vtype, "projections": proj, "prototypeQuery": {"Version": 2, "From": frm, "Select": select},
          "drillFilterOtherVisuals": True, "vcObjects": vc if vc is not None else panel(title)}
    if objects:
        sv["objects"] = objects
    names = {qr: NICE[qr.split(".", 1)[1]] for fields in roles.values() for qr in
             (f"{e}.{p_}" for _, e, p_ in fields) if qr.split(".", 1)[1] in NICE}
    if names:
        sv["columnProperties"] = {k: {"displayName": v} for k, v in names.items()}
    cfg = {"name": vid, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 1, "width": w, "height": h}}],
           "singleVisual": sv}
    return {"x": x, "y": y, "z": 1, "width": w, "height": h, "config": json.dumps(cfg), "filters": "[]"}


def textbox(vid, x, y, w, h, paragraphs, bg=None):
    sv = {"visualType": "textbox", "drillFilterOtherVisuals": True,
          "objects": {"general": [{"properties": {"paragraphs": paragraphs}}]},
          "vcObjects": {"background": [{"properties": {"show": lit("true" if bg else "false"),
                                                       "color": col(bg or "#FFFFFF"), "transparency": num(0)}}],
                        "title": [{"properties": {"show": lit("false")}}],
                        "padding": [{"properties": {"top": num(6), "left": num(18), "right": num(18), "bottom": num(4)}}]}}
    cfg = {"name": vid, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 0, "width": w, "height": h}}],
           "singleVisual": sv}
    return {"x": x, "y": y, "z": 0, "width": w, "height": h, "config": json.dumps(cfg), "filters": "[]"}


def run(value, size, color, bold=False):
    st = {"fontSize": f"{size}pt", "color": color, "fontFamily": "Segoe UI Semibold" if bold else "Segoe UI"}
    if bold:
        st["fontWeight"] = "bold"
    return {"value": value, "textStyle": st}


def header(prefix, number, title, subtitle):
    return [
        textbox(f"{prefix}hdr", 0, 0, 1280, 62, [
            {"textRuns": [run("RaktSetu", 18, "#FFFFFF", True), run("   |   ", 16, "#F2B8B5"),
                          run(f"{number}  {title}", 16, "#FFFFFF", True)]},
            {"textRuns": [run(subtitle, 10, "#F6D7D5")]}], bg=BRAND_DARK),
        textbox(f"{prefix}ftr", 0, 700, 1280, 20, [
            {"textRuns": [run("Synthetic data generated from documented blood-bank rules · 10 blood centres, 40 hospitals, "
                              "western Maharashtra · Dec 2024 - Nov 2026 · Built by Rahul Suryavanshi", 8, INK2)],
             "horizontalTextAlignment": "center"}]),
    ]


def slicer(vid, x, w, ent, colname, title, dropdown=True, y=70, h=56):
    obj = {"header": [{"properties": {"show": lit("false")}}],
           "items": [{"properties": {"fontSize": num(10)}}]}
    if dropdown:
        obj["data"] = [{"properties": {"mode": lit("'Dropdown'")}}]
    return visual(vid, "slicer", x, y, w, h, {"Values": [C(ent, colname)]}, objects=obj,
                  vc=panel(title, title_size=9, title_color=INK2, shadow=False))


def card(vid, x, y, w, h, measure, label, accent=INK):
    obj = {"labels": [{"properties": {"fontSize": num(22), "color": col(accent), "labelDisplayUnits": num(1)}}],
           "categoryLabels": [{"properties": {"show": lit("false")}}]}
    return visual(vid, "card", x, y, w, h, {"Values": [M(measure)]}, objects=obj,
                  vc=panel(label, title_size=9, title_color=INK2))


def cards(prefix, y, items, x0=20, width=1240, h=78):
    w = (width - 12 * (len(items) - 1)) / len(items)
    return [card(f"{prefix}{i}", round(x0 + i * (w + 12)), y, round(w), h, m, t, a)
            for i, (m, t, a) in enumerate((it if len(it) == 3 else (*it, INK)) for it in items)]


def series_colors(pairs):
    return [{"properties": {"fill": col(c)}, "selector": {"metadata": f"_Measures.{m}"}} for m, c in pairs]


def bar_objects(labels=True, series=None, measure_color=None, label_fmt_pct=False):
    o = {"labels": [{"properties": {"show": lit("true" if labels else "false"), "fontSize": num(9),
                                    "color": col(INK2)}}],
         "categoryAxis": [{"properties": {"fontSize": num(9), "labelColor": col(INK2), "showAxisTitle": lit("false")}}],
         "valueAxis": [{"properties": {"fontSize": num(9), "labelColor": col(INK2), "showAxisTitle": lit("false"),
                                       "gridlineColor": col("#EDE8E6")}}],
         "legend": [{"properties": {"show": lit("true"), "position": lit("'Top'"), "fontSize": num(9),
                                     "showTitle": lit("false")}}]}
    if series:
        o["dataPoint"] = series_colors(series)
    if measure_color:
        o["dataPoint"] = [{"properties": {"fill": {"solid": {"color": measure_ref(measure_color)}}},
                           "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]
    return o


def line_objects(series=None):
    o = bar_objects(labels=False, series=series)
    o["lineStyles"] = [{"properties": {"strokeWidth": num(2), "showMarker": lit("true"), "markerSize": num(4)}}]
    return o


def table_objects():
    return {"grid": [{"properties": {"rowPadding": num(3), "gridHorizontalColor": col("#EDE8E6"),
                                     "outlineColor": col(LINE)}}],
            "columnHeaders": [{"properties": {"fontColor": col("#FFFFFF"), "backColor": col(BRAND_DARK),
                                              "fontSize": num(10), "bold": lit("true")}}],
            "values": [{"properties": {"fontSize": num(10), "backColorSecondary": col("#FAF7F6")}}],
            "total": [{"properties": {"bold": lit("true")}}]}


def page(name, display, visuals, ordinal):
    cfg = {"objects": {"background": [{"properties": {"color": col(CANVAS), "transparency": num(0)}}],
                       "outspace": [{"properties": {"color": col(CANVAS)}}]}}
    return {"name": name, "displayName": display, "displayOption": 1, "width": 1280, "height": 720,
            "ordinal": ordinal, "config": json.dumps(cfg), "filters": "[]", "visualContainers": visuals}


def std_slicers(p, extra=()):
    s = [slicer(f"{p}date", 20, 330, "Date", "Date", "Period", dropdown=False),
         slicer(f"{p}bank", 362, 300, "Centres", "bank_name", "Blood centre")]
    x = 674
    for i, (ent, c, t) in enumerate(extra):
        s.append(slicer(f"{p}x{i}", x, 260, ent, c, t))
        x += 272
    return s


def build_pages():
    SUB = "Blood bank supply chain analytics · why hospitals run short while blood centres waste units"
    p1 = header("a", "1", "Network overview", SUB) + std_slicers("a", [("Components", "component_name", "Component")]) + cards(
        "ac", 136, [("Units Requested", "Units requested"), ("Fill Rate %", "Fill rate", BRAND),
                    ("Units Unfilled", "Units short", SHORT), ("Units Expired", "Units expired", EXPIRED),
                    ("Wastage %", "Wastage of produced"), ("Emergency Fill Rate %", "Emergency fill rate")]) + [
        visual("aline", "clusteredColumnChart", 20, 226, 760, 250,
               {"Category": [C("Date", "Month Start")], "Y": [M("Units Unfilled"), M("Units Expired")]},
               "Short here, expired there: units short vs units expired by month",
               objects=bar_objects(labels=False, series=[("Units Unfilled", SHORT), ("Units Expired", EXPIRED)])),
        visual("abankfill", "clusteredBarChart", 792, 226, 468, 250,
               {"Category": [C("Centres", "bank_name")], "Y": [M("Fill Rate %")]},
               "Fill rate by blood centre",
               objects=bar_objects(series=[("Fill Rate %", BRAND)])),
        visual("atab", "tableEx", 20, 486, 1240, 206,
               {"Values": [C("Centres", "bank_name"), C("Centres", "district"), M("Units Requested"), M("Fill Rate %"),
                           M("Units Unfilled"), M("Units Produced"), M("Expiry Rate %"), M("Wasted Value (₹)"),
                           M("Units via Transfer")]}, "Centre scorecard", objects=table_objects()),
    ]
    p2 = header("b", "2", "Stock & expiry", "Days of cover on the last day, stock trend and what expires") + [
        slicer("bbank", 20, 330, "Centres", "bank_name", "Blood centre"),
        slicer("bcomp", 362, 300, "Components", "component_name", "Component"),
        slicer("bsafe", 674, 260, "Safety Stock Days", "Safety Stock Days", "Safety stock target (days)")] + cards(
        "bc", 136, [("Stock on Shelf", "Units on shelf (last day)"), ("Days of Cover", "Days of cover"),
                    ("Expiring in 48h", "Expiring in 48 h", EXPIRED), ("Shelves Below Safety Stock", "Shelves below target", BRAND),
                    ("Units Needed for Safety Stock", "Units needed to reach target")]) + [
        visual("bmat", "pivotTable", 20, 226, 620, 250,
               {"Rows": [C("Centres", "bank_name")], "Columns": [C("Blood Groups", "blood_group")],
                "Values": [M("Days of Cover")]}, "Days of cover: centre x blood group (red < 2 · amber < 5 · green · purple > 20)",
               objects=dict(table_objects(), values=[
                   {"properties": {"fontSize": num(9)}},
                   {"properties": {"backColor": {"solid": {"color": measure_ref("Cover Colour")}},
                                   "fontColor": col("#FFFFFF")},
                    "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": "_Measures.Days of Cover"}}])),
        visual("btrend", "lineChart", 652, 226, 608, 250,
               {"Category": [C("Date", "Week Start")], "Y": [M("Avg Units on Shelf")],
                "Series": [C("Components", "component")]}, "Average units on shelf by week (red cells, platelets, whole blood)", objects=line_objects()),
        visual("bexp", "clusteredColumnChart", 20, 486, 620, 206,
               {"Category": [C("Date", "Month Start")], "Y": [M("Units Expired")], "Series": [C("Components", "component")]},
               "Units expired by month and component", objects=bar_objects(labels=False)),
        visual("bage", "clusteredBarChart", 652, 486, 608, 206,
               {"Category": [C("Components", "component_name")], "Y": [M("Median Age at Issue (days)")]},
               "Median age at issue in days, red cells & platelets (FEFO check)", objects=bar_objects(series=[("Median Age at Issue (days)", SHORT)])),
    ]
    p3 = header("c", "3", "Shortages", "Who goes without: patient categories, blood groups, seasons and hospitals") + std_slicers(
        "c", [("Components", "component_name", "Component")]) + cards(
        "cc", 136, [("Units Unfilled", "Units short", SHORT), ("Rh Negative Fill Rate %", "Rh-negative fill rate", BRAND),
                    ("Rh Positive Fill Rate %", "Rh-positive fill rate"), ("O Neg Given to Other Groups %", "O-neg given to others"),
                    ("Thalassaemia Short Visits %", "Thalassaemia visits short", BRAND),
                    ("Median TAT Emergency (min)", "Median emergency TAT (min)")]) + [
        visual("ccat", "clusteredBarChart", 20, 226, 410, 250,
               {"Category": [C("Requests", "patient_category")], "Y": [M("Units Unfilled")]}, "Units short by patient category",
               objects=bar_objects(series=[("Units Unfilled", SHORT)])),
        visual("cgrp", "clusteredColumnChart", 442, 226, 400, 250,
               {"Category": [C("Blood Groups", "blood_group")], "Y": [M("Fill Rate %")]}, "Fill rate by blood group",
               objects=bar_objects(series=[("Fill Rate %", BRAND)])),
        visual("cmon", "lineChart", 854, 226, 406, 250,
               {"Category": [C("Date", "Month Name")], "Y": [M("Fill Rate %")], "Series": [C("Components", "component")]},
               "Fill rate by calendar month (dengue Sep-Nov, summer May-Jun)", objects=line_objects()),
        visual("chosp", "tableEx", 20, 486, 1240, 206,
               {"Values": [C("Hospitals", "hospital_name"), C("Hospitals", "beds"), M("Units Requested"), M("Fill Rate %"),
                           M("Emergency Fill Rate %"), M("Median TAT Emergency (min)"), M("Units via Transfer")]},
               "Hospitals", objects=table_objects()),
    ]
    p4 = header("d", "4", "Donors & camps", "Where the blood comes from, who is deferred and who comes back") + std_slicers(
        "d", [("Donations", "source", "Walk-in / camp")]) + cards(
        "dc", 136, [("Donor Visits", "Donor visits"), ("Donations Collected", "Bags collected"), ("Deferral %", "Deferral rate"),
                    ("Female Donor %", "Women donors"), ("TTI Reactive %", "Infection-marker reactive", BRAND),
                    ("Donor Return 12M %", "First-timers back in 12 months")]) + [
        visual("dmon", "columnChart", 20, 226, 760, 250,
               {"Category": [C("Date", "Month Start")], "Y": [M("Donations Collected")], "Series": [C("Donations", "source")]},
               "Bags collected by month: camps dry up in summer", objects=bar_objects(labels=False)),
        visual("dcamp", "clusteredBarChart", 792, 226, 468, 250,
               {"Category": [C("Camps", "organiser_type")], "Y": [M("Avg Units per Camp")]}, "Average bags per camp, by organiser",
               objects=bar_objects(series=[("Avg Units per Camp", SHORT)])),
        visual("dtype", "donutChart", 20, 486, 300, 206,
               {"Category": [C("Donations", "donor_type")], "Y": [M("Donations Collected")]}, "Voluntary vs replacement",
               objects={"legend": [{"properties": {"show": lit("true"), "position": lit("'Bottom'")}}],
                        "labels": [{"properties": {"labelStyle": lit("'Percent of total'")}}]}),
        visual("ddef", "clusteredBarChart", 332, 486, 448, 206,
               {"Category": [C("Donations", "deferral_reason")], "Y": [M("Deferred Visits")]}, "Why donors were deferred",
               objects=bar_objects(series=[("Deferred Visits", EXPIRED)])),
        visual("dseg", "clusteredBarChart", 792, 486, 468, 206,
               {"Category": [C("Donors", "segment")], "Y": [M("Unique Donors")]}, "Donor segments",
               objects=bar_objects(series=[("Unique Donors", SMART)])),
    ]
    p5 = header("e", "5", "Forecast & action plan", "Next 8 weeks of demand, tonight's transfers and the donors to call") + [
        slicer("ebank", 20, 330, "Centres", "bank_name", "Blood centre"),
        slicer("ecomp", 362, 300, "Components", "component_name", "Component")] + cards(
        "ec", 136, [("Forecast Units", "Forecast: next 8 weeks"), ("Back-test WAPE %", "Back-test error (WAPE)"),
                    ("Recommended Transfer Units", "Units to move tonight", SHORT), ("Recall List Donors", "Donors to call"),
                    ("Avg Return Probability %", "Avg return probability", SMART)]) + [
        visual("eline", "lineChart", 20, 226, 1240, 250,
               {"Category": [C("Forecast", "week_start")],
                "Y": [M("Actual Weekly Units"), M("Back-test Forecast"), M("Forecast Units"), M("Forecast Low"), M("Forecast High")]},
               "Weekly demand: actual, back-test and 8-week forecast with 80% interval",
               objects=line_objects(series=[("Actual Weekly Units", SHORT), ("Back-test Forecast", EXPIRED),
                                            ("Forecast Units", BRAND), ("Forecast Low", "#C8C6C4"), ("Forecast High", "#C8C6C4")])),
        visual("etr", "tableEx", 20, 486, 620, 206,
               {"Values": [C("Recommended Transfers", "from_bank_id"), C("Recommended Transfers", "to_bank_id"),
                           C("Recommended Transfers", "component"), C("Recommended Transfers", "blood_group"),
                           C("Recommended Transfers", "units"), C("Recommended Transfers", "earliest_expiry"),
                           C("Recommended Transfers", "road_km")]}, "Tonight's transfer plan", objects=table_objects()),
        visual("erec", "tableEx", 652, 486, 608, 206,
               {"Values": [C("Donor Recall List", "rank"), C("Donor Recall List", "donor_id"),
                           C("Donor Recall List", "home_bank_id"), C("Donor Recall List", "blood_group"),
                           C("Donor Recall List", "days_since_last"), C("Donor Recall List", "p_return")]},
               "Donor recall list (call first)", objects=table_objects()),
    ]
    p6 = header("f", "6", "Network policy (what-if)", "Same donations, same requests: what changes if centres work as one network") + [
        slicer("fcomp", 20, 330, "Components", "component_name", "Component")] + cards(
        "fc", 136, [("Scenario Fill As-is %", "Fill rate today"), ("Scenario Fill Smart %", "Fill rate, network policy", SMART),
                    ("Scenario Unfilled Cut %", "Fewer units short", SMART), ("Scenario Expired Cut %", "Fewer units expired", SMART),
                    ("Scenario Transfers Smart", "Units moved (network)")]) + [
        visual("fun", "clusteredColumnChart", 20, 226, 620, 250,
               {"Category": [C("Date", "Month Start")], "Y": [M("Scenario Unfilled As-is"), M("Scenario Unfilled Smart")]},
               "Units short: today vs network policy",
               objects=bar_objects(labels=False, series=[("Scenario Unfilled As-is", SHORT), ("Scenario Unfilled Smart", SMART)])),
        visual("fex", "clusteredColumnChart", 652, 226, 608, 250,
               {"Category": [C("Date", "Month Start")], "Y": [M("Scenario Expired As-is"), M("Scenario Expired Smart")]},
               "Units expired: today vs network policy",
               objects=bar_objects(labels=False, series=[("Scenario Expired As-is", EXPIRED), ("Scenario Expired Smart", SMART)])),
        visual("ftr", "tableEx", 20, 486, 1240, 206,
               {"Values": [C("Transfers", "from_bank_id"), C("Transfers", "to_bank_id"), C("Transfers", "reason"),
                           M("Transfers"), M("Units Transferred"), M("Avg Transfer Distance km")]},
               "Transfers that happen today (as-is)", objects=table_objects()),
    ]
    return [page("ReportSection1", "1 Network overview", p1, 0), page("ReportSection2", "2 Stock & expiry", p2, 1),
            page("ReportSection3", "3 Shortages", p3, 2), page("ReportSection4", "4 Donors & camps", p4, 3),
            page("ReportSection5", "5 Forecast & action plan", p5, 4), page("ReportSection6", "6 Network policy", p6, 5)]
