"""Analysis layer: KPIs and findings, weekly demand forecast, donor-return model, donor recall list,
transfer recommendations for today, and the data file for the web dashboard.

    python scripts/analyze.py

Reads data/*.csv (from generate_data.py). Writes
    data/fact_forecast.csv              weekly demand: back-test (last 13 weeks) + next 8 weeks
    data/donor_recall_list.csv          eligible lapsed donors ranked by chance of coming back x need
    data/recommended_transfers.csv      units to move tonight (near expiry -> centres running low)
    reports/insights.json, reports/INSIGHTS.md
    docs/data.js                        everything the web dashboard needs (pre-aggregated)
"""
import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.compose import ColumnTransformer

import config as C

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data"
REP = ROOT / "reports"
END = pd.Timestamp(C.END)


def load():
    t = {}
    t["bank"] = pd.read_csv(D / "dim_blood_centre.csv")
    t["hosp"] = pd.read_csv(D / "dim_hospital.csv")
    t["donor"] = pd.read_csv(D / "dim_donor.csv", parse_dates=["first_donation_date", "last_donation_date"])
    t["camp"] = pd.read_csv(D / "dim_camp.csv", parse_dates=["camp_date"])
    t["thal"] = pd.read_csv(D / "dim_thalassaemia_patient.csv")
    t["don"] = pd.read_csv(D / "fact_donation.csv", parse_dates=["donation_date"])
    t["unit"] = pd.read_csv(D / "fact_blood_unit.csv", parse_dates=["collected_date", "expiry_date", "status_date"])
    t["req"] = pd.read_csv(D / "fact_request.csv", parse_dates=["request_date"])
    t["tr"] = pd.read_csv(D / "fact_transfer.csv", parse_dates=["transfer_date"])
    t["stock"] = pd.read_csv(D / "fact_stock_daily.csv", parse_dates=["stock_date"])
    t["scen"] = pd.read_csv(D / "fact_policy_scenario.csv", parse_dates=["month"])
    t["dist"] = pd.read_csv(D / "dim_distance.csv")
    return t


def pct(a, b):
    return round(float(a) / float(b) * 100, 1) if b else 0.0


# ============================================================================ KPIs / findings
def findings(t):
    u, r, don, stock = t["unit"], t["req"], t["don"], t["stock"]
    col = u[u["source"] == "Collected"]
    f = {}
    f["period"] = f"{C.START:%d %b %Y} - {C.END:%d %b %Y}"
    f["centres"], f["hospitals"] = len(t["bank"]), len(t["hosp"])
    f["donors"] = int((t["donor"]["visits"] > 0).sum())
    f["donations_collected"] = int((don["status"] == "Collected").sum())
    f["donor_visits"] = len(don)
    f["deferral_pct"] = pct((don["status"] == "Deferred").sum(), len(don))
    f["deferral_pct_female"] = pct(((don["status"] == "Deferred") & don["donor_id"].isin(
        t["donor"].loc[t["donor"]["gender"] == "Female", "donor_id"])).sum(),
        don["donor_id"].isin(t["donor"].loc[t["donor"]["gender"] == "Female", "donor_id"]).sum())
    f["female_donor_share_pct"] = pct((t["donor"]["gender"] == "Female").sum(), len(t["donor"]))
    f["units_produced"] = len(col)
    f["camps"] = len(t["camp"])
    f["units_requested"] = int(r["units_requested"].sum())
    f["units_issued"] = int(r["units_issued"].sum())
    f["fill_rate_pct"] = pct(r["units_issued"].sum(), r["units_requested"].sum())
    f["units_unfilled"] = int(r["units_unfilled"].sum())
    f["emergency_fill_pct"] = pct(r.loc[r.urgency == "Emergency", "units_issued"].sum(),
                                  r.loc[r.urgency == "Emergency", "units_requested"].sum())
    f["routine_fill_pct"] = pct(r.loc[r.urgency == "Routine", "units_issued"].sum(),
                                r.loc[r.urgency == "Routine", "units_requested"].sum())
    f["units_expired"] = int((col["status"] == "Expired").sum())
    f["wastage_pct"] = pct((col["status"].str.startswith(("Expired", "Discarded"))).sum(), len(col))
    by = {}
    for c in C.COMPONENTS:
        cu, cr = col[col.component == c], r[r.component == c]
        by[c] = dict(produced=len(cu), expired=int((cu.status == "Expired").sum()),
                     expired_pct=pct((cu.status == "Expired").sum(), len(cu)),
                     requested=int(cr.units_requested.sum()), issued=int(cr.units_issued.sum()),
                     fill_pct=pct(cr.units_issued.sum(), cr.units_requested.sum()),
                     unfilled=int(cr.units_unfilled.sum()))
    f["by_component"] = by

    # the paradox: same month, same component, a centre wastes units while another runs short
    rm = r.assign(m=r.request_date.dt.to_period("M")).groupby(["m", "bank_id", "component"])["units_unfilled"].sum()
    em = col[col.status == "Expired"].assign(m=lambda x: x.status_date.dt.to_period("M")).groupby(
        ["m", "current_bank_id", "component"]).size()
    em.index.names = ["m", "bank_id", "component"]
    both = pd.concat([rm.rename("short"), em.rename("expired")], axis=1).fillna(0).reset_index()
    p = both[both.component.isin(["PRBC", "PLT", "WB"])]

    def cross(g):   # a centre was short while a different centre let the same component expire
        short, exp_ = set(g.loc[g["short"] > 0, "bank_id"]), set(g.loc[g["expired"] > 0, "bank_id"])
        return any(a != b for a in short for b in exp_)
    months_both = p.groupby(["m", "component"]).apply(cross, include_groups=False)
    f["paradox_month_pct"] = pct(months_both.sum(), len(months_both))

    # seasonality of platelets
    plt_m = r[r.component == "PLT"].assign(m=r.request_date.dt.month).groupby("m")[["units_requested", "units_issued"]].sum()
    f["plt_fill_dengue_pct"] = pct(plt_m.loc[[9, 10, 11]].units_issued.sum(), plt_m.loc[[9, 10, 11]].units_requested.sum())
    f["plt_fill_offseason_pct"] = pct(plt_m.loc[[1, 2, 3, 4]].units_issued.sum(), plt_m.loc[[1, 2, 3, 4]].units_requested.sum())
    pe = col[(col.component == "PLT") & (col.status == "Expired")].collected_date.dt.month.value_counts()
    pp = col[col.component == "PLT"].collected_date.dt.month.value_counts()
    f["plt_expired_offseason_pct"] = pct(pe.reindex([1, 2, 3, 4]).sum(), pp.reindex([1, 2, 3, 4]).sum())
    f["plt_expired_dengue_pct"] = pct(pe.reindex([9, 10, 11]).sum(), pp.reindex([9, 10, 11]).sum())
    dm = r[(r.component == "PLT") & (r.patient_category == "Dengue")].assign(m=r.request_date.dt.month)
    f["dengue_peak_x"] = round(dm[dm.m.isin([9, 10])].units_requested.sum() / 2 /
                               max(1, dm[dm.m.isin([1, 2, 3, 4])].units_requested.sum() / 4), 1)

    # summer red-cell crunch
    rb = r[r.component.isin(["PRBC", "WB"])].assign(m=r.request_date.dt.month)
    mm = rb.groupby("m")[["units_requested", "units_issued"]].sum()
    f["rbc_fill_summer_pct"] = pct(mm.loc[[5, 6]].units_issued.sum(), mm.loc[[5, 6]].units_requested.sum())
    f["rbc_fill_winter_pct"] = pct(mm.loc[[1, 2, 3]].units_issued.sum(), mm.loc[[1, 2, 3]].units_requested.sum())
    dm2 = don[don.status == "Collected"].assign(m=don.donation_date.dt.month).groupby("m").size()
    f["collections_may_vs_feb_pct"] = round((dm2.loc[5] / 31) / (dm2.loc[2] / 28.25) * 100 - 100, 1)
    camp_m = t["camp"].camp_date.dt.month.value_counts()
    f["camps_may"], f["camps_feb"] = int(camp_m.loc[5]), int(camp_m.loc[2])

    # O-negative
    sub = r.loc[r.component == "PRBC"]
    f["substituted_units"] = int(r["units_substituted"].sum())
    oneg_use = u[(u.blood_group == "O-") & (u.component == "PRBC") & (u.status == "Issued")]
    li = r.set_index("line_id")["patient_group"]
    oneg_use = oneg_use.assign(pg=oneg_use.line_id.map(li))
    f["oneg_to_other_groups_pct"] = pct((oneg_use.pg != "O-").sum(), len(oneg_use))
    neg = r[r.patient_group.str.endswith("-") & r.component.isin(["PRBC", "WB"])]
    f["neg_group_fill_pct"] = pct(neg.units_issued.sum(), neg.units_requested.sum())
    f["pos_group_fill_pct"] = pct(r[~r.patient_group.str.endswith("-") & r.component.isin(["PRBC", "WB"])].units_issued.sum(),
                                  r[~r.patient_group.str.endswith("-") & r.component.isin(["PRBC", "WB"])].units_requested.sum())

    # thalassaemia
    th = r[r.patient_category == "Thalassaemia"]
    f["thal_patients"] = len(t["thal"])
    f["thal_visits"] = int(th.request_id.nunique())
    f["thal_visits_short_pct"] = pct((th.units_issued < th.units_requested).sum(), len(th))
    ths = th[th.request_date.dt.month.isin([5, 6])]
    f["thal_short_summer_pct"] = pct((ths.units_issued < ths.units_requested).sum(), len(ths))

    # centres
    bk = r.groupby("bank_id")[["units_requested", "units_issued"]].sum()
    bk["fill"] = bk.units_issued / bk.units_requested * 100
    ex = col[col.status == "Expired"].groupby("bank_id").size() / col.groupby("bank_id").size() * 100
    f["best_fill_centre"] = [bk.fill.idxmax(), round(bk.fill.max(), 1)]
    f["worst_fill_centre"] = [bk.fill.idxmin(), round(bk.fill.min(), 1)]
    f["most_expiry_centre"] = [ex.idxmax(), round(ex.max(), 1)]
    rur = r[r.bank_id.isin(["BAR", "ICH", "KAR"])]
    f["rural_wb_fill_pct"] = pct(rur.units_issued.sum(), rur.units_requested.sum())
    f["referred_lines_pct"] = pct(r.referred.sum(), len(r))

    # FFP surplus
    ffp = col[col.component == "FFP"]
    f["ffp_on_shelf"] = int((u[(u.component == "FFP") & (u.status == "In stock")]).shape[0])
    f["ffp_expired"] = int((ffp.status == "Expired").sum())
    f["ffp_supply_to_demand_x"] = round(len(ffp) / max(1, r[r.component == "FFP"].units_requested.sum()), 1)

    # donors
    dn = t["donor"][t["donor"]["donations"] > 0]
    cohort = dn[dn.first_donation_date <= END - pd.Timedelta(days=365)]
    ok = don[don.status == "Collected"][["donor_id", "donation_date"]]
    second = ok.merge(cohort[["donor_id", "first_donation_date"]], on="donor_id")
    second = second[(second.donation_date > second.first_donation_date) &
                    (second.donation_date <= second.first_donation_date + pd.Timedelta(days=365))]
    f["return_12m_pct"] = pct(second.donor_id.nunique(), len(cohort))
    f["repeat_donor_share_pct"] = pct((dn.donations >= 2).sum(), len(dn))
    f["eligible_lapsed_donors"] = int(((dn.eligible_now == 1) & (dn.days_since_last > 180)).sum())
    f["replacement_tti_x"] = round(
        (don[(don.donor_type == "Replacement") & (don.status == "Collected")].tti_result != "Non-reactive").mean() /
        (don[(don.donor_type == "Voluntary") & (don.status == "Collected")].tti_result != "Non-reactive").mean(), 1)
    f["tti_reactive_pct"] = pct((don.tti_result.isin(["HBV", "HCV", "HIV", "Syphilis", "Malaria"])).sum(),
                                (don.status == "Collected").sum())
    cp = t["camp"].groupby("organiser_type").agg(camps=("camp_id", "size"), avg_units=("units_collected", "mean"),
                                                 deferred=("deferred", "sum"), reg=("registered_donors", "sum"))
    f["camp_best_type"] = [cp.avg_units.idxmax(), round(cp.avg_units.max(), 1)]
    walkin = don[don.source == "Walk-in"]
    f["walkin_share_pct"] = pct((walkin.status == "Collected").sum(), (don.status == "Collected").sum())

    # FEFO / age at issue
    iss = col[(col.status == "Issued") & (col.component == "PRBC")]
    f["prbc_median_age_at_issue"] = float(iss.age_at_outcome_days.median())
    f["median_tat_emergency_min"] = float(r[(r.urgency == "Emergency") & (r.units_issued > 0)].tat_minutes.median())
    f["median_tat_transfer_min"] = float(r[r.units_via_transfer > 0].tat_minutes.median())

    # policy scenario
    s = t["scen"].groupby("policy")[["units_requested", "issued", "unfilled", "expired", "units_transferred"]].sum()
    a, b = s.loc["As-is"], s.loc["Smart network"]
    f["scenario"] = dict(asis_unfilled=int(a.unfilled), smart_unfilled=int(b.unfilled),
                         unfilled_cut_pct=pct(a.unfilled - b.unfilled, a.unfilled),
                         asis_fill_pct=pct(a.issued, a.units_requested), smart_fill_pct=pct(b.issued, b.units_requested),
                         asis_expired=int(a.expired), smart_expired=int(b.expired),
                         expired_cut_pct=pct(a.expired - b.expired, a.expired),
                         extra_units_issued=int(b.issued - a.issued),
                         asis_transferred=int(a.units_transferred), smart_transferred=int(b.units_transferred))
    sc = t["scen"].groupby(["policy", "component"])[["units_requested", "issued", "unfilled", "expired"]].sum()
    f["scenario_by_component"] = {c: dict(asis_fill=pct(sc.loc[("As-is", c), "issued"], sc.loc[("As-is", c), "units_requested"]),
                                          smart_fill=pct(sc.loc[("Smart network", c), "issued"], sc.loc[("Smart network", c), "units_requested"]),
                                          asis_expired=int(sc.loc[("As-is", c), "expired"]),
                                          smart_expired=int(sc.loc[("Smart network", c), "expired"]))
                                  for c in C.COMPONENTS}
    return f


# ============================================================================ forecast
def forecast(t, horizon_bt=13, horizon_fc=8):
    r = t["req"]
    r = r.assign(week=r.request_date - pd.to_timedelta((r.request_date.dt.weekday + 1) % 7, unit="D"))  # weeks start Sunday
    w = r.groupby(["bank_id", "component", "week"])["units_requested"].sum().unstack(fill_value=0)
    weeks = list(w.columns)
    n = len(weeks)
    series = {k: v.to_numpy(dtype=float) for k, v in w.iterrows()}

    def feats(y, o, tt, k):
        lvl = y[o - 7:o + 1].mean() + 1e-6
        lvl_ly = y[o - 59:o - 51].mean() + 1e-6
        lvl26 = y[o - 25:o + 1].mean() + 1e-6
        lvl26_ly = y[o - 77:o - 51].mean() + 1e-6
        ly = y[tt - 52]
        ly_n = y[tt - 53:tt - 50].mean()
        woy = (tt % 52) / 52 * 2 * np.pi
        return dict(h=tt - o, ly_ratio=ly / lvl_ly, ly3_ratio=ly_n / lvl_ly, sin=np.sin(woy), cos=np.cos(woy),
                    trend=y[o - 3:o + 1].mean() / lvl, comp=k[1], bank=k[0], lvl=lvl, lvl_ly=lvl_ly,
                    seasonal_naive=ly * lvl / lvl_ly, seasonal_index=ly_n * lvl26 / lvl26_ly, naive_ma8=lvl)

    def rows(origins, H, last_t):
        out = []
        for k, y in series.items():
            for o in origins:
                for h in range(1, H + 1):
                    tt = o + h
                    if tt > last_t or tt - 53 < 0 or o - 77 < 0:
                        continue
                    fx = feats(y, o, tt, k)
                    fx["y"] = y[tt] if tt < n else np.nan
                    fx["t"], fx["o"], fx["key"] = tt, o, k
                    out.append(fx)
        return pd.DataFrame(out)

    origin_bt = n - 1 - horizon_bt
    train = rows(range(77, origin_bt - horizon_bt + 1), horizon_bt, origin_bt)
    test = rows([origin_bt], horizon_bt, n - 1)
    Xcols = ["h", "ly_ratio", "ly3_ratio", "sin", "cos", "trend"]
    X = pd.get_dummies(train[Xcols + ["comp"]], columns=["comp"], dtype=float)
    gbm = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_depth=3, random_state=0)
    gbm.fit(X, train["y"] / train["lvl"])
    Xt = pd.get_dummies(test[Xcols + ["comp"]], columns=["comp"], dtype=float).reindex(columns=X.columns, fill_value=0)
    test["gradient_boosting"] = gbm.predict(Xt) * test["lvl"].to_numpy()

    def wape(a, p):
        return round(float(np.abs(a - p).sum() / a.sum() * 100), 1)

    methods = ["naive_ma8", "seasonal_naive", "seasonal_index", "gradient_boosting"]
    metrics = {mname: wape(test["y"], test[mname]) for mname in methods}
    metrics_comp = {c: {mname: wape(g["y"], g[mname]) for mname in methods} for c, g in test.groupby("comp")}
    winner = min(metrics, key=metrics.get)
    test["fc"] = test[winner]
    resid = (test["y"] - test["fc"]) / test["lvl"]
    q_lo, q_hi = resid.quantile(0.1), resid.quantile(0.9)
    coverage = float(((test["y"] >= test["fc"] + q_lo * test["lvl"]) & (test["y"] <= test["fc"] + q_hi * test["lvl"])).mean())

    # next 8 weeks from the last complete week, with the winning method
    fut_rows = []
    for k, y in series.items():
        ext = np.concatenate([y, np.zeros(horizon_fc)])
        for h in range(1, horizon_fc + 1):
            fx = feats(ext, n - 1, n - 1 + h, k)
            fx["t"], fx["key"] = n - 1 + h, k
            fut_rows.append(fx)
    fut = pd.DataFrame(fut_rows)
    fut["fc"] = fut[winner]

    out = []
    for k, y in series.items():
        for i in range(n):
            out.append(dict(bank_id=k[0], component=k[1], week_start=weeks[i], kind="Actual", units=y[i],
                            forecast=None, lo=None, hi=None))
    for _, x in test.iterrows():
        out.append(dict(bank_id=x.key[0], component=x.key[1], week_start=weeks[int(x.t)], kind="Back-test",
                        units=x.y, forecast=round(x.fc, 1), lo=round(max(0, x.fc + q_lo * x.lvl), 1),
                        hi=round(x.fc + q_hi * x.lvl, 1)))
    for _, x in fut.iterrows():
        ws = weeks[-1] + pd.Timedelta(weeks=int(x.t) - (n - 1))
        out.append(dict(bank_id=x.key[0], component=x.key[1], week_start=ws, kind="Forecast", units=None,
                        forecast=round(x.fc, 1), lo=round(max(0, x.fc + q_lo * x.lvl), 1),
                        hi=round(x.fc + q_hi * x.lvl, 1)))
    fc = pd.DataFrame(out)
    fc.to_csv(D / "fact_forecast.csv", index=False)
    return fc, dict(wape=metrics, wape_by_component=metrics_comp, winner=winner, interval_coverage_pct=round(coverage * 100, 1),
                    backtest_weeks=horizon_bt, horizon_weeks=horizon_fc, train_rows=len(train), series=len(series))


# ============================================================================ donor return model + recall list
def donor_model(t):
    dn, don = t["donor"], t["don"]
    ok = don[don.status == "Collected"]
    first = ok.sort_values("donation_date").groupby("donor_id").first()
    d = dn[dn.donations > 0].set_index("donor_id").join(first[["hb_g_dl", "source"]])
    d = d[d.first_donation_date <= END - pd.Timedelta(days=365)].copy()
    sec = ok.merge(d[["first_donation_date"]], left_on="donor_id", right_index=True)
    sec = sec[(sec.donation_date > sec.first_donation_date) &
              (sec.donation_date <= sec.first_donation_date + pd.Timedelta(days=365))]
    d["returned"] = d.index.isin(sec.donor_id).astype(int)
    d["first_month"] = d.first_donation_date.dt.month
    cat = ["gender", "blood_group", "home_bank_id", "first_donor_type", "first_channel"]
    num = ["age_at_registration", "hb_g_dl", "first_month"]
    X, y = d[cat + num], d["returned"]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=0, stratify=y)
    pre = ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore"), cat), ("n", StandardScaler(), num)])
    lr = make_pipeline(pre, LogisticRegression(max_iter=2000)).fit(Xtr, ytr)
    auc_lr = roc_auc_score(yte, lr.predict_proba(Xte)[:, 1])
    gb = make_pipeline(ColumnTransformer([("c", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat)],
                                         remainder="passthrough"),
                       HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, random_state=0)).fit(Xtr, ytr)
    auc_gb = roc_auc_score(yte, gb.predict_proba(Xte)[:, 1])
    best = gb if auc_gb > auc_lr else lr
    # lift: top 20 % by score
    p = best.predict_proba(Xte)[:, 1]
    top = yte.to_numpy()[np.argsort(-p)[: len(p) // 5]]
    lift = top.mean() / yte.mean()
    # return rate by first channel (descriptive)
    by_channel = (d.groupby("first_channel")["returned"].mean() * 100).round(1).sort_values(ascending=False).to_dict()

    # recall list: donors who are eligible today, lapsed (>180 days), scored
    cand = dn[(dn.donations > 0) & (dn.eligible_now == 1) & (dn.days_since_last > 180)].set_index("donor_id")
    cand = cand.join(first[["hb_g_dl"]])
    cand["first_month"] = cand.first_donation_date.dt.month
    cand["p_return"] = best.predict_proba(cand[cat + num])[:, 1]
    # need weight: scarce groups and centres that ran short of red cells in the last 90 days
    r = t["req"]
    recent = r[(r.request_date > END - pd.Timedelta(days=90)) & r.component.isin(["PRBC", "WB"])]
    short = (recent.groupby("bank_id").units_unfilled.sum() / recent.groupby("bank_id").units_requested.sum()).fillna(0)
    gshort = (recent.groupby("patient_group").units_unfilled.sum() / recent.groupby("patient_group").units_requested.sum()).fillna(0)
    cand["centre_shortage_pct"] = cand.home_bank_id.map(short).fillna(0).round(3)
    cand["group_shortage_pct"] = cand.blood_group.map(gshort).fillna(0).round(3)
    cand["priority_score"] = (cand.p_return * (1 + 4 * cand.centre_shortage_pct + 4 * cand.group_shortage_pct
                                                + cand.blood_group.str.endswith("-") * 0.5)).round(4)
    cand = cand.sort_values("priority_score", ascending=False)
    recall = cand.reset_index()[["donor_id", "home_bank_id", "blood_group", "gender", "age_band", "donations",
                                 "last_donation_date", "days_since_last", "first_channel", "p_return",
                                 "centre_shortage_pct", "group_shortage_pct", "priority_score"]]
    recall["p_return"] = recall.p_return.round(3)
    recall.insert(0, "rank", np.arange(1, len(recall) + 1))
    recall.head(3000).to_csv(D / "donor_recall_list.csv", index=False)
    exp_returns = float(recall.head(1000).p_return.sum())
    return recall, dict(auc_logistic=round(auc_lr, 3), auc_gbm=round(auc_gb, 3),
                        model="Gradient boosting" if best is gb else "Logistic regression",
                        top20_lift=round(float(lift), 2), cohort=len(d), base_return_pct=round(y.mean() * 100, 1),
                        return_by_channel=by_channel, recall_candidates=len(recall),
                        expected_returns_top1000=round(exp_returns))


# ============================================================================ transfer recommendations (tonight)
def recommend_transfers(t):
    u, st, dist = t["unit"], t["stock"], t["dist"]
    km = {(a, b): k for a, b, k in dist.itertuples(index=False)}
    last = st[st.stock_date == st.stock_date.max()].set_index(["bank_id", "component", "blood_group"])
    inst = u[u.status == "In stock"]
    today = END
    recs = []
    for c, rule in C.REBALANCE.items():
        for g in C.GROUPS:
            rows = last.xs((c, g), level=(1, 2), drop_level=False) if (c in last.index.get_level_values(1)) else None
            if rows is None or rows.empty:
                continue
            info = {b: dict(on=r.units_on_shelf, rate=max(r.avg_daily_demand, 0.05)) for (b, _, _), r in rows.iterrows()}
            for b in info:
                info[b]["cover"] = info[b]["on"] / info[b]["rate"]
            receivers = sorted([b for b in info if info[b]["cover"] < rule["receiver_cover"]], key=lambda b: info[b]["cover"])
            for rcv in receivers:
                want = int(np.ceil(rule["receiver_cover"] * 2 * info[rcv]["rate"] - info[rcv]["on"]))
                donors = sorted([b for b in info if b != rcv and info[b]["cover"] > rule["donor_cover"]
                                 and km[(b, rcv)] <= C.SMART_RADIUS_KM], key=lambda b: km[(b, rcv)])
                for dn in donors:
                    if want <= 0:
                        break
                    near = inst[(inst.current_bank_id == dn) & (inst.component == c) & (inst.blood_group == g) &
                                (inst.expiry_date <= today + pd.Timedelta(days=rule["expiring_within"])) &
                                (inst.expiry_date > today + pd.Timedelta(days=1))]
                    spare = int(info[dn]["on"] - rule["donor_cover"] * info[dn]["rate"])
                    n = min(want, len(near), spare)
                    if n > 0:
                        recs.append(dict(from_bank_id=dn, to_bank_id=rcv, component=c, blood_group=g, units=n,
                                         earliest_expiry=near.expiry_date.min().date(), road_km=km[(dn, rcv)],
                                         from_days_of_cover=round(info[dn]["cover"], 1),
                                         to_days_of_cover=round(info[rcv]["cover"], 1),
                                         reason="Near-expiry units to a centre below safe stock"))
                        info[dn]["on"] -= n
                        info[dn]["cover"] = info[dn]["on"] / info[dn]["rate"]
                        want -= n
    rec = pd.DataFrame(recs)
    if len(rec):
        rec.insert(0, "plan_date", today.date())
    rec.to_csv(D / "recommended_transfers.csv", index=False)
    return rec


# ============================================================================ web dashboard data
def web_data(t, f, fc, fmetrics, recall, dmetrics, rec):
    u, r, don = t["unit"], t["req"], t["don"]
    col = u[u.source == "Collected"].copy()
    M = lambda s: s.dt.strftime("%Y-%m")
    # cube 1: month x bank x component x group
    sup = col.assign(m=M(col.collected_date)).groupby(["m", "bank_id", "component", "blood_group"]).size().rename("prod")
    exp_ = col[col.status == "Expired"].assign(m=lambda x: M(x.status_date)).groupby(
        ["m", "current_bank_id", "component", "blood_group"]).size().rename("exp")
    exp_.index.names = ["m", "bank_id", "component", "blood_group"]
    dis = col[col.status.str.startswith("Discarded")].assign(m=lambda x: M(x.status_date)).groupby(
        ["m", "bank_id", "component", "blood_group"]).size().rename("disc")
    rq = r.assign(m=M(r.request_date)).rename(columns={"patient_group": "blood_group"}).groupby(
        ["m", "bank_id", "component", "blood_group"])[["units_requested", "units_issued", "units_substituted",
                                                       "units_via_transfer"]].sum()
    cube = pd.concat([sup, exp_, dis, rq], axis=1).fillna(0).astype(int).reset_index()
    cube = cube[(cube.m >= f"{C.START:%Y-%m}")]
    cube.columns = ["m", "b", "c", "g", "prod", "exp", "disc", "req", "iss", "sub", "via"]

    # cube 2: requests month x bank x category x urgency
    cat = r.assign(m=M(r.request_date)).groupby(["m", "bank_id", "component", "patient_category", "urgency"]).agg(
        req=("units_requested", "sum"), iss=("units_issued", "sum"), lines=("line_id", "size")).reset_index()
    cat.columns = ["m", "b", "c", "k", "u", "req", "iss", "n"]

    # cube 3: donations month x bank x source x donor type
    dd = don.assign(m=M(don.donation_date), ok=(don.status == "Collected"), defer=(don.status == "Deferred"),
                    tti=don.tti_result.isin(["HBV", "HCV", "HIV", "Syphilis", "Malaria"]))
    dc = dd.groupby(["m", "bank_id", "source", "donor_type"]).agg(v=("donation_id", "size"), ok=("ok", "sum"),
                                                                  df=("defer", "sum"), tti=("tti", "sum")).reset_index()
    dc.columns = ["m", "b", "s", "t", "v", "ok", "df", "tti"]
    camps = t["camp"].assign(m=M(t["camp"].camp_date)).groupby(["m", "bank_id", "organiser_type"]).agg(
        n=("camp_id", "size"), reg=("registered_donors", "sum"), ok=("units_collected", "sum"),
        df=("deferred", "sum"), tgt=("target_units", "sum")).reset_index()
    camps.columns = ["m", "b", "k", "n", "reg", "ok", "df", "tgt"]

    # retention cohorts (first-donation quarter, % donating again in each later quarter)
    ok = don[don.status == "Collected"][["donor_id", "donation_date"]].copy()
    ok["q"] = ok.donation_date.dt.to_period("Q")
    fq = ok.groupby("donor_id").q.min().rename("fq")
    ok = ok.join(fq, on="donor_id")
    ok["k"] = (ok.q - ok.fq).apply(lambda x: x.n)
    size = ok[ok.k == 0].groupby("fq").donor_id.nunique()
    act = ok[ok.k > 0].groupby(["fq", "k"]).donor_id.nunique().unstack(fill_value=0)
    ret = (act.div(size, axis=0) * 100).round(1)
    lastq = pd.Period(C.END, "Q") - 1               # the last complete quarter
    cohorts = []
    for q_ in size.index:
        if q_ > lastq - 1:
            continue
        obs = (lastq - q_).n                          # quarters we can actually observe for this cohort
        r_ = [float(x) for x in ret.loc[q_].tolist()][:obs] if q_ in ret.index else []
        cohorts.append(dict(q=str(q_), n=int(size[q_]), r=r_))

    # stock: latest + weekly trend
    st = t["stock"]
    last = st[st.stock_date == st.stock_date.max()]
    latest = [dict(b=x.bank_id, c=x.component, g=x.blood_group, on=int(x.units_on_shelf), e48=int(x.expiring_48h),
                   rate=round(float(x.avg_daily_demand), 2)) for x in last.itertuples()]
    wk = st.assign(w=st.stock_date - pd.to_timedelta((st.stock_date.dt.weekday + 1) % 7, unit="D")).groupby(
        ["w", "bank_id", "component", "stock_date"])[["units_on_shelf", "avg_daily_demand"]].sum().groupby(
        ["w", "bank_id", "component"]).mean().reset_index()
    stock_w = [[x.w.strftime("%Y-%m-%d"), x.bank_id, x.component, round(x.units_on_shelf, 1),
                round(x.avg_daily_demand, 2)] for x in wk.itertuples()]
    # stock-out days: shelf empty for a whole group/day
    so = st[st.units_on_shelf == 0].assign(m=M(st.stock_date)).groupby(["m", "bank_id", "component"]).size().reset_index()
    stockouts = so.values.tolist()

    # age at issue (PRBC/WB), age at expiry n/a
    iss = col[col.status == "Issued"]
    age = iss[iss.component.isin(["PRBC", "WB"])].age_at_outcome_days.clip(upper=42).value_counts().sort_index()
    pltage = iss[iss.component == "PLT"].age_at_outcome_days.value_counts().sort_index()

    # hospitals
    hosp = t["hosp"].set_index("hospital_id")
    hr = r.groupby("hospital_id").agg(req=("units_requested", "sum"), iss=("units_issued", "sum"),
                                      em=("urgency", lambda s: (s == "Emergency").mean()),
                                      tat=("tat_minutes", "median")).join(hosp[["hospital_name", "bank_id", "beds"]])
    hospitals = [dict(id=i, name=x.hospital_name, b=x.bank_id, beds=int(x.beds), req=int(x.req), iss=int(x.iss),
                      em=round(float(x.em) * 100, 1), tat=float(x.tat)) for i, x in hr.iterrows()]

    # transfers (as-is) monthly flows between centres
    tr = t["tr"]
    flows = tr.groupby(["from_bank_id", "to_bank_id", "component"]).units.sum().reset_index().values.tolist()

    # scenario
    scen = t["scen"].assign(m=t["scen"].month.dt.strftime("%Y-%m"))
    scen = scen[["policy", "m", "component", "units_requested", "issued", "unfilled", "expired",
                 "units_transferred"]].values.tolist()

    # forecast (bank x component weekly)
    fcl = fc.assign(w=fc.week_start.astype(str).str[:10])
    fcl = fcl[fcl.week_start >= fc.week_start.max() - pd.Timedelta(weeks=60)]
    fcast = [[x.bank_id, x.component, x.w, x.kind, None if pd.isna(x.units) else float(x.units),
              None if pd.isna(x.forecast) else float(x.forecast), None if pd.isna(x.lo) else float(x.lo),
              None if pd.isna(x.hi) else float(x.hi)] for x in fcl.itertuples()]

    banks = t["bank"][["bank_id", "bank_name", "city", "district", "lat", "lon", "ownership", "component_lab",
                       "platelet_lab", "storage_solution"]].to_dict("records")
    data = dict(
        meta=dict(start=str(C.START), end=str(C.END), generated=str(pd.Timestamp.now().date()),
                  groups=C.GROUPS, components={k: v[0] for k, v in C.COMPONENTS.items()},
                  shelf={k: v[1] for k, v in C.COMPONENTS.items()}),
        banks=banks, findings=f, cube=cube.values.tolist(), cat=cat.values.tolist(), don=dc.values.tolist(),
        camps=camps.values.tolist(), cohorts=cohorts, latest=latest, stock_w=stock_w, stockouts=stockouts,
        age_rbc=[[int(k), int(v)] for k, v in age.items()], age_plt=[[int(k), int(v)] for k, v in pltage.items()],
        hospitals=hospitals, flows=flows, scen=scen, forecast=fcast, fmetrics=fmetrics, dmetrics=dmetrics,
        recall=recall.head(200).assign(last_donation_date=lambda x: x.last_donation_date.astype(str).str[:10])
        .to_dict("records"),
        recall_summary=recall.groupby(["home_bank_id", "blood_group"]).size().reset_index().values.tolist(),
        transfers_today=json.loads(rec.to_json(orient="records", date_format="iso")) if len(rec) else [],
    )
    js = "window.RS = " + json.dumps(data, separators=(",", ":"), default=str) + ";\n"
    (ROOT / "docs" / "data.js").write_text(js, encoding="utf-8")
    return len(js)


# ============================================================================ insights markdown
def write_insights(f, fm, dm, rec):
    s = f["scenario"]
    bc = f["by_component"]
    lines = [
        "# RaktSetu - Findings and recommendations",
        "",
        f"Period: {f['period']} · {f['centres']} blood centres · {f['hospitals']} hospitals · "
        f"{f['donor_visits']:,} donor visits · {f['units_produced']:,} blood units · {f['units_requested']:,} units requested.",
        "",
        "*Synthetic data generated from documented rules (see `scripts/config.py`). The numbers below are produced by "
        "the simulation; they show the method, not the real state of any blood centre.*",
        "",
        "## 1. Shortage and wastage happen at the same time",
        f"- The network filled **{f['fill_rate_pct']}%** of requested units; **{f['units_unfilled']:,} units** were not "
        f"available when asked for. In the same two years **{f['units_expired']:,} units expired** on shelves.",
        f"- In **{f['paradox_month_pct']}%** of months (red cells, platelets, whole blood), one centre ran short "
        "while a different centre in the network let the same component expire.",
        f"- Red cells: {bc['PRBC']['fill_pct']}% fill, {bc['PRBC']['expired_pct']}% of produced units expired. "
        f"Platelets: {bc['PLT']['fill_pct']}% fill, yet {bc['PLT']['expired_pct']}% expired (5-day shelf life).",
        f"- Highest fill: {f['best_fill_centre'][0]} ({f['best_fill_centre'][1]}%). Lowest: {f['worst_fill_centre'][0]} "
        f"({f['worst_fill_centre'][1]}%). Most expiry: {f['most_expiry_centre'][0]} ({f['most_expiry_centre'][1]}% of all its units, plasma included).",
        "",
        "## 2. Platelets follow dengue, not the calendar of donation camps",
        f"- Dengue platelet demand in Sep-Oct is **{f['dengue_peak_x']}x** the Jan-Apr level.",
        f"- Platelet fill rate is {f['plt_fill_dengue_pct']}% in Sep-Nov vs {f['plt_fill_offseason_pct']}% in Jan-Apr; "
        f"but {f['plt_expired_offseason_pct']}% of platelets made in Jan-Apr expire (vs {f['plt_expired_dengue_pct']}% in Sep-Nov).",
        "- **Action:** prepare platelets on demand (only from triple bags when dengue cases rise) and plan more "
        "camps from August, not fewer.",
        "",
        "## 3. The summer crunch is predictable",
        f"- Centres collect {abs(f['collections_may_vs_feb_pct'])}% fewer units per day in May than in February "
        f"({f['camps_may']} camps in the two Mays vs {f['camps_feb']} in the two Februaries: colleges are closed and "
        "regular donors travel).",
        f"- Red-cell fill falls to {f['rbc_fill_summer_pct']}% in May-June vs {f['rbc_fill_winter_pct']}% in Jan-Mar.",
        f"- {f['thal_patients']} thalassaemia patients need blood every 3-4 weeks; {f['thal_visits_short_pct']}% of their "
        f"visits were short of blood overall and **{f['thal_short_summer_pct']}%** in May-June.",
        "- **Action:** book corporate and housing-society camps for April-June in January; run the donor recall list "
        "(below) from mid-March.",
        "",
        "## 4. Rare groups and rural centres",
        f"- Rh-negative patients got {f['neg_group_fill_pct']}% of red cells asked for vs {f['pos_group_fill_pct']}% for Rh-positive.",
        f"- {f['oneg_to_other_groups_pct']}% of O-negative red cells were given to patients of other groups (emergency "
        "substitution), which drains the only group O-negative patients can receive.",
        f"- The three whole-blood-only rural centres filled {f['rural_wb_fill_pct']}%; {f['referred_lines_pct']}% of request "
        "lines had to be referred to a centre with a component lab.",
        "",
        "## 5. Plasma surplus",
        f"- FFP is produced at {f['ffp_supply_to_demand_x']}x the rate it is used: {f['ffp_on_shelf']:,} units are in "
        f"freezers today and {f['ffp_expired']:,} expired. **Action:** send surplus plasma for fractionation.",
        "",
        "## 6. Donors",
        f"- Only {f['return_12m_pct']}% of first-time donors gave again within 12 months; "
        f"{f['repeat_donor_share_pct']}% of donors have given more than once.",
        f"- Women are {f['female_donor_share_pct']}% of donors and are deferred {f['deferral_pct_female']}% of the time "
        f"(mostly low haemoglobin) vs {f['deferral_pct']}% overall.",
        f"- Replacement donors are {f['replacement_tti_x']}x as likely as voluntary donors to test reactive for an infection marker.",
        f"- Donor-return model ({dm['model']}): ROC-AUC {max(dm['auc_logistic'], dm['auc_gbm'])}; the top 20% by score "
        f"return {dm['top20_lift']}x as often as average. {dm['recall_candidates']:,} lapsed donors are eligible today; "
        "`data/donor_recall_list.csv` ranks the 3,000 to call first (score x shortage at their centre x scarcity of their group).",
        "",
        "## 7. Demand forecast",
        f"- Weekly demand per centre and component ({fm['series']} series), back-test on the last {fm['backtest_weeks']} weeks "
        f"(Sep-Nov 2026, the dengue peak). WAPE: 8-week average {fm['wape']['naive_ma8']}%, same week last year "
        f"{fm['wape']['seasonal_naive']}%, **seasonal index {fm['wape']['seasonal_index']}%** (last year's shape x this "
        f"year's growth), gradient boosting {fm['wape']['gradient_boosting']}%.",
        f"- With only two years of history the tree model has seen one dengue peak and cannot extrapolate; the simple "
        f"seasonal index wins and is used for the 8-week forecast (80% interval covered {fm['interval_coverage_pct']}% "
        "of back-test weeks).",
        f"- Platelets are where the method matters: WAPE {fm['wape_by_component']['PLT']['naive_ma8']}% with a moving "
        f"average vs {fm['wape_by_component']['PLT']['seasonal_index']}% with the seasonal index.",
        "",
        "## 8. What a networked policy would change (same donations, same requests)",
        f"- Fill rate {s['asis_fill_pct']}% -> **{s['smart_fill_pct']}%**; unfilled units {s['asis_unfilled']:,} -> "
        f"{s['smart_unfilled']:,} (**-{s['unfilled_cut_pct']}%**); expired units {s['asis_expired']:,} -> {s['smart_expired']:,} "
        f"(-{s['expired_cut_pct']}%).",
        f"- The cost: {s['smart_transferred']:,} units moved between centres over two years instead of {s['asis_transferred']:,}.",
        "- The policy: emergency calls to every centre within 260 km, compatible-group issue for routine requests when "
        "that group has more than 7 days of cover, and a nightly move of near-expiry units to centres below safe stock.",
        f"- Tonight's plan: {len(rec)} transfers, {int(rec.units.sum()) if len(rec) else 0} units "
        "(`data/recommended_transfers.csv`).",
        "",
    ]
    (REP / "INSIGHTS.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    REP.mkdir(exist_ok=True)
    t = load()
    print("findings ...")
    f = findings(t)
    print("forecast ...")
    fc, fm = forecast(t)
    print("donor model ...")
    recall, dm = donor_model(t)
    print("transfer plan ...")
    rec = recommend_transfers(t)
    size = web_data(t, f, fc, fm, recall, dm, rec)
    write_insights(f, fm, dm, rec)
    (REP / "insights.json").write_text(json.dumps(dict(findings=f, forecast=fm, donor_model=dm), indent=2, default=str),
                                       encoding="utf-8")
    print(json.dumps(dict(fill=f["fill_rate_pct"], paradox=f["paradox_month_pct"], forecast=fm["wape"], cov=fm["interval_coverage_pct"],
                          donor=dict(auc_lr=dm["auc_logistic"], auc_gb=dm["auc_gbm"], lift=dm["top20_lift"]),
                          scenario=f["scenario"], transfers_tonight=len(rec)), indent=1))
    print(f"docs/data.js {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
