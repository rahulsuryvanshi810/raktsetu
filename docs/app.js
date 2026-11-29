/* RaktSetu web dashboard. All data comes pre-aggregated from scripts/analyze.py (data.js -> window.RS). */
(function () {
  "use strict";
  const RS = window.RS;
  const F = RS.findings;
  const $ = (s) => document.querySelector(s);
  const fmt = (v, d = 0) => (v == null || isNaN(v) ? "–" : Number(v).toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: d }));
  const pct = (a, b, d = 1) => (b ? fmt((a / b) * 100, d) + "%" : "–");
  const sum = (arr, f) => arr.reduce((s, x) => s + (f ? f(x) : x), 0);
  const BANK = Object.fromEntries(RS.banks.map((b) => [b.bank_id, b]));
  const COMP = RS.meta.components;
  const GROUPS = RS.meta.groups;
  const MONTHS = [...new Set(RS.cube.map((r) => r[0]))].sort();
  const MNAME = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const mlabel = (m) => MNAME[+m.slice(5, 7) - 1] + " " + m.slice(2, 4);

  // ------------------------------------------------------------------ theme
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  let T = {};
  function readTheme() {
    T = { ink: css("--ink"), ink2: css("--ink2"), grid: css("--grid"), axis: css("--axis"), surface: css("--surface"),
      s: [1, 2, 3, 4, 5, 6, 7, 8].map((i) => css("--s" + i)), good: css("--good"), warn: css("--warn"),
      serious: css("--serious"), crit: css("--crit"), seq: [1, 2, 3, 4, 5].map((i) => css("--seq" + i)), brand: css("--brand") };
    T.comp = { PRBC: T.s[0], FFP: T.s[1], PLT: T.s[2], WB: T.s[3] };
  }
  const saved = localStorage.getItem("rs-theme");
  if (saved) document.documentElement.dataset.theme = saved;
  else if (matchMedia("(prefers-color-scheme: dark)").matches) document.documentElement.dataset.theme = "dark";

  // ------------------------------------------------------------------ filters
  const S = { bank: "all", comp: "all", period: "all" };
  $("#f-bank").innerHTML = `<option value="all">All 10 blood centres</option>` +
    RS.banks.map((b) => `<option value="${b.bank_id}">${b.bank_name} (${b.bank_id})</option>`).join("");
  $("#f-comp").innerHTML = `<option value="all">All components</option>` +
    Object.entries(COMP).map(([k, v]) => `<option value="${k}">${v}</option>`).join("");
  ["bank", "comp", "period"].forEach((k) => $("#f-" + k).addEventListener("change", (e) => { S[k] = e.target.value; render(); }));
  function months() {
    if (S.period === "last12") return MONTHS.slice(-12);
    if (S.period === "prev12") return MONTHS.slice(0, 12);
    return MONTHS;
  }
  const inB = (b) => S.bank === "all" || b === S.bank;
  const inC = (c) => S.comp === "all" || c === S.comp;
  const bankName = () => (S.bank === "all" ? "All blood centres" : BANK[S.bank].bank_name);

  // ------------------------------------------------------------------ chart helpers
  const charts = {};
  function base() {
    return {
      textStyle: { fontFamily: 'system-ui, -apple-system, "Segoe UI", sans-serif', color: T.ink2 },
      grid: { left: 52, right: 18, top: 36, bottom: 34, containLabel: false },
      tooltip: { backgroundColor: T.surface, borderColor: T.grid, textStyle: { color: T.ink, fontSize: 12 }, confine: true },
      legend: { top: 0, left: 0, icon: "roundRect", itemWidth: 12, itemHeight: 12, textStyle: { color: T.ink2 } },
    };
  }
  const xCat = (data, extra = {}) => Object.assign({ type: "category", data, axisLine: { lineStyle: { color: T.axis } },
    axisTick: { show: false }, axisLabel: { color: T.ink2 } }, extra);
  const yVal = (extra = {}) => Object.assign({ type: "value", splitLine: { lineStyle: { color: T.grid } },
    axisLabel: { color: T.ink2 }, axisLine: { show: false } }, extra);
  const barStyle = (color, horizontal) => ({ color, borderRadius: horizontal ? [0, 4, 4, 0] : [4, 4, 0, 0] });

  function draw(id, option, table) {
    const el = document.getElementById(id);
    let c = charts[id];
    if (!c) {
      c = charts[id] = echarts.init(el, null, { renderer: "canvas" });
      const btn = document.createElement("button");
      btn.className = "tbtn";
      btn.textContent = "Table";
      btn.onclick = () => {
        const tv = el.parentNode.querySelector(".tview");
        const show = !tv || tv.hidden;
        if (show) {
          renderTableView(el, c._table);
          el.style.display = "none";
          btn.textContent = "Chart";
        } else {
          tv.hidden = true;
          el.style.display = "";
          btn.textContent = "Table";
          c.resize();
        }
      };
      el.parentNode.appendChild(btn);
    }
    c._table = table;
    const tv = el.parentNode.querySelector(".tview");
    if (tv && !tv.hidden) renderTableView(el, table);
    c.setOption(Object.assign(base(), option), true);
  }
  function renderTableView(el, t) {
    let tv = el.parentNode.querySelector(".tview");
    if (!tv) { tv = document.createElement("div"); tv.className = "tview scroll"; el.after(tv); }
    tv.hidden = false;
    tv.innerHTML = table(t.head, t.rows);
  }
  function table(head, rows) {
    return `<table><thead><tr>${head.map((h, i) => `<th class="${i ? "" : "l"}">${h}</th>`).join("")}</tr></thead><tbody>` +
      rows.map((r) => `<tr>${r.map((v, i) => `<td class="${i && typeof v === "string" && !/^[−+\-]?[\d.,]+( ?%| days| min| units)?$|^–$|^\d{4}-/.test(v) ? "l" : ""}">${v}</td>`).join("")}</tr>`).join("") +
      "</tbody></table>";
  }
  const tile = (k, v, d = "") => `<div class="tile"><div class="k">${k}</div><div class="v">${v}</div><div class="d">${d}</div></div>`;
  window.addEventListener("resize", () => Object.values(charts).forEach((c) => c.resize()));

  // ------------------------------------------------------------------ aggregations
  function cube(filterBank = true) {
    const ms = new Set(months());
    return RS.cube.filter((r) => ms.has(r[0]) && (!filterBank || inB(r[1])) && inC(r[2]));
  }
  const IDX = { prod: 4, exp: 5, disc: 6, req: 7, iss: 8, sub: 9, via: 10 };
  const tot = (rows, k) => sum(rows, (r) => r[IDX[k]]);
  function groupBy(rows, keyFn, k) {
    const o = {};
    rows.forEach((r) => { const key = keyFn(r); o[key] = (o[key] || 0) + (typeof k === "function" ? k(r) : r[IDX[k]]); });
    return o;
  }

  // ================================================================== pages
  function overview() {
    const rows = cube();
    const req = tot(rows, "req"), iss = tot(rows, "iss"), exp = tot(rows, "exp"), prod = tot(rows, "prod"), disc = tot(rows, "disc");
    const ms = new Set(months());
    const cat = RS.cat.filter((r) => ms.has(r[0]) && inB(r[1]) && inC(r[2]));
    const em = cat.filter((r) => r[4] === "Emergency");
    $("#ov-tiles").innerHTML = [
      tile("Units requested", fmt(req), `${months().length} months · ${bankName()}`),
      tile("Fill rate", pct(iss, req), "of requested units issued"),
      tile("Units short", fmt(req - iss), "asked for, not available"),
      tile("Units expired", fmt(exp), "left on a shelf too long"),
      tile("Wastage", pct(exp + disc, prod), "expired + discarded, of produced"),
      tile("Emergency fill rate", pct(sum(em, (r) => r[6]), sum(em, (r) => r[5])), "trauma, maternity, dengue…"),
    ].join("");
    $("#ov-headline").innerHTML = `<b>${bankName()}</b>: ${pct(iss, req)} of requested units were issued — ` +
      `<b>${fmt(req - iss)}</b> units short — while <b>${fmt(exp)}</b> units expired in the same period.`;

    const ml = months();
    const short = groupBy(rows, (r) => r[0], (r) => r[7] - r[8]);
    const ex = groupBy(rows, (r) => r[0], "exp");
    draw("c-paradox", {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      xAxis: xCat(ml.map(mlabel)), yAxis: yVal(),
      series: [
        { name: "Units short", type: "bar", data: ml.map((m) => short[m] || 0), itemStyle: barStyle(T.s[0]), barGap: "8%" },
        { name: "Units expired", type: "bar", data: ml.map((m) => ex[m] || 0), itemStyle: barStyle(T.s[1]) },
      ],
    }, { head: ["Month", "Units short", "Units expired"], rows: ml.map((m) => [mlabel(m), fmt(short[m] || 0), fmt(ex[m] || 0)]) });

    const all = cube(false);
    const bq = groupBy(all, (r) => r[1], "req"), bi = groupBy(all, (r) => r[1], "iss");
    const banks = Object.keys(bq).sort((a, b) => bi[a] / bq[a] - bi[b] / bq[b]);
    draw("c-bankfill", {
      grid: { left: 70, right: 46, top: 10, bottom: 24 },
      tooltip: { trigger: "item", formatter: (p) => `${BANK[p.name].bank_name}<br>Fill rate <b>${fmt(p.value, 1)}%</b><br>${fmt(bq[p.name] - bi[p.name])} units short` },
      xAxis: yVal({ max: 100, axisLabel: { formatter: "{value}%", color: T.ink2 } }),
      yAxis: xCat(banks),
      series: [{ type: "bar", data: banks.map((b) => ({ value: +(bi[b] / bq[b] * 100).toFixed(1),
        itemStyle: barStyle(S.bank === "all" || S.bank === b ? T.s[0] : T.grid, true) })),
        label: { show: true, position: "right", color: T.ink2, formatter: (p) => p.value.toFixed(1) + "%" }, barWidth: "60%" }],
    }, { head: ["Centre", "Requested", "Issued", "Fill rate"], rows: banks.slice().reverse().map((b) => [BANK[b].bank_name, fmt(bq[b]), fmt(bi[b]), pct(bi[b], bq[b])]) });

    const cs = Object.keys(COMP).filter(inC);
    $("#t-comp").innerHTML = table(["Component", "Shelf life", "Produced", "Requested", "Issued", "Fill rate", "Expired", "Expired % of produced", "Substituted", "Via transfer"],
      cs.map((c) => { const r = rows.filter((x) => x[2] === c); return [COMP[c], RS.meta.shelf[c] + " days", fmt(tot(r, "prod")), fmt(tot(r, "req")), fmt(tot(r, "iss")),
        pct(tot(r, "iss"), tot(r, "req")), fmt(tot(r, "exp")), pct(tot(r, "exp"), tot(r, "prod")), fmt(tot(r, "sub")), fmt(tot(r, "via"))]; }));
    const bc = F.by_component, sc = F.scenario;
    $("#ov-insights").innerHTML = [
      `<b>Shortage and wastage at the same time.</b> In ${F.paradox_month_pct}% of months one centre ran short of red cells, platelets or whole blood while a different centre let the same component expire.`,
      `<b>Platelets follow dengue.</b> Dengue platelet demand in Sep–Oct is ${F.dengue_peak_x}× the Jan–Apr level; platelet fill rate falls to ${F.plt_fill_dengue_pct}% in Sep–Nov, yet ${F.plt_expired_offseason_pct}% of platelets made in Jan–Apr expire (5-day shelf life).`,
      `<b>A predictable summer crunch.</b> ${Math.abs(F.collections_may_vs_feb_pct)}% fewer bags per day in May than in February (colleges closed, fewer camps). Red-cell fill drops to ${F.rbc_fill_summer_pct}%; ${F.thal_short_summer_pct}% of thalassaemia transfusion visits in May–June were short.`,
      `<b>Rare groups lose out.</b> Rh-negative patients got ${F.neg_group_fill_pct}% of the red cells they needed vs ${F.pos_group_fill_pct}% for Rh-positive; ${F.oneg_to_other_groups_pct}% of O-negative units went to other groups in emergencies.`,
      `<b>Plasma surplus.</b> FFP is produced at ${F.ffp_supply_to_demand_x}× the rate it is used: ${fmt(F.ffp_on_shelf)} units in freezers, ${fmt(F.ffp_expired)} expired — send it for fractionation.`,
      `<b>A networked policy</b> (wider emergency calls, compatible-group issue when stock allows, nightly moves of near-expiry units) would cut units short by ${sc.unfilled_cut_pct}% and expired units by ${sc.expired_cut_pct}% with the same donations — fill rate ${sc.asis_fill_pct}% → ${sc.smart_fill_pct}%.`,
    ].map((s) => `<li>${s}</li>`).join("");
  }

  function coverStatus(on, cover) {
    if (on === 0) return ["Stock-out", T.crit];
    if (cover < 2) return ["Critical (<2 days)", T.crit];
    if (cover < 5) return ["Low (2–5 days)", T.warn];
    if (cover > 20) return ["Over-stocked (>20 days)", T.s[6]];
    return ["Healthy", T.good];
  }
  function stock() {
    const latest = RS.latest.filter((r) => inB(r.b) && (S.comp === "all" ? r.c !== "FFP" : r.c === S.comp));
    const on = sum(latest, (r) => r.on), rate = sum(latest, (r) => r.rate);
    const crit = latest.filter((r) => r.on === 0 || r.on / Math.max(r.rate, 0.05) < 2).length;
    $("#st-tiles").innerHTML = [
      tile("Units on shelf", fmt(on), `${RS.meta.end} · ${S.comp === "all" ? "red cells, platelets, whole blood" : COMP[S.comp]}`),
      tile("Days of cover", fmt(on / Math.max(rate, 0.01), 1), "units ÷ average daily demand"),
      tile("Expiring in 48 h", fmt(sum(latest, (r) => r.e48)), "use first or move tonight"),
      tile("Shelves critical", `${crit} / ${latest.length}`, "centre × group below 2 days"),
      tile("Median red-cell age at issue", fmt(F.prbc_median_age_at_issue) + " days", "network, PRBC"),
    ].join("");
    // heatmap
    const comp = S.comp === "all" ? null : S.comp;
    $("#st-comp").textContent = comp ? COMP[comp] : "red cells: PRBC, or whole blood at centres without a component lab";
    const cells = RS.latest.filter((r) => (comp ? r.c === comp : r.c === "PRBC" || r.c === "WB"));
    const banks = [...new Set(cells.map((r) => r.b))];
    const data = cells.map((r) => { const cv = r.on / Math.max(r.rate, 0.05); const [lab, col] = coverStatus(r.on, cv);
      return { value: [GROUPS.indexOf(r.g), banks.indexOf(r.b), +cv.toFixed(1)], r, lab, cv,
        itemStyle: { color: col, borderColor: T.surface, borderWidth: 2, borderRadius: 4, opacity: inB(r.b) ? 1 : 0.35 } }; });
    draw("c-cover", {
      grid: { left: 64, right: 10, top: 10, bottom: 30 },
      tooltip: { trigger: "item", formatter: (p) => `${BANK[p.data.r.b].bank_name} · ${p.data.r.g} ${p.data.r.c}<br>` +
        `${p.data.r.on} units on shelf · ${p.data.r.rate} / day<br><b>${p.data.cv.toFixed(1)} days</b> · ${p.data.lab}<br>${p.data.r.e48} expire within 48 h` },
      xAxis: xCat(GROUPS, { position: "bottom" }), yAxis: xCat(banks, { inverse: true }),
      series: [{ type: "heatmap", data, label: { show: true, fontSize: 11, color: "#0b0b0b",
        formatter: (p) => (p.data.r.on === 0 ? "0" : p.data.cv >= 99 ? "99+" : p.data.cv.toFixed(p.data.cv < 10 ? 1 : 0)) } }],
    }, { head: ["Centre", "Group", "Component", "On shelf", "Demand / day", "Days of cover", "Status"],
      rows: cells.map((r) => { const cv = r.on / Math.max(r.rate, 0.05); return [r.b, r.g, r.c, r.on, r.rate, cv.toFixed(1), coverStatus(r.on, cv)[0]]; }) });
    $("#cover-legend").innerHTML = [["Stock-out / critical (<2 days)", T.crit], ["Low (2–5)", T.warn], ["Healthy (5–20)", T.good], ["Over-stocked (>20)", T.s[6]]]
      .map(([l, c]) => `<span><i style="background:${c}"></i>${l}</span>`).join("") + "<span>· number in each cell = days of cover</span>";

    // weekly stock trend
    const ms = months();
    const w = {};
    RS.stock_w.filter((r) => inB(r[1]) && inC(r[2]) && (S.comp !== "all" || r[2] !== "FFP") && ms.includes(r[0].slice(0, 7)))
      .forEach((r) => { (w[r[0]] = w[r[0]] || [0, 0]); w[r[0]][0] += r[3]; w[r[0]][1] += r[4]; });
    const wk = Object.keys(w).sort();
    draw("c-stock", {
      tooltip: { trigger: "axis" }, grid: { left: 56, right: 18, top: 36, bottom: 34 },
      xAxis: xCat(wk, { axisLabel: { color: T.ink2, formatter: (v) => mlabel(v.slice(0, 7)) } }), yAxis: yVal(),
      series: [
        { name: "Units on shelf", type: "line", data: wk.map((k) => Math.round(w[k][0])), showSymbol: false, lineStyle: { width: 2 }, itemStyle: { color: T.s[0] } },
        { name: "One week of demand", type: "line", data: wk.map((k) => Math.round(w[k][1] * 7)), showSymbol: false, lineStyle: { width: 2, type: "dashed" }, itemStyle: { color: T.s[1] } },
      ],
    }, { head: ["Week", "Units on shelf", "Demand × 7"], rows: wk.map((k) => [k, fmt(w[k][0]), fmt(w[k][1] * 7)]) });

    const rows = cube();
    const cs = Object.keys(COMP).filter(inC);
    draw("c-expired", {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      xAxis: xCat(ms.map(mlabel)), yAxis: yVal(),
      series: cs.map((c) => ({ name: c, type: "bar", stack: "e", data: ms.map((m) => tot(rows.filter((r) => r[0] === m && r[2] === c), "exp")),
        itemStyle: { color: T.comp[c], borderColor: T.surface, borderWidth: 1 } })),
    }, { head: ["Month", ...cs], rows: ms.map((m) => [mlabel(m), ...cs.map((c) => fmt(tot(rows.filter((r) => r[0] === m && r[2] === c), "exp")))]) });

    draw("c-age", {
      tooltip: { trigger: "axis", formatter: (p) => `${p[0].name} days old: <b>${fmt(p[0].value)}</b> units issued` },
      grid: { left: 60, right: 18, top: 20, bottom: 40 },
      xAxis: xCat(RS.age_rbc.map((r) => r[0]), { name: "age at issue (days)", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: T.ink2 } }), yAxis: yVal(),
      series: [{ type: "bar", data: RS.age_rbc.map((r) => r[1]), itemStyle: barStyle(T.s[0]), barCategoryGap: "12%" }],
    }, { head: ["Age (days)", "Units issued"], rows: RS.age_rbc.map((r) => [r[0], fmt(r[1])]) });
  }

  function shortage() {
    const rows = cube();
    const ms = new Set(months());
    const cat = RS.cat.filter((r) => ms.has(r[0]) && inB(r[1]) && inC(r[2]));
    const neg = rows.filter((r) => r[3].endsWith("-")), pos = rows.filter((r) => r[3].endsWith("+"));
    $("#sh-tiles").innerHTML = [
      tile("Units short", fmt(tot(rows, "req") - tot(rows, "iss")), bankName()),
      tile("Rh-negative fill rate", pct(tot(neg, "iss"), tot(neg, "req")), "O−, A−, B−, AB− patients"),
      tile("Rh-positive fill rate", pct(tot(pos, "iss"), tot(pos, "req")), "everyone else"),
      tile("Thalassaemia visits short", F.thal_visits_short_pct + "%", `${F.thal_short_summer_pct}% in May–June · ${F.thal_patients} patients`),
      tile("O− given to other groups", F.oneg_to_other_groups_pct + "%", "emergency substitution"),
      tile("Median emergency TAT", fmt(F.median_tat_emergency_min) + " min", `${fmt(F.median_tat_transfer_min)} min when sent from another centre`),
    ].join("");
    const ck = {}; cat.forEach((r) => { ck[r[3]] = (ck[r[3]] || 0) + r[5] - r[6]; });
    const cats = Object.keys(ck).sort((a, b) => ck[a] - ck[b]);
    draw("c-cat", {
      grid: { left: 140, right: 50, top: 10, bottom: 24 }, tooltip: { trigger: "item" },
      xAxis: yVal(), yAxis: xCat(cats),
      series: [{ type: "bar", data: cats.map((c) => ck[c]), itemStyle: barStyle(T.s[0], true), barWidth: "60%",
        label: { show: true, position: "right", color: T.ink2, formatter: (p) => fmt(p.value) } }],
    }, { head: ["Patient category", "Units short"], rows: cats.slice().reverse().map((c) => [c, fmt(ck[c])]) });

    const gq = groupBy(rows, (r) => r[3], "req"), gi = groupBy(rows, (r) => r[3], "iss");
    draw("c-group", {
      grid: { left: 46, right: 10, top: 20, bottom: 30 },
      tooltip: { trigger: "item", formatter: (p) => `${p.name}: <b>${fmt(p.value, 1)}%</b> filled<br>${fmt(gq[p.name] - gi[p.name])} units short of ${fmt(gq[p.name])}` },
      xAxis: xCat(GROUPS), yAxis: yVal({ min: (v) => Math.max(0, Math.floor(v.min / 10) * 10 - 10), max: 100, axisLabel: { formatter: "{value}%", color: T.ink2 } }),
      series: [{ type: "bar", data: GROUPS.map((g) => +(gi[g] / gq[g] * 100).toFixed(1)), itemStyle: barStyle(T.s[0]), barWidth: "55%",
        label: { show: true, position: "top", color: T.ink2, formatter: (p) => p.value.toFixed(0) + "%" } }],
    }, { head: ["Blood group", "Requested", "Issued", "Fill rate"], rows: GROUPS.map((g) => [g, fmt(gq[g]), fmt(gi[g]), pct(gi[g], gq[g])]) });

    const cs = Object.keys(COMP).filter(inC);
    const ser = cs.map((c) => { const r = rows.filter((x) => x[2] === c);
      return MNAME.map((_, i) => { const mr = r.filter((x) => +x[0].slice(5, 7) === i + 1); const q = tot(mr, "req"); return q ? +(tot(mr, "iss") / q * 100).toFixed(1) : null; }); });
    draw("c-season", {
      tooltip: { trigger: "axis", valueFormatter: (v) => (v == null ? "–" : v + "%") },
      grid: { left: 46, right: 60, top: 36, bottom: 30 },
      xAxis: xCat(MNAME, { boundaryGap: false }), yAxis: yVal({ min: (v) => Math.max(0, Math.floor(v.min / 10) * 10), max: 100, axisLabel: { formatter: "{value}%", color: T.ink2 } }),
      series: cs.map((c, i) => ({ name: c, type: "line", data: ser[i], symbolSize: 8, lineStyle: { width: 2 }, itemStyle: { color: T.comp[c], borderColor: T.surface, borderWidth: 2 },
        endLabel: { show: cs.length <= 4, formatter: c, color: T.ink2 } })),
    }, { head: ["Month", ...cs], rows: MNAME.map((m, j) => [m, ...ser.map((s) => (s[j] == null ? "–" : s[j] + "%"))]) });

    const hs = RS.hospitals.filter((h) => inB(h.b)).sort((a, b) => a.iss / a.req - b.iss / b.req);
    $("#t-hosp").innerHTML = table(["Hospital", "Centre", "Beds", "Units requested", "Fill rate", "Emergency share", "Median TAT (min)"],
      hs.map((h) => [h.name, h.b, h.beds, fmt(h.req), pct(h.iss, h.req), h.em + "%", fmt(h.tat)]));
  }

  function donors() {
    const ms = new Set(months());
    const d = RS.don.filter((r) => ms.has(r[0]) && inB(r[1]));
    const v = sum(d, (r) => r[4]), ok = sum(d, (r) => r[5]), df = sum(d, (r) => r[6]), tti = sum(d, (r) => r[7]);
    const camp = sum(d.filter((r) => r[2] === "Camp"), (r) => r[5]);
    $("#dn-tiles").innerHTML = [
      tile("Donor visits", fmt(v), bankName()), tile("Bags collected", fmt(ok), pct(camp, ok) + " at camps"),
      tile("Deferral rate", pct(df, v), `women: ${F.deferral_pct_female}% (low haemoglobin)`),
      tile("Infection-marker reactive", pct(tti, ok, 2), `replacement donors ${F.replacement_tti_x}× voluntary`),
      tile("Women donors", F.female_donor_share_pct + "%", "of registered donors"),
      tile("First-timers back in 12 months", F.return_12m_pct + "%", "network"),
    ].join("");
    const ml = months();
    const by = (src) => ml.map((m) => sum(d.filter((r) => r[0] === m && r[2] === src), (r) => r[5]));
    draw("c-don", {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } }, xAxis: xCat(ml.map(mlabel)), yAxis: yVal(),
      series: [{ name: "Camp", type: "bar", stack: "d", data: by("Camp"), itemStyle: { color: T.s[0], borderColor: T.surface, borderWidth: 1 } },
        { name: "Walk-in", type: "bar", stack: "d", data: by("Walk-in"), itemStyle: { color: T.s[1], borderColor: T.surface, borderWidth: 1, borderRadius: [4, 4, 0, 0] } }],
    }, { head: ["Month", "Camp", "Walk-in"], rows: ml.map((m, i) => [mlabel(m), fmt(by("Camp")[i]), fmt(by("Walk-in")[i])]) });

    const c = RS.camps.filter((r) => ms.has(r[0]) && inB(r[1]));
    const ct = {}; c.forEach((r) => { const o = (ct[r[2]] = ct[r[2]] || { n: 0, ok: 0, df: 0, reg: 0 }); o.n += r[3]; o.reg += r[4]; o.ok += r[5]; o.df += r[6]; });
    const types = Object.keys(ct).sort((a, b) => ct[a].ok / ct[a].n - ct[b].ok / ct[b].n);
    draw("c-camps", {
      grid: { left: 150, right: 50, top: 10, bottom: 24 },
      tooltip: { trigger: "item", formatter: (p) => { const o = ct[p.name]; return `${p.name}<br><b>${fmt(o.ok / o.n, 1)}</b> bags per camp · ${o.n} camps<br>deferral ${pct(o.df, o.reg)}`; } },
      xAxis: yVal(), yAxis: xCat(types),
      series: [{ type: "bar", data: types.map((t) => +(ct[t].ok / ct[t].n).toFixed(1)), itemStyle: barStyle(T.s[0], true), barWidth: "60%",
        label: { show: true, position: "right", color: T.ink2 } }],
    }, { head: ["Organiser", "Camps", "Bags per camp", "Deferral"], rows: types.slice().reverse().map((t) => [t, ct[t].n, fmt(ct[t].ok / ct[t].n, 1), pct(ct[t].df, ct[t].reg)]) });

    const co = RS.cohorts.filter((x) => x.n > 200);
    const maxk = Math.max(...co.map((x) => x.r.length));
    const ks = Array.from({ length: maxk }, (_, i) => "Q+" + (i + 1));
    const hd = []; co.forEach((x, yi) => x.r.forEach((v, xi) => hd.push([xi, yi, v])));
    const bins = [10, 20, 30, 40];          // 5 sequential steps, light -> dark = low -> high
    const step = (v) => bins.filter((b) => v >= b).length;
    draw("c-cohort", {
      grid: { left: 70, right: 16, top: 10, bottom: 54 },
      tooltip: { trigger: "item", formatter: (p) => `First gave in ${co[p.value[1]].q} (${fmt(co[p.value[1]].n)} donors)<br>${ks[p.value[0]]}: <b>${p.value[2]}%</b> gave again` },
      xAxis: xCat(ks), yAxis: xCat(co.map((x) => x.q), { inverse: true }),
      legend: { show: true, bottom: 0, left: "center", top: "auto", data: ["<10%", "10-20%", "20-30%", "30-40%", "40%+"] },
      series: [{ type: "heatmap", data: hd.map((h) => ({ value: h, itemStyle: { color: T.seq[step(h[2])], borderColor: T.surface, borderWidth: 2, borderRadius: 3 },
          label: { color: (step(h[2]) >= 3) === (document.documentElement.dataset.theme !== "dark") ? "#ffffff" : "#0b0b0b" } })),
        label: { show: true, fontSize: 11, formatter: (p) => Math.round(p.value[2]) + "%" } },
        ...["<10%", "10-20%", "20-30%", "30-40%", "40%+"].map((n, i) => ({ name: n, type: "scatter", data: [], itemStyle: { color: T.seq[i] } }))],
    }, { head: ["First quarter", "New donors", ...ks], rows: co.map((x) => [x.q, fmt(x.n), ...ks.map((_, i) => (x.r[i] == null ? "" : x.r[i] + "%"))]) });

    const rc = RS.recall.filter((r) => inB(r.home_bank_id)).slice(0, 60);
    $("#recall-sub").textContent = `${fmt(RS.dmetrics.recall_candidates)} donors are eligible today and have not given for 6+ months. Ranked by the return model (${RS.dmetrics.model}, ROC-AUC ${Math.max(RS.dmetrics.auc_gbm, RS.dmetrics.auc_logistic)}) × shortage at their centre × scarcity of their group.`;
    $("#t-recall").innerHTML = table(["Rank", "Donor", "Centre", "Group", "Donations", "Days since last", "First recruited at", "P(return)"],
      rc.map((r) => [r.rank, "D" + String(r.donor_id).padStart(6, "0"), r.home_bank_id, r.blood_group, r.donations, fmt(r.days_since_last), r.first_channel, fmt(r.p_return * 100, 0) + "%"]));
  }

  function forecast() {
    const rows = RS.forecast.filter((r) => inB(r[0]) && inC(r[1]));
    const w = {};
    rows.forEach((r) => { const o = (w[r[2]] = w[r[2]] || { a: null, bt: null, f: null, lo: 0, hi: 0, kind: new Set() });
      o.kind.add(r[3]);
      if (r[3] === "Actual") o.a = (o.a || 0) + r[4];
      if (r[3] === "Back-test") { o.bt = (o.bt || 0) + r[5]; o.lo += r[6]; o.hi += r[7]; }
      if (r[3] === "Forecast") { o.f = (o.f || 0) + r[5]; o.lo += r[6]; o.hi += r[7]; } });
    const wk = Object.keys(w).sort();
    const bt = wk.filter((k) => w[k].bt != null);
    const wape = sum(bt, (k) => Math.abs(w[k].a - w[k].bt)) / sum(bt, (k) => w[k].a) * 100;
    const fut = wk.filter((k) => w[k].f != null);
    const fm = RS.fmetrics;
    const single = S.bank !== "all" && S.comp !== "all";
    $("#fc-tiles").innerHTML = [
      tile("Forecast, next 8 weeks", fmt(sum(fut, (k) => w[k].f)) + " units", `${fut[0]} to ${fut[fut.length - 1]}`),
      tile("Back-test error (WAPE)", fmt(wape, 1) + "%", single ? "this series, last 13 weeks" : `summed selection · per-series average ${fm.wape.seasonal_index}%`),
      tile("Method used", "Seasonal index", "last year's shape × this year's growth"),
      tile("80% interval coverage", fm.interval_coverage_pct + "%", "of back-test weeks inside the band"),
    ].join("");
    $("#fc-sub").textContent = `${bankName()} · ${S.comp === "all" ? "all components" : COMP[S.comp]} · ` +
      (S.bank !== "all" && S.comp !== "all" ? "shaded band = 80% interval" : "pick one centre and one component to see the 80% interval");
    const lo = wk.map((k) => (single && (w[k].bt != null || w[k].f != null) ? +w[k].lo.toFixed(1) : null));
    const band = wk.map((k, i) => (lo[i] == null ? null : +(w[k].hi - w[k].lo).toFixed(1)));
    draw("c-fc", {
      tooltip: { trigger: "axis", formatter: (ps) => { const k = ps[0].axisValue, o = w[k];
        return `Week of ${k}<br>` + (o.a != null ? `Actual <b>${fmt(o.a)}</b><br>` : "") + (o.bt != null ? `Back-test forecast <b>${fmt(o.bt)}</b><br>` : "") +
          (o.f != null ? `Forecast <b>${fmt(o.f)}</b><br>` : "") + (lo[wk.indexOf(k)] != null ? `80% band ${fmt(o.lo)}–${fmt(o.hi)}` : ""); } },
      grid: { left: 56, right: 20, top: 36, bottom: 34 },
      xAxis: xCat(wk, { boundaryGap: false, axisLabel: { color: T.ink2, formatter: (v) => mlabel(v.slice(0, 7)) } }), yAxis: yVal(),
      series: [
        { name: "band-lo", type: "line", data: lo, stack: "band", lineStyle: { opacity: 0 }, symbol: "none", tooltip: { show: false } },
        { name: "80% interval", type: "line", data: band, stack: "band", lineStyle: { opacity: 0 }, symbol: "none", areaStyle: { color: T.s[1], opacity: 0.15 }, itemStyle: { color: T.s[1], opacity: 0.3 } },
        { name: "Actual", type: "line", data: wk.map((k) => w[k].a), showSymbol: false, lineStyle: { width: 2 }, itemStyle: { color: T.s[0] } },
        { name: "Back-test forecast", type: "line", data: wk.map((k) => (w[k].bt == null ? null : +w[k].bt.toFixed(0))), showSymbol: false, lineStyle: { width: 2, type: "dashed" }, itemStyle: { color: T.s[1] } },
        { name: "Forecast", type: "line", data: wk.map((k) => (w[k].f == null ? null : +w[k].f.toFixed(0))), symbolSize: 8, lineStyle: { width: 2 }, itemStyle: { color: T.s[1], borderColor: T.surface, borderWidth: 2 } },
      ],
      legend: { top: 0, left: 0, data: ["Actual", "Back-test forecast", "Forecast", "80% interval"], textStyle: { color: T.ink2 } },
    }, { head: ["Week", "Actual", "Back-test", "Forecast", "Low", "High"], rows: wk.map((k, i) => [k, fmt(w[k].a), fmt(w[k].bt), fmt(w[k].f), lo[i] == null ? "" : fmt(w[k].lo), lo[i] == null ? "" : fmt(w[k].hi)]) });

    const names = { naive_ma8: "8-week average", seasonal_naive: "Same week last year", seasonal_index: "Seasonal index", gradient_boosting: "Gradient boosting" };
    const src = S.comp !== "all" && fm.wape_by_component[S.comp] ? fm.wape_by_component[S.comp] : fm.wape;
    const ks = Object.keys(names).sort((a, b) => src[b] - src[a]);
    draw("c-wape", {
      grid: { left: 140, right: 50, top: 10, bottom: 24 }, tooltip: { trigger: "item", formatter: (p) => `${p.name}: <b>${p.value}%</b> WAPE` },
      xAxis: yVal({ axisLabel: { formatter: "{value}%", color: T.ink2 } }), yAxis: xCat(ks.map((k) => names[k])),
      series: [{ type: "bar", data: ks.map((k) => ({ value: src[k], itemStyle: barStyle(k === fm.winner ? T.s[0] : T.axis, true) })), barWidth: "55%",
        label: { show: true, position: "right", color: T.ink2, formatter: "{c}%" } }],
    }, { head: ["Method", "WAPE"], rows: ks.map((k) => [names[k], src[k] + "%"]) });
    $("#fc-why").innerHTML = `<p>The back-test window (Sep–Nov 2026) is the dengue peak, and 2026 was a worse season than 2025. A moving average lags the surge; the tree model has only seen one previous season and cannot predict values outside what it trained on.</p>
      <p>The <b>seasonal index</b> takes the same three weeks last year and scales them by this year's 26-week growth: WAPE ${fm.wape.seasonal_index}% overall, and for platelets ${fm.wape_by_component.PLT.seasonal_index}% vs ${fm.wape_by_component.PLT.naive_ma8}% with a moving average.</p>
      <p>With three or more years of history the ML model should be re-tested; the code keeps whichever method wins the back-test.</p>`;
  }

  function network() {
    const cs = Object.keys(COMP).filter(inC);
    const ms = months();
    const sc = RS.scen.filter((r) => cs.includes(r[2]) && ms.includes(r[1]));
    const g = (pol, i) => sum(sc.filter((r) => r[0] === pol), (r) => r[i]);
    const A = { req: g("As-is", 3), iss: g("As-is", 4), unf: g("As-is", 5), exp: g("As-is", 6), tr: g("As-is", 7) };
    const B = { req: g("Smart network", 3), iss: g("Smart network", 4), unf: g("Smart network", 5), exp: g("Smart network", 6), tr: g("Smart network", 7) };
    $("#nw-tiles").innerHTML = [
      tile("Fill rate today", pct(A.iss, A.req), "as-is policy (all centres)"),
      tile("Fill rate, network policy", pct(B.iss, B.req), `+${fmt(B.iss - A.iss)} units issued`),
      tile("Units short", "−" + pct(A.unf - B.unf, A.unf, 0), `${fmt(A.unf)} → ${fmt(B.unf)}`),
      tile("Units expired", "−" + pct(A.exp - B.exp, A.exp, 0), `${fmt(A.exp)} → ${fmt(B.exp)}`),
      tile("Units moved between centres", fmt(B.tr), `vs ${fmt(A.tr)} today`),
    ].join("");
    const series = (pol, i) => ms.map((m) => sum(sc.filter((r) => r[0] === pol && r[1] === m), (r) => r[i]));
    draw("c-scen", {
      tooltip: { trigger: "axis" }, xAxis: xCat(ms.map(mlabel), { boundaryGap: false }), yAxis: yVal(),
      series: [{ name: "Today (as-is)", type: "line", data: series("As-is", 5), symbolSize: 7, lineStyle: { width: 2 }, itemStyle: { color: T.s[0], borderColor: T.surface, borderWidth: 2 } },
        { name: "Network policy", type: "line", data: series("Smart network", 5), symbolSize: 7, lineStyle: { width: 2 }, itemStyle: { color: T.s[2], borderColor: T.surface, borderWidth: 2 } }],
    }, { head: ["Month", "Short today", "Short with network policy"], rows: ms.map((m, i) => [mlabel(m), fmt(series("As-is", 5)[i]), fmt(series("Smart network", 5)[i])]) });

    // map of centres (lon/lat as x/y) with tonight's transfers
    const plan = RS.transfers_today.filter((t) => inC(t.component) && (S.bank === "all" || t.from_bank_id === S.bank || t.to_bank_id === S.bank));
    const red = {}; RS.latest.filter((r) => r.c === "PRBC" || r.c === "WB").forEach((r) => { const o = (red[r.b] = red[r.b] || [0, 0]); o[0] += r.on; o[1] += r.rate; });
    const nodes = RS.banks.map((b) => { const cv = red[b.bank_id][0] / Math.max(red[b.bank_id][1], 0.05); const [lab, col] = coverStatus(red[b.bank_id][0], cv);
      const off = { "PUN-C": [0, 0], "PUN-H": [0.16, -0.06], PCMC: [-0.1, 0.14] }[b.bank_id] || [0, 0];
      return { name: b.bank_id, x: b.lon + off[0], y: b.lat + off[1], value: cv, lab, symbolSize: b.component_lab ? 26 : 18,
        itemStyle: { color: col, borderColor: T.surface, borderWidth: 2, opacity: inB(b.bank_id) ? 1 : 0.4 },
        label: { show: true, position: b.bank_id === "PUN-C" ? "left" : "right", color: T.ink, formatter: b.bank_id } }; });
    const agg = {}; plan.forEach((t) => { const k = t.from_bank_id + ">" + t.to_bank_id; agg[k] = (agg[k] || 0) + t.units; });
    draw("c-map", {
      tooltip: { formatter: (p) => (p.dataType === "edge" ? `${p.data.source} → ${p.data.target}: <b>${p.data.value}</b> units tonight` :
        `${BANK[p.name].bank_name}<br>${BANK[p.name].ownership} · ${BANK[p.name].component_lab ? "component lab" : "whole blood only"}<br>Red cells: <b>${p.value.toFixed(1)} days</b> of cover (${p.data.lab})`) },
      xAxis: { type: "value", show: false, min: 73.4, max: 76.4 }, yAxis: { type: "value", show: false, min: 16.4, max: 19.0 }, grid: { left: 10, right: 60, top: 10, bottom: 10 },
      series: [{ type: "graph", layout: "none", coordinateSystem: "cartesian2d", data: nodes.map((n) => Object.assign({}, n, { value: [n.x, n.y], cv: n.value })),
        edgeSymbol: ["none", "arrow"], edgeSymbolSize: 9,
        links: Object.entries(agg).map(([k, v]) => ({ source: k.split(">")[0], target: k.split(">")[1], value: v,
          lineStyle: { width: Math.min(6, 1.5 + v / 6), color: T.s[0], curveness: 0.18, opacity: 0.85 } })) }],
    }, { head: ["Centre", "District", "Red-cell days of cover", "Status"], rows: nodes.map((n) => [BANK[n.name].bank_name, BANK[n.name].district, n.value.toFixed(1), n.lab]) });
    // graph uses value for tooltip: patch formatter values
    charts["c-map"].setOption({ tooltip: { formatter: (p) => (p.dataType === "edge" ? `${p.data.source} → ${p.data.target}: <b>${p.data.value}</b> units tonight` :
      `${BANK[p.name].bank_name}<br>${BANK[p.name].ownership} · ${BANK[p.name].component_lab ? "component lab" : "whole blood only"}<br>Red cells: <b>${p.data.cv.toFixed(1)} days</b> of cover (${p.data.lab})`) } });

    $("#plan-sub").textContent = `${plan.length} moves, ${fmt(sum(plan, (t) => t.units))} units · plan date ${RS.meta.end} · units that expire within the window are sent to centres below safe stock`;
    $("#t-plan").innerHTML = plan.length ? table(["From", "To", "Component", "Group", "Units", "Earliest expiry", "Road km", "From cover (days)", "To cover (days)"],
      plan.map((t) => [t.from_bank_id, t.to_bank_id, t.component, t.blood_group, t.units, String(t.earliest_expiry).slice(0, 10), fmt(t.road_km), t.from_days_of_cover, t.to_days_of_cover]))
      : "<p class='sub'>No transfers needed for this selection.</p>";
    const sb = F.scenario_by_component;
    $("#t-scen").innerHTML = table(["Component", "Fill today", "Fill (network)", "Expired today", "Expired (network)"],
      Object.keys(sb).map((c) => [COMP[c], sb[c].asis_fill + "%", sb[c].smart_fill + "%", fmt(sb[c].asis_expired), fmt(sb[c].smart_expired)]));
    $("#nw-policy").innerHTML = `<p><b>Network policy</b> = three rule changes, replayed on the same two years of donations and requests:</p>
      <ol><li>Emergency calls go to every centre within 260 km, not only the same district.</li>
      <li>Routine requests may use a compatible blood group when that group has more than 7 days of cover.</li>
      <li>Every night, red cells expiring within 7 days (platelets: 2 days) move from centres with plenty of cover to centres below safe stock.</li></ol>`;
  }

  function about() {
    const f = F;
    $("#about").innerHTML = `<h2>What this is</h2>
      <p>RaktSetu ("blood bridge") is an operations analytics project for a network of <b>10 blood centres and 40 hospitals</b> in Pune, Pimpri-Chinchwad, Baramati, Kolhapur, Ichalkaranji, Sangli, Satara, Karad and Solapur, over <b>${f.period}</b>.
      It asks one question: <i>why do hospitals run short of blood while blood centres throw units away?</i></p>
      <h2>The data is synthetic — on purpose</h2>
      <p>Unit-level blood bank records are confidential health data, so the data is <b>generated from documented business rules</b> (<code>scripts/config.py</code>): Indian blood-group mix, donor deferral and infection-marker rates, shelf lives (red cells 35/42 days, platelets 5, plasma 1 year), camp seasonality (summer holidays, festivals), dengue seasonality and scheduled thalassaemia transfusions.
      A day-by-day inventory engine (<code>scripts/engine.py</code>) then issues units first-expiry-first-out, substitutes compatible groups in emergencies, phones other centres and expires what is left — so shortage and wastage are <b>outcomes</b>, not typed-in numbers. Centres, hospitals, donors and patients are fictional.</p>
      <h2>Scale</h2>
      <p>${fmt(f.donor_visits)} donor visits · ${fmt(f.donations_collected)} bags · ${fmt(f.units_produced)} blood units traced from collection to issue, expiry or discard · ${fmt(f.units_requested)} units requested on ${fmt(RS.cube.length)} month × centre × component × group cells · ${fmt(f.camps)} camps · ${f.thal_patients} thalassaemia patients.</p>
      <h2>Built with</h2>
      <p>Python (pandas, NumPy, scikit-learn) · SQLite + 15 SQL queries (CTEs, window functions) · Power BI (PBIP/TMDL, 92 DAX measures, RLS, what-if parameter) · Tableau (LOD, table calcs, parameters) · this dashboard (ECharts, plain JavaScript, GitHub Pages).</p>
      <p>Source, data dictionary and findings: <a href="https://github.com/rahulsuryvanshi810/raktsetu">github.com/rahulsuryvanshi810/raktsetu</a></p>`;
  }

  const PAGES = { overview, stock, shortage, donors, forecast, network, about };
  let current = "overview";
  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll("#tabs button").forEach((x) => x.classList.toggle("on", x === b));
    document.querySelectorAll(".page").forEach((p) => p.classList.toggle("on", p.id === "p-" + b.dataset.page));
    current = b.dataset.page;
    location.hash = current;
    render();
  }));
  function render() {
    readTheme();
    $("#filters").style.display = current === "about" ? "none" : "";
    $("#f-note").textContent = current === "stock" ? "Stock tiles and the heatmap show the last day of data." :
      current === "network" ? "The policy comparison is network-wide; centre filter applies to the transfer plan." : "";
    PAGES[current]();
    requestAnimationFrame(() => Object.values(charts).forEach((c) => c.resize()));
  }
  $("#theme").addEventListener("click", () => {
    const dark = document.documentElement.dataset.theme !== "dark";
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("rs-theme", dark ? "dark" : "light");
    render();
  });
  const h = location.hash.slice(1);
  if (PAGES[h]) document.querySelector(`#tabs button[data-page="${h}"]`).click();
  else render();
})();
