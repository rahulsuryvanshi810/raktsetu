"""Generate the Power BI project (PBIP: TMDL semantic model + report), the Power Query file and the
Tableau workbook (.twb) from data/, powerbi/measures.dax and tableau/calculated_fields.md.

    python scripts/build_bi_files.py

Outputs
    powerbi/power_query.m                    paste-in queries for building the model by hand
    powerbi/RaktSetu/RaktSetu.pbip           open in Power BI Desktop (17 tables, RLS role, what-if parameter)
    tableau/requests_flat.csv, tableau/RaktSetu.twb
"""
import json
import random
import re
import shutil
import uuid
from pathlib import Path
from xml.sax.saxutils import quoteattr

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PBI = ROOT / "powerbi"
TAB = ROOT / "tableau"
DATA = ROOT / "data"
NAME = "RaktSetu"
RNG = random.Random(42)  # fixed seed: rebuilding gives the same lineage tags, so git diffs stay small


def q(name):
    """TMDL object name, always quoted."""
    return "'" + name.replace("'", "''") + "'"


def tag():
    return str(uuid.UUID(int=RNG.getrandbits(128), version=4))


def indent(text, n):
    return "\n".join(("\t" * n + line) if line.strip() else "" for line in text.strip("\n").splitlines())


# --------------------------------------------------------------------------- tables
S, D, F, I = "string", "dateTime", "double", "int64"
TABLES = {
    "Blood Units": ("fact_blood_unit.csv", [
        ("unit_id", I), ("donation_id", I), ("bank_id", S), ("component", S), ("blood_group", S),
        ("collected_date", D), ("expiry_date", D), ("status", S), ("status_date", D), ("current_bank_id", S),
        ("line_id", I), ("was_transferred", I), ("source", S), ("age_at_outcome_days", I), ("issued_to_group", S)]),
    "Requests": ("fact_request.csv", [
        ("line_id", I), ("request_id", I), ("request_date", D), ("hospital_id", S), ("bank_id", S),
        ("patient_category", S), ("urgency", S), ("component", S), ("patient_group", S), ("units_requested", I),
        ("referred", I), ("patient_id", S), ("units_issued", I), ("units_exact", I), ("units_substituted", I),
        ("units_via_transfer", I), ("units_unfilled", I), ("transfer_from_bank_id", S), ("tat_minutes", I),
        ("fill_status", S)]),
    "Donations": ("fact_donation.csv", [
        ("donation_id", I), ("donor_id", I), ("bank_id", S), ("donation_date", D), ("source", S), ("camp_id", I),
        ("donor_type", S), ("status", S), ("deferral_reason", S), ("hb_g_dl", F), ("bag_type", S),
        ("volume_ml", I), ("tti_result", S)]),
    "Daily Stock": ("fact_stock_daily.csv", [
        ("stock_date", D), ("bank_id", S), ("component", S), ("blood_group", S), ("units_on_shelf", I),
        ("expiring_48h", I), ("avg_daily_demand", F)]),
    "Transfers": ("fact_transfer.csv", [
        ("transfer_id", I), ("transfer_date", D), ("from_bank_id", S), ("to_bank_id", S), ("component", S),
        ("blood_group", S), ("units", I), ("reason", S), ("road_km", F)]),
    "Forecast": ("fact_forecast.csv", [
        ("bank_id", S), ("component", S), ("week_start", D), ("kind", S), ("units", F), ("forecast", F),
        ("lo", F), ("hi", F)]),
    "Policy Scenario": ("fact_policy_scenario.csv", [
        ("policy", S), ("month", D), ("component", S), ("units_requested", I), ("issued", I), ("unfilled", I),
        ("expired", I), ("units_transferred", I)]),
    "Recommended Transfers": ("recommended_transfers.csv", [
        ("plan_date", D), ("from_bank_id", S), ("to_bank_id", S), ("component", S), ("blood_group", S),
        ("units", I), ("earliest_expiry", D), ("road_km", F), ("from_days_of_cover", F), ("to_days_of_cover", F),
        ("reason", S)]),
    "Donor Recall List": ("donor_recall_list.csv", [
        ("rank", I), ("donor_id", I), ("home_bank_id", S), ("blood_group", S), ("gender", S), ("age_band", S),
        ("donations", I), ("last_donation_date", D), ("days_since_last", I), ("first_channel", S),
        ("p_return", F), ("centre_shortage_pct", F), ("group_shortage_pct", F), ("priority_score", F)]),
    "Centres": ("dim_blood_centre.csv", [
        ("bank_id", S), ("bank_name", S), ("city", S), ("area", S), ("district", S), ("lat", F), ("lon", F),
        ("ownership", S), ("component_lab", S), ("platelet_lab", S), ("sagm", S), ("manager_email", S),
        ("storage_solution", S)]),
    "Hospitals": ("dim_hospital.csv", [
        ("hospital_id", S), ("hospital_name", S), ("city", S), ("bank_id", S), ("ownership", S), ("beds", I),
        ("thalassaemia_daycare", S), ("oncology", S), ("distance_to_bank_km", F)]),
    "Donors": ("dim_donor.csv", [
        ("donor_id", I), ("gender", S), ("age_at_registration", I), ("blood_group", S), ("home_bank_id", S),
        ("first_donor_type", S), ("first_channel", S), ("registered_on", D), ("first_donation_date", D),
        ("last_donation_date", D), ("donations", I), ("visits", I), ("age_band", S), ("days_since_last", I),
        ("eligible_on", D), ("eligible_now", I), ("segment", S), ("returned_within_12m", I)]),
    "Camps": ("dim_camp.csv", [
        ("camp_id", I), ("bank_id", S), ("camp_date", D), ("organiser_type", S), ("camp_name", S), ("city", S),
        ("target_units", I), ("registered_donors", I), ("deferred", I), ("component_units", I),
        ("units_collected", I), ("target_achieved_pct", F)]),
    "Components": ("dim_component.csv", [
        ("component", S), ("component_name", S), ("shelf_life_days", I), ("storage", S),
        ("processing_cost_inr", I), ("sort_order", I)]),
    "Blood Groups": ("dim_blood_group.csv", [
        ("blood_group", S), ("abo", S), ("rh", S), ("population_share", F), ("sort_order", I),
        ("can_donate_red_cells_to", S), ("can_receive_red_cells_from", S)]),
    "Thalassaemia Patients": ("dim_thalassaemia_patient.csv", [
        ("patient_id", S), ("hospital_id", S), ("blood_group", S), ("age", I), ("interval_days", I),
        ("units_per_visit", I)]),
}
KEYS = {("Centres", "bank_id"), ("Hospitals", "hospital_id"), ("Donors", "donor_id"), ("Camps", "camp_id"),
        ("Components", "component"), ("Blood Groups", "blood_group"), ("Thalassaemia Patients", "patient_id")}
SORT_BY = {("Blood Groups", "blood_group"): "sort_order", ("Components", "component"): "sort_order",
           ("Components", "component_name"): "sort_order"}
MTYPE = {S: "type text", D: "type date", F: "type number", I: "Int64.Type"}
PCT_COLS = {"target_achieved_pct", "p_return", "centre_shortage_pct", "group_shortage_pct", "population_share"}
HIDDEN = {"sort_order", "manager_email"}
# summing these columns is meaningless; keep them as plain attributes
NO_SUM = {"unit_id", "donation_id", "line_id", "request_id", "donor_id", "camp_id", "transfer_id", "lat", "lon",
          "hb_g_dl", "age_at_registration", "age", "rank", "interval_days", "shelf_life_days", "processing_cost_inr",
          "days_since_last", "age_at_outcome_days", "tat_minutes", "road_km", "avg_daily_demand",
          "from_days_of_cover", "to_days_of_cover", "priority_score", "distance_to_bank_km", "eligible_now",
          "returned_within_12m", "was_transferred", "referred", "volume_ml", "beds", "units_per_visit"} | PCT_COLS

# (many-side table, column, one-side table, column, active)
RELS = [
    ("Blood Units", "collected_date", "Date", "Date", True), ("Blood Units", "status_date", "Date", "Date", False),
    ("Blood Units", "bank_id", "Centres", "bank_id", True), ("Blood Units", "component", "Components", "component", True),
    ("Blood Units", "blood_group", "Blood Groups", "blood_group", True),
    ("Requests", "request_date", "Date", "Date", True), ("Requests", "bank_id", "Centres", "bank_id", True),
    ("Requests", "hospital_id", "Hospitals", "hospital_id", True),
    ("Requests", "component", "Components", "component", True),
    ("Requests", "patient_group", "Blood Groups", "blood_group", True),
    ("Requests", "patient_id", "Thalassaemia Patients", "patient_id", True),
    ("Donations", "donation_date", "Date", "Date", True), ("Donations", "bank_id", "Centres", "bank_id", True),
    ("Donations", "donor_id", "Donors", "donor_id", True), ("Donations", "camp_id", "Camps", "camp_id", True),
    ("Donors", "blood_group", "Blood Groups", "blood_group", True),
    ("Daily Stock", "stock_date", "Date", "Date", True), ("Daily Stock", "bank_id", "Centres", "bank_id", True),
    ("Daily Stock", "component", "Components", "component", True),
    ("Daily Stock", "blood_group", "Blood Groups", "blood_group", True),
    ("Transfers", "transfer_date", "Date", "Date", True), ("Transfers", "to_bank_id", "Centres", "bank_id", True),
    ("Transfers", "component", "Components", "component", True),
    ("Transfers", "blood_group", "Blood Groups", "blood_group", True),
    ("Forecast", "week_start", "Date", "Date", True), ("Forecast", "bank_id", "Centres", "bank_id", True),
    ("Forecast", "component", "Components", "component", True),
    ("Policy Scenario", "month", "Date", "Date", True),
    ("Policy Scenario", "component", "Components", "component", True),
    ("Recommended Transfers", "to_bank_id", "Centres", "bank_id", True),
    ("Recommended Transfers", "component", "Components", "component", True),
    ("Recommended Transfers", "blood_group", "Blood Groups", "blood_group", True),
    ("Donor Recall List", "home_bank_id", "Centres", "bank_id", True),
    ("Donor Recall List", "blood_group", "Blood Groups", "blood_group", True),
]

DATE_DAX = '''ADDCOLUMNS (
	CALENDAR ( DATE ( 2024, 1, 1 ), DATE ( 2027, 12, 31 ) ),
	"Year", YEAR ( [Date] ),
	"Quarter", "Q" & QUARTER ( [Date] ),
	"Month No", MONTH ( [Date] ),
	"Month", FORMAT ( [Date], "MMM yyyy" ),
	"Month Start", DATE ( YEAR ( [Date] ), MONTH ( [Date] ), 1 ),
	"Month Name", FORMAT ( [Date], "MMM" ),
	"Week Start", [Date] - WEEKDAY ( [Date], 1 ) + 1,
	"Weekday", FORMAT ( [Date], "ddd" ),
	"Weekday No", WEEKDAY ( [Date], 2 ),
	"Season", SWITCH ( TRUE (), MONTH ( [Date] ) IN { 4, 5, 6 }, "Summer lean (Apr-Jun)",
	    MONTH ( [Date] ) IN { 8, 9, 10, 11 }, "Dengue season (Aug-Nov)", "Regular" ),
	"Fiscal Year", "FY" & FORMAT ( IF ( MONTH ( [Date] ) >= 4, YEAR ( [Date] ) + 1, YEAR ( [Date] ) ) - 2000, "00" )
)'''
DATE_COLS = [("Date", D, "d mmm yyyy"), ("Year", I, "0"), ("Quarter", S, None), ("Month No", I, "0"),
             ("Month", S, None), ("Month Start", D, "mmm yyyy"), ("Month Name", S, None),
             ("Week Start", D, "d mmm yyyy"), ("Weekday", S, None), ("Weekday No", I, "0"), ("Season", S, None),
             ("Fiscal Year", S, None)]


def m_query(file, cols):
    names = ", ".join(f'"{c}"' for c, _ in cols)
    nontext = ", ".join(f'"{c}"' for c, t in cols if t != S)
    types = ",\n        ".join(f'{{"{c}", {MTYPE[t]}}}' for c, t in cols)
    return f'''let
    Source  = Csv.Document(File.Contents(DataFolder & "{file}"),
                [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Keep    = Table.SelectColumns(Headers, {{{names}}}),
    Blanks  = Table.ReplaceValue(Keep, "", null, Replacer.ReplaceValue, {{{nontext}}}),
    Typed   = Table.TransformColumnTypes(Blanks, {{
        {types}}}, "en-US")
in
    Typed'''


def write_power_query():
    head = """// =====================================================================
// RaktSetu - Power Query (M)
// 1. Home -> Transform data -> Manage parameters -> New: DataFolder (Text),
//    value = full path of this repo's data folder, ending with "\\"
// 2. For each query below: New Source -> Blank query -> Advanced Editor,
//    paste the block, rename the query to the name in the header.
// Generated by scripts/build_bi_files.py
// =====================================================================
"""
    body = [head] + [f"\n// ---------------- {t} ----------------\n{m_query(f, c)}\n" for t, (f, c) in TABLES.items()]
    (PBI / "power_query.m").write_text("".join(body), encoding="utf-8")


# --------------------------------------------------------------------------- measures from measures.dax
def parse_measures():
    src = (PBI / "measures.dax").read_text(encoding="utf-8")
    out, folder, cur = [], None, None
    for line in src.splitlines():
        m = re.match(r"// Folder: (.+)", line)
        if m:
            folder = m.group(1).strip()
            continue
        if folder is None or line.startswith("//"):
            continue
        m = re.match(r"^([A-Za-z][^=]*?)\s*=\s*(.*)$", line)
        if m and not line.startswith((" ", "\t", "VAR ", "RETURN")):
            cur = {"name": m.group(1).strip(), "expr": [m.group(2)], "folder": folder}
            out.append(cur)
        elif cur is not None:
            cur["expr"].append(line)
    for m in out:
        lines = [l.rstrip() for l in m["expr"]]
        while lines and not lines[-1].strip():
            lines.pop()
        while lines and not lines[0].strip():
            lines.pop(0)
        m["expr"] = "\n".join(lines)
    return out


def fmt(name):
    n = name.lower()
    if name in ("Selected Centre", "Fill Rate Colour", "Cover Colour", "Headline"):
        return None
    if name == "Stock Date":
        return "d mmm yyyy"
    if "%" in name:
        return "0.0%"
    if "(₹)" in name:
        return "₹#,0"
    if any(w in n for w in ("days of cover", "components per bag", "ratio", "demand rate", "avg units per camp",
                            "distance")):
        return "#,0.0"
    return "#,0"


def column(name, dtype, fmt_=None, hidden=False, source=None, expr=None, sort_by=None, key=False, summarize=None):
    head = f"\tcolumn {q(name)}" + (" =\n" + indent(expr, 3) if expr else "")
    props = [f"dataType: {dtype}"]
    if fmt_:
        props.append(f"formatString: {fmt_}")
    if hidden:
        props.append("isHidden")
    if key:
        props.append("isKey")
    props.append(f"lineageTag: {tag()}")
    props.append("summarizeBy: " + (summarize or ("sum" if dtype in ("double", "decimal", "int64") else "none")))
    if source:
        props.append(f"sourceColumn: {source}")
    if sort_by:
        props.append(f"sortByColumn: {q(sort_by)}")
    return head + "\n" + "\n".join("\t\t" + p for p in props) + "\n"


def build_pbip():
    out = PBI / NAME
    if out.exists():
        shutil.rmtree(out)
    sm, rp = out / f"{NAME}.SemanticModel", out / f"{NAME}.Report"
    (sm / "definition" / "tables").mkdir(parents=True)
    (sm / "definition" / "roles").mkdir(parents=True)
    rp.mkdir(parents=True)
    (out / f"{NAME}.pbip").write_text(json.dumps({
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
    (sm / "definition.pbism").write_text(json.dumps({"version": "4.0", "settings": {}}, indent=2), encoding="utf-8")
    (rp / "definition.pbir").write_text(json.dumps({
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}, indent=2),
        encoding="utf-8")
    (rp / "StaticResources" / "RegisteredResources").mkdir(parents=True)
    shutil.copy(PBI / "theme" / "raktsetu_theme.json", rp / "StaticResources" / "RegisteredResources" / "raktsetu_theme.json")

    d = sm / "definition"
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1567\n\n", encoding="utf-8")
    tables = ["_Measures", *TABLES, "Date", "Safety Stock Days"]
    model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull",
             ""] + [f"ref table {q(t)}" for t in tables] + ["", "ref role 'Centre Manager'", "",
                                                             "ref expression DataFolder", ""]
    (d / "model.tmdl").write_text("\n".join(model) + "\n", encoding="utf-8")
    data_dir = str(DATA) + "\\"
    (d / "expressions.tmdl").write_text(
        f'expression DataFolder = "{data_dir}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        f"\tlineageTag: {tag()}\n\n", encoding="utf-8")
    rels = []
    for ft, fc, tt, tc, active in RELS:
        r = f"relationship {tag()}\n"
        if not active:
            r += "\tisActive: false\n"
        r += f"\tfromColumn: {q(ft)}.{q(fc)}\n\ttoColumn: {q(tt)}.{q(tc)}\n"
        rels.append(r)
    (d / "relationships.tmdl").write_text("\n".join(rels), encoding="utf-8")
    # row-level security: a centre manager sees only their own centre
    (d / "roles" / "Centre Manager.tmdl").write_text(
        "role 'Centre Manager'\n\tmodelPermission: read\n\n"
        "\ttablePermission Centres = [manager_email] = USERPRINCIPALNAME()\n\n", encoding="utf-8")

    for t, (file, cols) in TABLES.items():
        body = [f"table {q(t)}", f"\tlineageTag: {tag()}", ""]
        for c, dt in cols:
            f = "0.0%" if c in PCT_COLS else ("d mmm yyyy" if dt == D else ("#,0.00" if dt == F else ("0" if dt == I else None)))
            body.append(column(c, dt, f, hidden=c in HIDDEN, source=c, key=(t, c) in KEYS,
                               sort_by=SORT_BY.get((t, c)), summarize="none" if c in NO_SUM else None))
        body.append(f"\tpartition {q(t)} = m\n\t\tmode: import\n\t\tsource =\n{indent(m_query(file, cols), 4)}\n")
        body.append("\tannotation PBI_ResultType = Table\n")
        (d / "tables" / f"{t}.tmdl").write_text("\n".join(body) + "\n", encoding="utf-8")

    body = ["table Date", "\tdataCategory: Time", f"\tlineageTag: {tag()}", ""]
    for c, dt, f in DATE_COLS:
        sort = {"Month": "Month Start", "Month Name": "Month No", "Weekday": "Weekday No"}.get(c)
        body.append(column(c, dt, f, source=f"[{c}]", sort_by=sort, key=(c == "Date"), summarize="none"))
    body.append(f"\tpartition Date = calculated\n\t\tmode: import\n\t\tsource =\n{indent(DATE_DAX, 4)}\n")
    (d / "tables" / "Date.tmdl").write_text("\n".join(body) + "\n", encoding="utf-8")

    # what-if parameter: safety stock target in days of cover
    body = ["table 'Safety Stock Days'", f"\tlineageTag: {tag()}", "",
            column("Safety Stock Days", I, "0", source="[Value]", summarize="none"),
            "\tpartition 'Safety Stock Days' = calculated\n\t\tmode: import\n\t\tsource = GENERATESERIES ( 1, 10, 1 )\n",
            "\tannotation PBI_WhatIfParameter = true\n"]
    (d / "tables" / "Safety Stock Days.tmdl").write_text("\n".join(body) + "\n", encoding="utf-8")

    measures = parse_measures()
    body = ["table _Measures", f"\tlineageTag: {tag()}", ""]
    for m in measures:
        expr = m["expr"]
        head = f"\tmeasure {q(m['name'])} = " + (expr.strip() if "\n" not in expr else "\n" + indent(expr, 3))
        props = [f"lineageTag: {tag()}"]
        f = fmt(m["name"])
        if f:
            props.append(f"formatString: {f}")
        props.append(f"displayFolder: {m['folder']}")
        body.append(head + "\n" + "\n".join("\t\t" + p for p in props) + "\n")
    body.append(column("Value", I, hidden=True, source="[Value]"))
    body.append("\tpartition _Measures = calculated\n\t\tmode: import\n\t\tsource = { 0 }\n")
    (d / "tables" / "_Measures.tmdl").write_text("\n".join(body) + "\n", encoding="utf-8")

    build_report(rp)
    return len(measures)


# --------------------------------------------------------------------------- report (legacy report.json)
def _field(kind, entity, prop, alias):
    return {kind: {"Expression": {"SourceRef": {"Source": alias}}, "Property": prop}, "Name": f"{entity}.{prop}"}


def visual(vid, vtype, x, y, w, h, roles, title=None):
    """roles: {role: [(kind 'Measure'|'Column', entity, property)]}"""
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
    sv = {"visualType": vtype, "projections": proj,
          "prototypeQuery": {"Version": 2, "From": frm, "Select": select}, "drillFilterOtherVisuals": True}
    if title:
        sv["vcObjects"] = {"title": [{"properties": {
            "show": {"expr": {"Literal": {"Value": "true"}}},
            "text": {"expr": {"Literal": {"Value": "'" + title.replace("'", "''") + "'"}}}}}]}
    cfg = {"name": vid, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 0, "width": w, "height": h}}],
           "singleVisual": sv}
    return {"x": x, "y": y, "z": 0, "width": w, "height": h, "config": json.dumps(cfg), "filters": "[]"}


M = lambda p: ("Measure", "_Measures", p)
C = lambda e, p: ("Column", e, p)


def page(name, display, visuals, ordinal):
    return {"name": name, "displayName": display, "displayOption": 1, "width": 1280, "height": 720,
            "ordinal": ordinal, "config": "{}", "filters": "[]", "visualContainers": visuals}


def cards(prefix, y, items, x0=20, width=1240):
    w = (width - 10 * (len(items) - 1)) / len(items)
    return [visual(f"{prefix}{i}", "card", round(x0 + i * (w + 10)), y, round(w), 96, {"Values": [M(m)]}, t)
            for i, (m, t) in enumerate(items)]


def slicers(prefix, extra=()):
    s = [visual(f"{prefix}date", "slicer", 20, 14, 330, 62, {"Values": [C("Date", "Date")]}, "Period"),
         visual(f"{prefix}bank", "slicer", 360, 14, 300, 62, {"Values": [C("Centres", "bank_name")]}, "Blood centre")]
    x = 670
    for i, (ent, col, title) in enumerate(extra):
        s.append(visual(f"{prefix}x{i}", "slicer", x, 14, 290, 62, {"Values": [C(ent, col)]}, title))
        x += 300
    return s


def build_report(rp):
    p1 = slicers("a", [("Components", "component_name", "Component")]) + cards("ac", 88, [
        ("Units Requested", "Units requested"), ("Fill Rate %", "Fill rate"), ("Units Unfilled", "Units short"),
        ("Units Expired", "Units expired"), ("Wastage %", "Wastage (of produced)"),
        ("Emergency Fill Rate %", "Emergency fill rate")]) + [
        visual("aline", "clusteredColumnChart", 20, 196, 760, 300,
               {"Category": [C("Date", "Month Start")], "Y": [M("Units Unfilled"), M("Units Expired")]},
               "Short here, expired there: units short vs units expired by month"),
        visual("abank", "clusteredBarChart", 796, 196, 464, 300,
               {"Category": [C("Centres", "bank_name")], "Y": [M("Fill Rate %")]}, "Fill rate by blood centre"),
        visual("atab", "tableEx", 20, 512, 1240, 192,
               {"Values": [C("Centres", "bank_name"), C("Centres", "district"), M("Units Requested"),
                           M("Fill Rate %"), M("Units Unfilled"), M("Units Produced"), M("Expiry Rate %"),
                           M("Wasted Value (₹)"), M("Units via Transfer")]}, "Centre scorecard"),
    ]
    p2 = [visual("bbank", "slicer", 20, 14, 300, 62, {"Values": [C("Centres", "bank_name")]}, "Blood centre"),
          visual("bcomp", "slicer", 330, 14, 290, 62, {"Values": [C("Components", "component_name")]}, "Component"),
          visual("bsafe", "slicer", 630, 14, 290, 62, {"Values": [C("Safety Stock Days", "Safety Stock Days")]},
                 "Safety stock target (days)")] + cards("bc", 88, [
        ("Stock on Shelf", "Units on shelf (last day)"), ("Days of Cover", "Days of cover"),
        ("Expiring in 48h", "Expiring in 48 h"), ("Shelves Below Safety Stock", "Shelves below target"),
        ("Units Needed for Safety Stock", "Units needed to reach target")]) + [
        visual("bmat", "pivotTable", 20, 196, 620, 300,
               {"Rows": [C("Centres", "bank_name")], "Columns": [C("Blood Groups", "blood_group")],
                "Values": [M("Days of Cover")]}, "Days of cover: centre x blood group (last day)"),
        visual("btrend", "lineChart", 656, 196, 604, 300,
               {"Category": [C("Date", "Week Start")], "Y": [M("Avg Units on Shelf")],
                "Series": [C("Components", "component_name")]}, "Average units on shelf by week"),
        visual("bexp", "clusteredColumnChart", 20, 512, 620, 192,
               {"Category": [C("Date", "Month Start")], "Y": [M("Units Expired")],
                "Series": [C("Components", "component")]}, "Units expired by month"),
        visual("bage", "clusteredBarChart", 656, 512, 604, 192,
               {"Category": [C("Components", "component_name")], "Y": [M("Median Age at Issue (days)")]},
               "Median age at issue (FEFO check)"),
    ]
    p3 = slicers("c", [("Components", "component_name", "Component")]) + cards("cc", 88, [
        ("Units Unfilled", "Units short"), ("Rh Negative Fill Rate %", "Rh-negative fill"),
        ("Rh Positive Fill Rate %", "Rh-positive fill"), ("O Neg Given to Other Groups %", "O-neg given to others"),
        ("Thalassaemia Short Visits %", "Thalassaemia visits short"), ("Median TAT Emergency (min)",
                                                                       "Median emergency TAT (min)")]) + [
        visual("ccat", "clusteredBarChart", 20, 196, 410, 300,
               {"Category": [C("Requests", "patient_category")], "Y": [M("Units Unfilled")]}, "Units short by patient category"),
        visual("cgrp", "clusteredColumnChart", 440, 196, 400, 300,
               {"Category": [C("Blood Groups", "blood_group")], "Y": [M("Fill Rate %")]}, "Fill rate by blood group"),
        visual("cmon", "lineChart", 850, 196, 410, 300,
               {"Category": [C("Date", "Month Name")], "Y": [M("Fill Rate %")], "Series": [C("Components", "component")]},
               "Fill rate by calendar month"),
        visual("chosp", "tableEx", 20, 512, 1240, 192,
               {"Values": [C("Hospitals", "hospital_name"), C("Hospitals", "beds"), M("Units Requested"),
                           M("Fill Rate %"), M("Emergency Fill Rate %"), M("Median TAT Emergency (min)"),
                           M("Units via Transfer")]}, "Hospitals"),
    ]
    p4 = slicers("d", [("Donations", "source", "Walk-in / camp")]) + cards("dc", 88, [
        ("Donor Visits", "Donor visits"), ("Donations Collected", "Bags collected"), ("Deferral %", "Deferral rate"),
        ("Female Donor %", "Women donors"), ("TTI Reactive %", "Infection-marker reactive"),
        ("Donor Return 12M %", "First-timers back in 12 months")]) + [
        visual("dmon", "clusteredColumnChart", 20, 196, 760, 300,
               {"Category": [C("Date", "Month Start")], "Y": [M("Donations Collected")],
                "Series": [C("Donations", "source")]}, "Bags collected by month (camps dry up in summer)"),
        visual("dcamp", "clusteredBarChart", 796, 196, 464, 300,
               {"Category": [C("Camps", "organiser_type")], "Y": [M("Avg Units per Camp")]}, "Average bags per camp"),
        visual("dtype", "donutChart", 20, 512, 300, 192,
               {"Category": [C("Donations", "donor_type")], "Y": [M("Donations Collected")]}, "Voluntary vs replacement"),
        visual("ddef", "clusteredBarChart", 330, 512, 450, 192,
               {"Category": [C("Donations", "deferral_reason")], "Y": [M("Deferred Visits")]}, "Why donors were deferred"),
        visual("dseg", "clusteredBarChart", 796, 512, 464, 192,
               {"Category": [C("Donors", "segment")], "Y": [M("Unique Donors")]}, "Donor segments"),
    ]
    p5 = [visual("ebank", "slicer", 20, 14, 300, 62, {"Values": [C("Centres", "bank_name")]}, "Blood centre"),
          visual("ecomp", "slicer", 330, 14, 290, 62, {"Values": [C("Components", "component_name")]}, "Component")] + cards(
        "ec", 88, [("Forecast Units", "Forecast: next 8 weeks"), ("Back-test WAPE %", "Back-test error (WAPE)"),
                   ("Recommended Transfer Units", "Units to move tonight"), ("Recall List Donors", "Donors to call"),
                   ("Avg Return Probability %", "Avg return probability")]) + [
        visual("eline", "lineChart", 20, 196, 1240, 260,
               {"Category": [C("Forecast", "week_start")],
                "Y": [M("Actual Weekly Units"), M("Back-test Forecast"), M("Forecast Units"), M("Forecast Low"),
                      M("Forecast High")]}, "Weekly demand: actual, back-test and 8-week forecast"),
        visual("etr", "tableEx", 20, 472, 620, 232,
               {"Values": [C("Recommended Transfers", "from_bank_id"), C("Recommended Transfers", "to_bank_id"),
                           C("Recommended Transfers", "component"), C("Recommended Transfers", "blood_group"),
                           C("Recommended Transfers", "units"), C("Recommended Transfers", "earliest_expiry"),
                           C("Recommended Transfers", "road_km")]}, "Tonight's transfer plan"),
        visual("erec", "tableEx", 656, 472, 604, 232,
               {"Values": [C("Donor Recall List", "rank"), C("Donor Recall List", "donor_id"),
                           C("Donor Recall List", "home_bank_id"), C("Donor Recall List", "blood_group"),
                           C("Donor Recall List", "days_since_last"), C("Donor Recall List", "p_return")]},
               "Donor recall list (call first)"),
    ]
    p6 = [visual("fcomp", "slicer", 20, 14, 300, 62, {"Values": [C("Components", "component_name")]}, "Component")] + cards(
        "fc", 88, [("Scenario Fill As-is %", "Fill rate today"), ("Scenario Fill Smart %", "Fill rate, network policy"),
                   ("Scenario Unfilled Cut %", "Fewer units short"), ("Scenario Expired Cut %", "Fewer units expired"),
                   ("Scenario Transfers Smart", "Units moved (network)")]) + [
        visual("fun", "clusteredColumnChart", 20, 196, 620, 300,
               {"Category": [C("Date", "Month Start")], "Y": [M("Scenario Unfilled As-is"), M("Scenario Unfilled Smart")]},
               "Units short: today vs network policy"),
        visual("fex", "clusteredColumnChart", 656, 196, 604, 300,
               {"Category": [C("Date", "Month Start")], "Y": [M("Scenario Expired As-is"), M("Scenario Expired Smart")]},
               "Units expired: today vs network policy"),
        visual("ftr", "tableEx", 20, 512, 1240, 192,
               {"Values": [C("Transfers", "from_bank_id"), C("Transfers", "to_bank_id"), C("Transfers", "reason"),
                           M("Transfers"), M("Units Transferred"), M("Avg Transfer Distance km")]},
               "Transfers that happen today (as-is)"),
    ]
    theme = {"name": "raktsetu_theme.json", "path": "raktsetu_theme.json", "type": 202}
    report = {
        "config": json.dumps({"version": "5.43", "themeCollection": {"customTheme": {
            "name": "raktsetu_theme.json", "version": "5.43", "type": 2}}, "activeSectionIndex": 0,
            "defaultDrillFilterOtherVisuals": True, "settings": {"useStylableVisualContainerHeader": True}}),
        "layoutOptimization": 0,
        "resourcePackages": [{"resourcePackage": {"name": "RegisteredResources", "type": 1, "items": [theme],
                                                  "disabled": False}}],
        "sections": [page("ReportSection1", "1 Network overview", p1, 0), page("ReportSection2", "2 Stock & expiry", p2, 1),
                     page("ReportSection3", "3 Shortages", p3, 2), page("ReportSection4", "4 Donors & camps", p4, 3),
                     page("ReportSection5", "5 Forecast & action plan", p5, 4),
                     page("ReportSection6", "6 Network policy (what-if)", p6, 5)],
    }
    (rp / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


# --------------------------------------------------------------------------- Tableau workbook
TCOLS = [("line_id", "integer"), ("request_date", "date"), ("month", "date"), ("bank_id", "string"),
         ("bank_name", "string"), ("district", "string"), ("hospital_name", "string"), ("patient_category", "string"),
         ("urgency", "string"), ("component", "string"), ("component_name", "string"), ("patient_group", "string"),
         ("rh", "string"), ("units_requested", "integer"), ("units_issued", "integer"), ("units_unfilled", "integer"),
         ("units_substituted", "integer"), ("units_via_transfer", "integer"), ("tat_minutes", "integer"),
         ("fill_status", "string"), ("lat", "real"), ("lon", "real")]


def write_flat_csv():
    r = pd.read_csv(DATA / "fact_request.csv")
    b = pd.read_csv(DATA / "dim_blood_centre.csv")[["bank_id", "bank_name", "district", "lat", "lon"]]
    h = pd.read_csv(DATA / "dim_hospital.csv")[["hospital_id", "hospital_name"]]
    c = pd.read_csv(DATA / "dim_component.csv")[["component", "component_name"]]
    g = pd.read_csv(DATA / "dim_blood_group.csv")[["blood_group", "rh"]].rename(columns={"blood_group": "patient_group"})
    flat = r.merge(b, on="bank_id").merge(h, on="hospital_id").merge(c, on="component").merge(g, on="patient_group")
    flat["month"] = flat["request_date"].str[:7] + "-01"
    flat[[c for c, _ in TCOLS]].sort_values("line_id").to_csv(TAB / "requests_flat.csv", index=False)
    return len(flat)


def parse_tableau_calcs():
    src = (TAB / "calculated_fields.md").read_text(encoding="utf-8")
    return [(n, f.strip()) for n, f in re.findall(r"\*\*(.+?)\*\*[^\n]*\n```\n(.*?)\n```", src, re.S)]


BOOL_CALCS = {"Is Emergency", "Dengue Season", "Below Target Fill"}
INT_CALCS = {"Fill Rate Rank"}


def build_twb():
    calcs = parse_tableau_calcs()
    params = {"p.Target Fill Rate": ("real", "0.9", ("range", 0.7, 1.0, 0.01)),
              "p.Top N": ("integer", "10", ("range", 5, 40, 1)),
              "p.Metric": ("string", '"Units short"', ("list", ["Units short", "Units requested", "Fill rate"]))}
    x = ["<?xml version='1.0' encoding='utf-8' ?>",
         "<workbook source-build='2024.2.0 (20242.24.0807.0327)' source-platform='win' version='18.1' "
         "xmlns:user='http://www.tableausoftware.com/xml/user'>",
         "  <preferences />", "  <datasources>",
         "    <datasource hasconnection='false' inline='true' name='Parameters' version='18.1'>",
         "      <aliases enabled='yes' />"]
    for n, (dt, val, dom) in params.items():
        if dom[0] == "range":
            x.append(f"      <column caption={quoteattr(n)} datatype='{dt}' name={quoteattr('[' + n + ']')} "
                     f"param-domain-type='range' role='measure' type='quantitative' value='{val}'>")
            x.append(f"        <calculation class='tableau' formula='{val}' />")
            x.append(f"        <range granularity='{dom[3]}' max='{dom[2]}' min='{dom[1]}' />")
        else:
            x.append(f"      <column caption={quoteattr(n)} datatype='string' name={quoteattr('[' + n + ']')} "
                     f"param-domain-type='list' role='measure' type='nominal' value={quoteattr(val)}>")
            x.append(f"        <calculation class='tableau' formula={quoteattr(val)} />")
            x.append("        <members>")
            for mbr in dom[1]:
                x.append(f"          <member value={quoteattr(chr(34) + mbr + chr(34))} />")
            x.append("        </members>")
        x.append("      </column>")
    x.append("    </datasource>")
    x += ["    <datasource caption='Blood requests' inline='true' name='federated.rs0001' version='18.1'>",
          "      <connection class='federated'>", "        <named-connections>",
          "          <named-connection caption='requests_flat' name='textscan.rs0001'>",
          f"            <connection class='textscan' directory={quoteattr(str(TAB).replace(chr(92), '/'))} "
          "filename='requests_flat.csv' password='' server='' />",
          "          </named-connection>", "        </named-connections>",
          "        <relation connection='textscan.rs0001' name='requests_flat.csv' "
          "table='[requests_flat#csv]' type='table'>",
          "          <columns character-set='UTF-8' header='yes' locale='en_US' separator=','>"]
    for i, (c, dt) in enumerate(TCOLS):
        x.append(f"            <column datatype='{dt}' name='{c}' ordinal='{i}' />")
    x += ["          </columns>", "        </relation>", "      </connection>", "      <aliases enabled='yes' />"]
    for n, f in calcs:
        f = re.sub(r"\[(p\.[^\]]+)\]", r"[Parameters].[\1]", f)
        if n in BOOL_CALCS:
            dt, role, typ = "boolean", "dimension", "nominal"
        elif n in INT_CALCS:
            dt, role, typ = "integer", "measure", "quantitative"
        elif n == "Season":
            dt, role, typ = "string", "dimension", "nominal"
        else:
            dt, role, typ = "real", "measure", "quantitative"
        x.append(f"      <column caption={quoteattr(n)} datatype='{dt}' name={quoteattr('[' + n + ']')} "
                 f"role='{role}' type='{typ}'>")
        x.append(f"        <calculation class='tableau' formula={quoteattr(f)} />")
        x.append("      </column>")
    x += ["    </datasource>", "  </datasources>", "  <worksheets>"]
    x += ["    <worksheet name='Start here - drag fields from the Data pane'>", "      <table>", "        <view>",
          "          <datasources />", "          <aggregation value='true' />", "        </view>",
          "        <style />", "        <panes>", "          <pane selection-relaxation-option='selection-relaxation-allow'>",
          "            <view>", "              <breakdown value='auto' />", "            </view>",
          "            <mark class='Automatic' />", "          </pane>", "        </panes>",
          "        <rows />", "        <cols />", "      </table>",
          f"      <simple-id uuid='{{{tag().upper()}}}' />", "    </worksheet>"]
    x += ["  </worksheets>", "</workbook>", ""]
    (TAB / f"{NAME}.twb").write_text("\n".join(x), encoding="utf-8")
    return len(calcs)


if __name__ == "__main__":
    write_power_query()
    n = build_pbip()
    print(f"Power BI: powerbi/{NAME}/{NAME}.pbip ({n} measures, {len(TABLES) + 3} tables, {len(RELS)} relationships, "
          "6 pages, RLS role, what-if parameter)")
    rows = write_flat_csv()
    k = build_twb()
    print(f"Tableau:  tableau/{NAME}.twb ({k} calculated fields, 3 parameters), requests_flat.csv {rows:,} rows")
