"""Generate the RaktSetu dataset: blood centres, hospitals, donors, camps, donations, blood units,
hospital requests, inter-centre transfers and daily stock.

    python scripts/generate_data.py

How it works
1. Supply events: camps and walk-ins create donations; each donor is screened (deferral), the bag is
   tested for infection markers and split into components (PRBC / FFP / platelets, or whole blood at
   centres without a component lab).
2. Demand events: every hospital raises requests by patient category (trauma, surgery, maternity,
   oncology, medical, dengue) plus scheduled thalassaemia transfusions.
3. The inventory engine (engine.py) replays both, day by day, issuing units first-expiry-first-out,
   substituting compatible groups in emergencies, phoning other centres when it runs out, and
   expiring what is left. Shortage and wastage are outcomes of the rules, not typed-in numbers.

Everything is seeded, so the output is identical on every run.
"""
import math
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

import config as C
from engine import Engine

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data"


def haversine(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h)) * 1.25        # x1.25: road distance is longer than straight line


# ======================================================================== dimensions
def build_dims(rng):
    banks = pd.DataFrame(C.BANKS)
    banks["manager_email"] = "manager." + banks["bank_id"].str.lower().str.replace("-", "") + "@raktsetu.example"
    banks["storage_solution"] = np.where(banks["sagm"], "SAGM (42-day red cells)", "CPDA-1 (35-day red cells)")
    dist = {(a["bank_id"], b["bank_id"]): (0 if a is b else round(haversine(a, b), 1))
            for a in C.BANKS for b in C.BANKS}

    rows, hid = [], 1
    for b in C.BANKS:
        for name, own, beds, thal, onco in C.HOSPITAL_TEMPLATES[:C.HOSPITALS_PER_BANK[b["bank_id"]]]:
            size = 1.0 if b["component_lab"] else 0.55           # rural towns: smaller hospitals
            rows.append(dict(hospital_id=f"H{hid:02d}", hospital_name=f"{b['city']} {name}", city=b["city"],
                             bank_id=b["bank_id"], ownership=own, beds=int(round(beds * size * rng.uniform(0.85, 1.15))),
                             thalassaemia_daycare=thal and b["component_lab"], oncology=onco,
                             distance_to_bank_km=round(rng.uniform(1.5, 12.0), 1), template=name))
            hid += 1
    hosp = pd.DataFrame(rows)

    comps = pd.DataFrame([dict(component=k, component_name=v[0], shelf_life_days=v[1], storage=v[2],
                               processing_cost_inr=C.PROCESSING_COST[k], sort_order=i + 1)
                          for i, (k, v) in enumerate(C.COMPONENTS.items())])
    groups = pd.DataFrame([dict(blood_group=g, abo=g[:-1], rh="Positive" if g.endswith("+") else "Negative",
                                population_share=s, sort_order=i + 1,
                                can_donate_red_cells_to=", ".join(r for r in C.GROUPS if g in C.RBC_COMPAT[r]),
                                can_receive_red_cells_from=", ".join(C.RBC_COMPAT[g]))
                           for i, (g, s) in enumerate(zip(C.GROUPS, C.GROUP_SHARE))])
    return banks, hosp, comps, groups, dist


# ======================================================================== supply
class DonorPool:
    def __init__(self, rng):
        self.rng = rng
        self.rows = []                    # donor records
        self.by_bank = defaultdict(list)  # bank -> donor ids
        self.last = {}                    # donor id -> last successful donation date

    def new(self, bank, day, channel, donor_type):
        rng = self.rng
        did = len(self.rows) + 1
        gender = "M" if rng.random() < C.MALE_SHARE else "F"
        age = int(np.clip(rng.normal(31 if channel != "College" else 21, 9 if channel != "College" else 2), 18, 62))
        group = C.GROUPS[rng.choice(8, p=C.GROUP_SHARE)]
        base = C.LOYALTY["Replacement" if donor_type == "Replacement" else channel]
        age_f = 0.8 if age < 25 else (1.15 if age < 45 else 1.0)
        loyalty = min(0.95, base * age_f * (0.75 if gender == "F" else 1.0) * rng.uniform(0.6, 1.4))
        self.rows.append(dict(donor_id=did, gender=gender, age_at_registration=age, blood_group=group,
                              home_bank_id=bank, first_donor_type=donor_type, first_channel=channel,
                              registered_on=day, loyalty=loyalty))
        self.by_bank[bank].append(did)
        return did

    def returning(self, bank, day):
        """Try to find an eligible, willing returning donor of this centre."""
        pool = self.by_bank[bank]
        if not pool:
            return None
        rng = self.rng
        for _ in range(14):
            did = pool[int(rng.integers(len(pool)))]
            r = self.rows[did - 1]
            last = self.last.get(did)
            if last is None or (day - last).days < C.DONATION_GAP[r["gender"]]:
                continue
            if rng.random() < r["loyalty"] * 0.5:
                return did
        return None


def build_supply(rng, banks):
    pool = DonorPool(rng)
    camps, donations, units = [], [], []
    camp_names = defaultdict(int)
    tti_names = [t for t, _ in C.TTI]
    tti_p = np.array([p for _, p in C.TTI])
    camp_types = list(C.CAMP_TYPES)
    camp_share = np.array([v[0] for v in C.CAMP_TYPES.values()])
    camp_share = camp_share / camp_share.sum()

    for b in C.BANKS:
        bid = b["bank_id"]
        for day in C.daterange():
            m = day.month
            slots = []                                    # (source, camp_id)
            # walk-ins (lighter on Sundays; replacement donors come in with patients)
            lam = b["walkin"] * C.WALKIN_SEASON[m] * (0.6 if day.weekday() == 6 else 1.0)
            slots += [("Walk-in", None)] * int(rng.poisson(lam))
            # camps: mostly weekends, roughly camps/month spread over the days
            p_camp = b["camps"] * C.CAMP_SEASON[m] / 30.4 * (1.9 if day.weekday() >= 5 else 0.65)
            for _ in range(int(rng.poisson(p_camp))):
                ct = camp_types[rng.choice(len(camp_types), p=camp_share)]
                if m in C.COLLEGE_CLOSED and ct == "College":
                    ct = "Housing society"
                _, lo, hi = C.CAMP_TYPES[ct]
                registered = int(rng.integers(lo, hi + 1))
                camp_names[(bid, ct)] += 1
                cid = len(camps) + 1
                camps.append(dict(camp_id=cid, bank_id=bid, camp_date=day, organiser_type=ct,
                                  camp_name=f"{ct.split(' /')[0]} camp #{camp_names[(bid, ct)]} - {b['city']}",
                                  city=b["city"], target_units=int(registered * rng.uniform(0.85, 1.25)),
                                  registered_donors=registered))
                slots += [("Camp", cid)] * registered

            for source, cid in slots:
                ctype = camps[cid - 1]["organiser_type"] if cid else "Walk-in"
                dtype = "Voluntary"
                if source == "Walk-in" and rng.random() < C.REPLACEMENT_SHARE[b["ownership"]]:
                    dtype = "Replacement"
                try_key = "Replacement" if dtype == "Replacement" else source
                did = pool.returning(bid, day) if rng.random() < C.REPEAT_TRY[try_key] else None
                if did is None:
                    did = pool.new(bid, day, ctype, dtype)
                donor = pool.rows[did - 1]
                donation_id = len(donations) + 1
                rec = dict(donation_id=donation_id, donor_id=did, bank_id=bid, donation_date=day, source=source,
                           camp_id=cid, donor_type=dtype, status="Collected", deferral_reason=None, hb_g_dl=None,
                           bag_type=None, volume_ml=None, tti_result="Not tested")
                female = donor["gender"] == "F"
                hb = rng.normal(12.9 if female else 14.6, 1.2)
                rec["hb_g_dl"] = round(float(hb), 1)
                if rng.random() < C.DEFERRAL[donor["gender"]]:
                    reasons, ps = zip(*C.DEFERRAL_REASONS)
                    reason = reasons[rng.choice(len(reasons), p=np.array(ps) / sum(ps))]
                    rec.update(status="Deferred", deferral_reason=reason)
                    if reason == "Low haemoglobin":
                        rec["hb_g_dl"] = round(float(rng.uniform(10.2, 12.4)), 1)
                    else:
                        rec["hb_g_dl"] = round(float(max(hb, 12.6)), 1)
                    donations.append(rec)
                    continue
                rec["hb_g_dl"] = round(float(max(hb, 12.5)), 1)
                pool.last[did] = day
                rec["volume_ml"] = 350 if (female or rng.random() < 0.22) else 450
                # infection-marker screening
                x = C.REPLACEMENT_TTI_X if dtype == "Replacement" else 1.0
                hit = rng.random(len(tti_p)) < tti_p * x
                rec["tti_result"] = tti_names[int(np.argmax(hit))] if hit.any() else "Non-reactive"
                # components
                if b["component_lab"]:
                    triple = rng.random() < C.TRIPLE_BAG[source]
                    rec["bag_type"] = "Triple" if triple else "Double"
                    comps = ["PRBC", "FFP"]
                    if triple and b["platelet_lab"] and rng.random() < C.PLATELET_PREP[source]:
                        comps.append("PLT")
                else:
                    rec["bag_type"] = "Single"
                    comps = ["WB"]
                donations.append(rec)
                for comp in comps:
                    shelf = C.COMPONENTS[comp][1]
                    if comp == "PRBC" and not b["sagm"]:
                        shelf = C.CPDA_SHELF
                    if rec["tti_result"] != "Non-reactive":
                        fate = "Discarded - TTI reactive"
                    elif rng.random() < C.QUALITY_DISCARD[comp] * (1.4 if source == "Camp" else 1.0):
                        fate = "Discarded - quality"
                    else:
                        fate = None
                    units.append((len(units) + 1, donation_id, bid, comp, donor["blood_group"], day,
                                  day + timedelta(days=shelf), fate))

    donors = pd.DataFrame(pool.rows)
    camps = pd.DataFrame(camps)
    donations = pd.DataFrame(donations)
    units = pd.DataFrame(units, columns=["unit_id", "donation_id", "bank_id", "component", "blood_group",
                                         "collected_date", "expiry_date", "pre_fate"])
    return donors, camps, donations, units


def opening_stock(rng, units):
    """Units already on the shelf on day one, sized from the first 60 days' supply."""
    first = units[(units["collected_date"] < C.START + timedelta(days=60)) & units["pre_fate"].isna()]
    rate = first.groupby(["bank_id", "component", "blood_group"]).size() / 60
    keep_days = {"PRBC": 12, "WB": 10, "FFP": 120, "PLT": 1.5}
    rows, uid = [], -1
    for (bid, comp, g), r in rate.items():
        shelf = int((units[(units.bank_id == bid) & (units.component == comp)]["expiry_date"]
                     - units[(units.bank_id == bid) & (units.component == comp)]["collected_date"]).iloc[0].days)
        n = int(rng.poisson(r * keep_days[comp]))
        for _ in range(n):
            age = int(rng.integers(1, max(2, min(shelf - 1, int(keep_days[comp] * 2)) + 1)))
            col = C.START - timedelta(days=age)
            rows.append((uid, None, bid, comp, g, col, col + timedelta(days=shelf), None))
            uid -= 1
    op = pd.DataFrame(rows, columns=units.columns)
    return op


# ======================================================================== demand
HOSP_MIX = {   # category multipliers per hospital template
    "General Hospital": {},
    "Multispeciality Hospital": {"Surgery": 1.3},
    "Maternity & Child Hospital": {"Obstetric / maternity": 4.0, "Trauma / accident": 0.1, "Surgery": 0.4,
                                   "Oncology": 0.0, "Medical / anaemia": 0.5, "Dengue": 1.2},
    "Trauma & Ortho Centre": {"Trauma / accident": 3.2, "Surgery": 1.4, "Obstetric / maternity": 0.0,
                              "Oncology": 0.0, "Medical / anaemia": 0.2, "Dengue": 0.3},
    "Cancer & Research Hospital": {"Oncology": 5.5, "Surgery": 0.9, "Trauma / accident": 0.1,
                                   "Obstetric / maternity": 0.0, "Medical / anaemia": 0.6, "Dengue": 0.3},
}


def nearest_component_bank(bid, dist, platelets=False):
    cands = [b["bank_id"] for b in C.BANKS if b["component_lab"] and (b["platelet_lab"] or not platelets)]
    return min(cands, key=lambda x: dist[(bid, x)])


def build_demand(rng, hosp, dist):
    bank = {b["bank_id"]: b for b in C.BANKS}
    lines, patients = [], []
    req_id = 0

    def add_line(day, h, cat, urgent, comp, group, units, patient_id=None):
        b = bank[h["bank_id"]]
        target, referred = h["bank_id"], 0
        if comp == "RBC":
            comp = "PRBC" if b["component_lab"] else "WB"
        if comp in ("FFP", "PLT") and not (b["component_lab"] and (b["platelet_lab"] or comp == "FFP")):
            target, referred = nearest_component_bank(h["bank_id"], dist, comp == "PLT"), 1
        lines.append((req_id, day, h["hospital_id"], target, cat, "Emergency" if urgent else "Routine", comp, group,
                      int(units), referred, patient_id))

    # thalassaemia registry
    for _, h in hosp[hosp["thalassaemia_daycare"]].iterrows():
        for _ in range(C.THAL_PATIENTS_PER_DAYCARE):
            pid = f"T{len(patients) + 1:03d}"
            patients.append(dict(patient_id=pid, hospital_id=h["hospital_id"],
                                 blood_group=C.GROUPS[rng.choice(8, p=C.GROUP_SHARE)],
                                 age=int(rng.integers(2, 26)), interval_days=int(rng.integers(21, 31)),
                                 units_per_visit=1 if rng.random() < 0.55 else 2,
                                 next_due=C.START + timedelta(days=int(rng.integers(0, 30)))))

    hosp_by_id = {h["hospital_id"]: h for h in hosp.to_dict("records")}
    years0 = C.START.year + (C.START.timetuple().tm_yday / 365)
    for day in C.daterange():
        m, sunday = day.month, day.weekday() == 6
        growth = (1 + C.DEMAND_GROWTH) ** ((day.year + day.timetuple().tm_yday / 365) - years0)
        for h in hosp.itertuples(index=False):
            hd = h._asdict()
            for cat, (rate, p_em, comps) in C.CATEGORIES.items():
                lam = rate * h.beds / 100 * HOSP_MIX[h.template].get(cat, 1.0) * C.CATEGORY_SEASON.get(cat, {}).get(m, 1.0)
                lam *= growth * C.DEMAND_SCALE * C.BANK_DEMAND[h.bank_id]
                if cat == "Dengue":                       # a dengue season runs Jun-Jan
                    lam *= C.DENGUE_YEAR.get(day.year if m >= 6 else day.year - 1, 1.0)
                if cat == "Oncology" and not h.oncology:
                    lam *= 0.25
                n = int(rng.poisson(lam))
                for _ in range(n):
                    urgent = rng.random() < p_em
                    if sunday and not urgent and rng.random() > C.SUNDAY_ROUTINE:
                        continue
                    req_id += 1
                    group = C.GROUPS[rng.choice(8, p=C.GROUP_SHARE)]
                    for comp, p, (lo, hi) in comps:
                        if rng.random() < p:
                            add_line(day, hd, cat, urgent, comp, group, rng.integers(lo, hi + 1))
        for p in patients:
            if p["next_due"] == day:
                h = hosp_by_id[p["hospital_id"]]
                req_id += 1
                add_line(day, h, "Thalassaemia", False, "RBC", p["blood_group"], p["units_per_visit"], p["patient_id"])
                p["next_due"] = day + timedelta(days=p["interval_days"])

    cols = ["request_id", "request_date", "hospital_id", "bank_id", "patient_category", "urgency", "component",
            "patient_group", "units_requested", "referred", "patient_id"]
    req = pd.DataFrame(lines, columns=cols)
    req.insert(0, "line_id", np.arange(1, len(req) + 1))
    pats = pd.DataFrame(patients).drop(columns="next_due")
    return req, pats


# ======================================================================== main
def main():
    rng = np.random.default_rng(C.SEED)
    OUT.mkdir(exist_ok=True)
    banks, hosp, comps, groups, dist = build_dims(rng)
    print("supply ...")
    donors, camps, donations, units = build_supply(rng, banks)
    units = pd.concat([opening_stock(rng, units), units], ignore_index=True)
    print("demand ...")
    req, pats = build_demand(rng, hosp, dist)

    print("inventory engine: as-is policy ...")
    eng = Engine(units, req, dist, policy="as_is", seed=C.SEED)
    res = eng.run()
    print("inventory engine: smart policy (scenario) ...")
    smart = Engine(units, req, dist, policy="smart", seed=C.SEED).run()

    # ---------------- finish tables
    u = units.drop(columns="pre_fate").copy()
    u["status"], u["status_date"] = res["status"], res["status_date"]
    u["current_bank_id"], u["line_id"] = res["bank"], res["line"]
    u["was_transferred"] = res["moved"].astype(int)
    u["source"] = np.where(u["donation_id"].isna(), "Opening stock", "Collected")
    u["age_at_outcome_days"] = (pd.to_datetime(u["status_date"]) - pd.to_datetime(u["collected_date"])).dt.days
    u.loc[u["status"].isin(["In stock", "In testing"]), "age_at_outcome_days"] = None
    u["donation_id"] = u["donation_id"].astype("Int64")
    u["line_id"] = u["line_id"].astype("Int64")

    out = res["requests"]
    req = req.join(out)
    u["issued_to_group"] = u["line_id"].map(req.set_index("line_id")["patient_group"])
    req["fill_status"] = np.select([req["units_issued"] >= req["units_requested"], req["units_issued"] > 0],
                                   ["Full", "Partial"], "Unfilled")

    # donors: summary columns
    don_ok = donations[donations["status"] == "Collected"]
    agg = don_ok.groupby("donor_id").agg(first_donation_date=("donation_date", "min"),
                                         last_donation_date=("donation_date", "max"),
                                         donations=("donation_id", "size"))
    donors = donors.join(agg, on="donor_id")
    donors["donations"] = donors["donations"].fillna(0).astype(int)
    donors["visits"] = donors["donor_id"].map(donations.groupby("donor_id").size()).astype(int)
    donors["age_band"] = pd.cut(donors["age_at_registration"], [17, 24, 34, 44, 54, 99],
                                labels=["18-24", "25-34", "35-44", "45-54", "55+"]).astype(str)
    gap = donors["gender"].map(C.DONATION_GAP)
    last = pd.to_datetime(donors["last_donation_date"])
    donors["days_since_last"] = (pd.Timestamp(C.END) - last).dt.days
    donors["eligible_on"] = (last + pd.to_timedelta(gap, unit="D")).dt.date
    donors["eligible_now"] = (donors["days_since_last"] >= gap).astype(int)
    donors["segment"] = np.select(
        [donors["donations"] == 0, donors["donations"] >= 4, donors["donations"] >= 2, donors["days_since_last"] <= 365],
        ["Never donated (deferred)", "Champion (4+)", "Repeat (2-3)", "One-time, recent"], "One-time, lapsed")
    # did a first-time donor give again within 12 months? (only for donors first seen 12+ months before the end)
    okd = don_ok[["donor_id", "donation_date"]].merge(agg[["first_donation_date"]], left_on="donor_id", right_index=True)
    back = okd[(okd.donation_date > okd.first_donation_date) &
               (okd.donation_date <= okd.first_donation_date + timedelta(days=365))].donor_id.unique()
    known = donors["first_donation_date"].notna() & (donors["first_donation_date"] <= C.END - timedelta(days=365))
    donors["returned_within_12m"] = np.where(known, donors["donor_id"].isin(back).astype(int), np.nan)
    donors["returned_within_12m"] = donors["returned_within_12m"].astype("Int64")
    donors["gender"] = donors["gender"].map({"M": "Male", "F": "Female"})
    donors = donors.drop(columns="loyalty")

    # camps: outcomes
    cs = donations[donations["camp_id"].notna()].groupby("camp_id").agg(
        donors_screened=("donation_id", "size"), deferred=("status", lambda s: (s == "Deferred").sum()))
    cu = units[units["donation_id"].isin(donations.loc[donations["camp_id"].notna(), "donation_id"])].merge(
        donations[["donation_id", "camp_id"]], on="donation_id").groupby("camp_id").size().rename("component_units")
    camps = camps.join(cs, on="camp_id").join(cu, on="camp_id")
    camps["units_collected"] = camps["donors_screened"] - camps["deferred"]
    camps["component_units"] = camps["component_units"].fillna(0).astype(int)
    camps["target_achieved_pct"] = (camps["units_collected"] / camps["target_units"]).round(3)
    camps = camps.drop(columns="donors_screened")
    donations["camp_id"] = donations["camp_id"].astype("Int64")
    donations["volume_ml"] = donations["volume_ml"].astype("Int64")
    donors["days_since_last"] = donors["days_since_last"].astype("Int64")
    u["age_at_outcome_days"] = u["age_at_outcome_days"].astype("Int64")
    req["tat_minutes"] = req["tat_minutes"].astype("Int64")

    stock = res["stock"]
    transfers = res["transfers"]

    # ---------------- write
    banks.drop(columns=["walkin", "camps"]).to_csv(OUT / "dim_blood_centre.csv", index=False)
    hosp.drop(columns="template").to_csv(OUT / "dim_hospital.csv", index=False)
    comps.to_csv(OUT / "dim_component.csv", index=False)
    groups.to_csv(OUT / "dim_blood_group.csv", index=False)
    pd.DataFrame([dict(from_bank_id=a, to_bank_id=b, road_km=d) for (a, b), d in dist.items()]).to_csv(
        OUT / "dim_distance.csv", index=False)
    donors.to_csv(OUT / "dim_donor.csv", index=False)
    camps.to_csv(OUT / "dim_camp.csv", index=False)
    pats.to_csv(OUT / "dim_thalassaemia_patient.csv", index=False)
    donations.to_csv(OUT / "fact_donation.csv", index=False)
    u.to_csv(OUT / "fact_blood_unit.csv", index=False)
    req.to_csv(OUT / "fact_request.csv", index=False)
    transfers.to_csv(OUT / "fact_transfer.csv", index=False)
    stock.to_csv(OUT / "fact_stock_daily.csv", index=False)

    # scenario comparison (as-is vs smart policy), monthly, for the analysis step
    def monthly(r, policy):
        rq = req[["request_date", "bank_id", "component", "units_requested"]].copy()
        rq["issued"] = r["requests"]["units_issued"].values
        rq["unfilled"] = rq["units_requested"] - rq["issued"]
        rq["month"] = pd.to_datetime(rq["request_date"]).dt.to_period("M").dt.to_timestamp()
        a = rq.groupby(["month", "component"])[["units_requested", "issued", "unfilled"]].sum()
        st = pd.DataFrame({"status": r["status"], "date": r["status_date"], "component": units["component"].values,
                           "collected": units["donation_id"].notna().values})
        st = st[(st["status"] == "Expired") & st["collected"]]       # opening stock excluded, as in the KPIs
        st["month"] = pd.to_datetime(st["date"]).dt.to_period("M").dt.to_timestamp()
        a["expired"] = st.groupby(["month", "component"]).size()
        tr = r["transfers"]
        if len(tr):
            tr = tr.assign(month=pd.to_datetime(tr["transfer_date"]).dt.to_period("M").dt.to_timestamp())
            a["units_transferred"] = tr.groupby(["month", "component"])["units"].sum()
        a = a.fillna(0).astype(int).reset_index()
        a.insert(0, "policy", policy)
        return a

    scen = pd.concat([monthly(res, "As-is"), monthly(smart, "Smart network")])
    (ROOT / "reports").mkdir(exist_ok=True)
    scen.to_csv(OUT / "fact_policy_scenario.csv", index=False)

    print(f"donors {len(donors):,} | camps {len(camps):,} | donations {len(donations):,} | units {len(u):,} | "
          f"request lines {len(req):,} | transfers {len(transfers):,} | stock rows {len(stock):,}")
    print_check(u, req, scen)


def print_check(u, req, scen):
    a = u[u.source == "Collected"]
    print("\nunit outcomes by component (%):")
    print((pd.crosstab(a["component"], a["status"], normalize="index") * 100).round(1).to_string())
    r = req.groupby("component")[["units_requested", "units_issued"]].sum()
    r["fill_%"] = (r["units_issued"] / r["units_requested"] * 100).round(1)
    print("\n", r.to_string())
    s = scen.groupby("policy")[["units_requested", "issued", "unfilled", "expired", "units_transferred"]].sum()
    print("\n", s.to_string())


if __name__ == "__main__":
    main()
