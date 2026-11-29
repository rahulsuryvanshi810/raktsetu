"""Day-by-day blood inventory engine.

Each blood centre keeps one shelf per (component, blood group): a heap ordered by expiry date, so
issuing is first-expiry-first-out (FEFO), the standard blood-bank rule.

Policies
    as_is          what centres do today: exact group first; compatible substitutes only for
                   emergencies; when a centre runs out in an emergency it phones other centres in
                   the same district (works ~55 % of the time); nothing is moved proactively.
    smart          the 'network' policy recommended by the analysis: emergency calls go to any
                   centre within 260 km (90 % success), routine requests may use a compatible
                   group when that group has more than 7 days of cover, and every night units close
                   to expiry are moved from over-stocked centres to centres that are running low.

Both policies replay exactly the same donations and requests, so the difference in shortage and
wastage is caused by the policy alone.
"""
import heapq
import math
from collections import defaultdict
from datetime import date, timedelta

import numpy as np
import pandas as pd

import config as C

ORD = date.toordinal


class Engine:
    def __init__(self, units, requests, dist, policy="as_is", seed=0, snapshot=True):
        self.u = units
        self.r = requests
        self.dist = dist
        self.policy = policy
        self.rng = np.random.default_rng(seed + (0 if policy == "as_is" else 1))
        self.snapshot = snapshot and policy == "as_is"
        self.banks = {b["bank_id"]: b for b in C.BANKS}

    # ------------------------------------------------------------------ helpers
    def _has(self, bid, comp):
        b = self.banks[bid]
        if comp == "WB":
            return not b["component_lab"]
        if comp == "PLT":
            return b["platelet_lab"]
        return b["component_lab"]

    def _take(self, key, n, d, line, out_bank=None):
        """Pop up to n units FEFO from shelf `key`; returns the unit indices."""
        h = self.shelf[key]
        got = []
        while h and len(got) < n:
            _, i = heapq.heappop(h)
            got.append(i)
        for i in got:
            self.status[i] = "Issued"
            self.sdate[i] = d
            self.line[i] = line
            if out_bank is not None:
                self.bank[i] = out_bank
                self.moved[i] = True
        return got

    def _cover(self, key):
        return len(self.shelf[key]) / max(self.rate[key], 0.05)

    # ------------------------------------------------------------------ main loop
    def run(self):
        u, r = self.u, self.r
        n = len(u)
        self.status = np.array(["In stock"] * n, dtype=object)
        self.sdate = np.array([None] * n, dtype=object)
        self.bank = u["bank_id"].to_numpy(dtype=object).copy()
        self.line = np.full(n, np.nan)
        self.moved = np.zeros(n, dtype=bool)
        self.shelf = defaultdict(list)

        start, end = ORD(C.START), ORD(C.END)
        exp = np.array([ORD(x) for x in u["expiry_date"]])
        arrive = np.array([max(ORD(x) + 1, start) for x in u["collected_date"]])
        fate = [None if pd.isna(x) else x for x in u["pre_fate"]]
        ub, uc, ug = u["bank_id"].to_numpy(), u["component"].to_numpy(), u["blood_group"].to_numpy()
        by_day = defaultdict(list)
        for i in np.argsort(arrive, kind="stable"):
            by_day[arrive[i]].append(i)

        # all shelves that exist (so empty shelves still appear in the stock snapshot)
        keys = [(b, c, g) for b in self.banks for c in C.COMPONENTS for g in C.GROUPS if self._has(b, c)]
        for k in keys:
            self.shelf[k]
        # demand rate per shelf (units/day), seeded with the first 30 days so the start is not cold
        rd = r.assign(o=r["request_date"].map(ORD))
        first = rd[rd["o"] < start + 30].groupby(["bank_id", "component", "patient_group"])["units_requested"].sum() / 30
        self.rate = defaultdict(float, {k: float(v) for k, v in first.items()})

        req_day = defaultdict(list)
        urg = (r["urgency"] == "Emergency").to_numpy()
        for j, o in enumerate(rd["o"].to_numpy()):
            req_day[o].append(j)
        R = dict(bank=r["bank_id"].to_numpy(), comp=r["component"].to_numpy(), grp=r["patient_group"].to_numpy(),
                 need=r["units_requested"].to_numpy(), line=r["line_id"].to_numpy())
        res = {k: np.zeros(len(r), dtype=int) for k in ("units_issued", "units_exact", "units_substituted",
                                                       "units_via_transfer")}
        tat = np.full(len(r), np.nan)
        src = np.array([None] * len(r), dtype=object)
        transfers, stock = [], []
        em_tat, ro_tat = C.EMERGENCY_TAT, C.ROUTINE_TAT

        for d in range(start, end + 1):
            dd = date.fromordinal(d)
            # 1. units cleared by the lab today go on the shelf (or are discarded)
            for i in by_day.get(d, ()):
                if fate[i] is not None:
                    self.status[i], self.sdate[i] = fate[i], dd
                elif exp[i] > d:
                    heapq.heappush(self.shelf[(ub[i], uc[i], ug[i])], (exp[i], i))
                else:
                    self.status[i], self.sdate[i] = "Expired", dd
            # 2. expire
            for k, h in self.shelf.items():
                while h and h[0][0] <= d:
                    _, i = heapq.heappop(h)
                    self.status[i], self.sdate[i] = "Expired", dd
            # 3. requests: emergencies first
            today = defaultdict(int)
            todo = sorted(req_day.get(d, ()), key=lambda j: (not urg[j], j))
            for j in todo:
                b, c, g, need, lid = R["bank"][j], R["comp"][j], R["grp"][j], int(R["need"][j]), R["line"][j]
                today[(b, c, g)] += need
                got = self._take((b, c, g), need, dd, lid)
                res["units_exact"][j] = len(got)
                left = need - len(got)
                sub = 0
                if left:
                    for g2 in C.COMPAT[c][g][1:]:
                        if not left:
                            break
                        k2 = (b, c, g2)
                        if urg[j] or (self.policy == "smart" and self._cover(k2) > 7):
                            t = self._take(k2, left, dd, lid)
                            sub += len(t)
                            left -= len(t)
                res["units_substituted"][j] = sub
                via = 0
                if left and urg[j]:
                    via, frm = self._emergency_transfer(b, c, g, left, dd, lid, transfers)
                    left -= via
                    if via:
                        src[j] = frm
                res["units_via_transfer"][j] = via
                issued = need - left
                res["units_issued"][j] = issued
                if issued:
                    base = em_tat if urg[j] else ro_tat
                    t = max(10.0, self.rng.normal(*base))
                    if via:
                        t += 60 + self.dist[(src[j], b)] / C.ROAD_KMPH * 60 + abs(self.rng.normal(0, 20))
                    tat[j] = round(t)
            # 4. smart policy: move units close to expiry to centres running low
            if self.policy == "smart":
                self._rebalance(d, dd, transfers)
            # 5. update demand rates and take the stock snapshot
            for k in keys:
                self.rate[k] = 0.95 * self.rate[k] + 0.05 * today.get(k, 0)
            if self.snapshot:
                for k in keys:
                    h = self.shelf[k]
                    stock.append((dd, k[0], k[1], k[2], len(h), sum(1 for e, _ in h if e <= d + 2),
                                  round(self.rate[k], 3)))

        # units collected on the last day are still in the lab (quarantine) when the data ends
        for i in np.where(arrive > end)[0]:
            self.status[i] = "In testing"
        req_out = pd.DataFrame(res, index=r.index)
        req_out["units_unfilled"] = r["units_requested"].to_numpy() - req_out["units_issued"]
        req_out["transfer_from_bank_id"] = src
        req_out["tat_minutes"] = tat
        tr = pd.DataFrame(transfers, columns=["transfer_date", "from_bank_id", "to_bank_id", "component",
                                              "blood_group", "units", "reason", "road_km"])
        tr.insert(0, "transfer_id", np.arange(1, len(tr) + 1))
        st = pd.DataFrame(stock, columns=["stock_date", "bank_id", "component", "blood_group", "units_on_shelf",
                                          "expiring_48h", "avg_daily_demand"])
        return dict(status=self.status, status_date=self.sdate, bank=self.bank, line=self.line, moved=self.moved,
                    requests=req_out, transfers=tr, stock=st)

    # ------------------------------------------------------------------ transfers
    def _partners(self, b, c, smart):
        if smart:
            cands = [x for x in self.banks if x != b and self._has(x, c) and self.dist[(b, x)] <= C.SMART_RADIUS_KM]
        else:
            dist_ = self.banks[b]["district"]
            cands = [x for x in self.banks if x != b and self._has(x, c) and self.banks[x]["district"] == dist_]
        return sorted(cands, key=lambda x: self.dist[(b, x)])

    def _emergency_transfer(self, b, c, g, left, dd, lid, transfers):
        smart = self.policy == "smart"
        if self.rng.random() >= (C.SMART_TRANSFER_P if smart else C.ASIS_TRANSFER_P):
            return 0, None
        total, first = 0, None
        for x in self._partners(b, c, smart):
            for g2 in C.COMPAT[c][g]:
                if not left:
                    break
                got = self._take((x, c, g2), left, dd, lid, out_bank=b)
                if got:
                    transfers.append((dd, x, b, c, g2, len(got), "Emergency request", self.dist[(x, b)]))
                    total += len(got)
                    left -= len(got)
                    first = first or x
            if not left:
                break
        return total, first

    def _rebalance(self, d, dd, transfers):
        for c, rule in C.REBALANCE.items():
            banks = [b for b in self.banks if self._has(b, c)]
            for g in C.GROUPS:
                low = sorted((b for b in banks if self._cover((b, c, g)) < rule["receiver_cover"]),
                             key=lambda b: self._cover((b, c, g)))
                for rcv in low:
                    rk = (rcv, c, g)
                    want = math.ceil(rule["receiver_cover"] * 2 * max(self.rate[rk], 0.05) - len(self.shelf[rk]))
                    donors = sorted((b for b in banks if b != rcv and self.dist[(b, rcv)] <= C.SMART_RADIUS_KM
                                     and self._cover((b, c, g)) > rule["donor_cover"]),
                                    key=lambda b: self.dist[(b, rcv)])
                    for dn in donors:
                        if want <= 0:
                            break
                        dk = (dn, c, g)
                        keep = rule["donor_cover"] * max(self.rate[dk], 0.05)
                        h, moved = self.shelf[dk], 0
                        while want > 0 and h and len(h) > keep and h[0][0] <= d + rule["expiring_within"]:
                            e, i = heapq.heappop(h)
                            if e <= d + 1:          # not worth a trip: expires tomorrow
                                heapq.heappush(self.shelf[("_waste", c, g)], (e, i))
                                continue
                            heapq.heappush(self.shelf[rk], (e, i))
                            self.bank[i] = rcv
                            self.moved[i] = True
                            moved += 1
                            want -= 1
                        if moved:
                            transfers.append((dd, dn, rcv, c, g, moved, "Rebalancing (near expiry)",
                                              self.dist[(dn, rcv)]))
            # units popped as 'not worth a trip' go back to their shelf
            for g in C.GROUPS:
                w = self.shelf.pop(("_waste", c, g), [])
                for e, i in w:
                    heapq.heappush(self.shelf[(self.bank[i], c, g)], (e, i))
