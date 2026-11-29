"""Data-quality and business-rule tests for the RaktSetu dataset.

    pytest -q

They check that the generated data obeys blood-bank rules (no unit issued after it expired, no
incompatible red cells, donors respect the donation gap) and that every table reconciles with
the others (units issued = units recorded against requests, etc.).
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import config as C  # noqa: E402

D = ROOT / "data"


@pytest.fixture(scope="module")
def t():
    return dict(
        unit=pd.read_csv(D / "fact_blood_unit.csv", parse_dates=["collected_date", "expiry_date", "status_date"]),
        req=pd.read_csv(D / "fact_request.csv", parse_dates=["request_date"]),
        don=pd.read_csv(D / "fact_donation.csv", parse_dates=["donation_date"]),
        donor=pd.read_csv(D / "dim_donor.csv"),
        bank=pd.read_csv(D / "dim_blood_centre.csv"),
        stock=pd.read_csv(D / "fact_stock_daily.csv", parse_dates=["stock_date"]),
        tr=pd.read_csv(D / "fact_transfer.csv"),
        camp=pd.read_csv(D / "dim_camp.csv"),
        scen=pd.read_csv(D / "fact_policy_scenario.csv"),
    )


# ------------------------------------------------------------------ keys and integrity
def test_primary_keys_unique(t):
    assert t["unit"].unit_id.is_unique
    assert t["req"].line_id.is_unique
    assert t["don"].donation_id.is_unique
    assert t["donor"].donor_id.is_unique


def test_foreign_keys(t):
    banks = set(t["bank"].bank_id)
    assert set(t["unit"].bank_id) <= banks and set(t["req"].bank_id) <= banks and set(t["don"].bank_id) <= banks
    assert set(t["don"].donor_id) <= set(t["donor"].donor_id)
    coll = t["unit"][t["unit"].source == "Collected"]
    assert set(coll.donation_id.astype(int)) <= set(t["don"].donation_id)
    assert set(t["unit"].line_id.dropna().astype(int)) <= set(t["req"].line_id)


def test_only_collected_donations_make_units(t):
    made = set(t["unit"].donation_id.dropna().astype(int))
    deferred = set(t["don"].loc[t["don"].status == "Deferred", "donation_id"])
    assert not made & deferred


# ------------------------------------------------------------------ blood-bank rules
def test_no_unit_issued_on_or_after_expiry(t):
    iss = t["unit"][t["unit"].status == "Issued"]
    assert (iss.status_date < iss.expiry_date).all()


def test_units_issued_after_collection(t):
    iss = t["unit"][(t["unit"].status == "Issued") & (t["unit"].source == "Collected")]
    assert (iss.status_date > iss.collected_date).all(), "a unit must clear testing (1 day) before issue"


def test_shelf_life_matches_component(t):
    u = t["unit"]
    life = (u.expiry_date - u.collected_date).dt.days
    assert set(life[u.component == "PLT"]) == {5}
    assert set(life[u.component == "FFP"]) == {365}
    assert set(life[u.component == "PRBC"]) <= {35, 42}
    sagm = set(t["bank"].loc[t["bank"].sagm, "bank_id"])
    p = u[u.component == "PRBC"]
    assert (life[p.index][p.bank_id.isin(sagm)] == 42).all()


def test_red_cells_are_compatible(t):
    u = t["unit"][(t["unit"].status == "Issued") & t["unit"].component.isin(["PRBC", "WB"])]
    ok = u.apply(lambda r: r.blood_group in C.RBC_COMPAT[r.issued_to_group], axis=1)
    assert ok.all(), f"{(~ok).sum()} incompatible red-cell units issued"


def test_reactive_bags_are_never_issued(t):
    reactive = t["don"].loc[~t["don"].tti_result.isin(["Non-reactive", "Not tested"]), "donation_id"]
    u = t["unit"][t["unit"].donation_id.isin(reactive) & (t["unit"].status != "In testing")]
    assert len(u) and (u.status == "Discarded - TTI reactive").all()


def test_donation_gap_respected(t):
    ok = t["don"][t["don"].status == "Collected"].merge(t["donor"][["donor_id", "gender"]], on="donor_id")
    ok = ok.sort_values(["donor_id", "donation_date"])
    gap = ok.groupby("donor_id").donation_date.diff().dt.days
    need = ok.gender.map({"Male": 90, "Female": 120})
    assert (gap.dropna() >= need[gap.notna()]).all()


def test_component_labs(t):
    """Centres without a component lab only make whole blood; only platelet labs make platelets."""
    b = t["bank"].set_index("bank_id")
    u = t["unit"]
    assert set(u.loc[u.bank_id.isin(b.index[~b.component_lab]), "component"]) == {"WB"}
    assert set(u.loc[u.component == "PLT", "bank_id"]) <= set(b.index[b.platelet_lab])


# ------------------------------------------------------------------ reconciliation
def test_request_arithmetic(t):
    r = t["req"]
    assert (r.units_issued == r.units_exact + r.units_substituted + r.units_via_transfer).all()
    assert (r.units_unfilled == r.units_requested - r.units_issued).all()
    assert (r.units_issued <= r.units_requested).all()


def test_units_issued_reconcile_with_requests(t):
    per_line = t["unit"].dropna(subset=["line_id"]).groupby("line_id").size()
    r = t["req"].set_index("line_id").units_issued
    assert (per_line.reindex(r.index, fill_value=0) == r).all()


def test_transfers_reconcile(t):
    em = t["tr"][t["tr"].reason == "Emergency request"].units.sum()
    assert em == t["req"].units_via_transfer.sum()


def test_stock_snapshot_matches_units(t):
    """Units on shelf on the last day = units still 'In stock' (red cells, platelets, whole blood)."""
    last = t["stock"][t["stock"].stock_date == t["stock"].stock_date.max()]
    inst = t["unit"][t["unit"].status == "In stock"]
    a = last.groupby(["bank_id", "component"]).units_on_shelf.sum()
    b = inst.groupby(["current_bank_id", "component"]).size()
    b.index.names = a.index.names
    assert (a.reindex(b.index, fill_value=0) == b).all() and a.sum() == b.sum()


def test_camp_totals(t):
    c = t["camp"]
    d = t["don"][t["don"].camp_id.notna()]
    assert c.units_collected.sum() == (d.status == "Collected").sum()
    assert c.registered_donors.sum() == len(d)


def test_scenario_same_demand(t):
    s = t["scen"].groupby("policy").units_requested.sum()
    assert s.nunique() == 1 and s.iloc[0] == t["req"].units_requested.sum()


# ------------------------------------------------------------------ plausibility (the story holds)
def test_plausible_rates(t):
    don = t["don"]
    defer = (don.status == "Deferred").mean()
    assert 0.02 < defer < 0.10
    u = t["unit"][t["unit"].source == "Collected"]
    plt_exp = (u[u.component == "PLT"].status == "Expired").mean()
    prbc_exp = (u[u.component == "PRBC"].status == "Expired").mean()
    assert plt_exp > prbc_exp, "platelets (5-day shelf life) should expire more than red cells"
    r = t["req"]
    fill = r.units_issued.sum() / r.units_requested.sum()
    assert 0.8 < fill < 0.97


def test_smart_policy_beats_as_is(t):
    s = t["scen"].groupby("policy")[["unfilled", "expired"]].sum()
    assert s.loc["Smart network", "unfilled"] < s.loc["As-is", "unfilled"]
    assert s.loc["Smart network", "expired"] < s.loc["As-is", "expired"]
