# -------------------------------------------------
# Risk engine — Monte Carlo paths + historical stress.
# -------------------------------------------------
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np


ASSUMPTIONS = {
    "equity": {"mu": 0.12, "sigma": 0.18, "note": "Nifty-like long-run prior"},
    "fcnr": {"mu": 0.045, "sigma": 0.04, "note": "USD deposit + mild FX in INR terms"},
    "gold": {"mu": 0.08, "sigma": 0.16, "note": "INR gold long-run prior"},
    "liquid": {"mu": 0.055, "sigma": 0.01, "note": "cash / liquid / short FD"},
    "other": {"mu": 0.06, "sigma": 0.08, "note": "hybrid / residual"},
}

STRESS_SCENARIOS = {
    "2008-like": {
        "label": "2008-like equity crash",
        "shocks": {"equity": -0.45, "fcnr": 0.05, "gold": 0.10, "liquid": 0.02, "other": -0.20},
        "note": "Global GFC-style equity drawdown; gold/USD often firmer in INR.",
    },
    "2020-like": {
        "label": "2020 COVID crash (trough)",
        "shocks": {"equity": -0.35, "fcnr": 0.03, "gold": 0.08, "liquid": 0.01, "other": -0.15},
        "note": "March 2020-style trough before recovery.",
    },
    "inr_shock": {
        "label": "INR -10% vs USD (FCNR mark)",
        "shocks": {"equity": -0.05, "fcnr": 0.10, "gold": 0.06, "liquid": 0.0, "other": -0.02},
        "note": "Rupee weakens 10%; FCNR INR value rises; equity modest risk-off.",
    },
    "rate_spike": {
        "label": "Rate spike / risk-off",
        "shocks": {"equity": -0.15, "fcnr": -0.02, "gold": -0.05, "liquid": 0.01, "other": -0.08},
        "note": "Equity and duration-sensitive sleeves under pressure.",
    },
}


@dataclass
class SleeveWeights:
    equity: float
    fcnr: float
    gold: float
    liquid: float
    other: float
    total_assets: float

    def as_dict(self):
        return {
            "equity": self.equity,
            "fcnr": self.fcnr,
            "gold": self.gold,
            "liquid": self.liquid,
            "other": self.other,
        }


@dataclass
class MonteCarloResult:
    years: int
    n_paths: int
    start_value: float
    median_end: float
    p10_end: float
    p90_end: float
    mean_end: float
    prob_dd_gt_20: float
    prob_end_below_start: float
    median_cagr: float
    assumptions_note: str


@dataclass
class StressResult:
    key: str
    label: str
    start_value: float
    end_value: float
    pct_change: float
    note: str
    sleeve_impact: dict


def sleeves_from_session(session: dict) -> SleeveWeights:
    assets = session.get("cc_assets") or {}
    total = 0.0
    for k in ("total_assets", "Total Assets", "total"):
        try:
            if assets.get(k) is not None:
                total = float(assets.get(k))
                break
        except (TypeError, ValueError):
            pass
    if total <= 0:
        for k, v in assets.items():
            try:
                total += max(float(v), 0.0)
            except (TypeError, ValueError):
                pass

    def _pct_key(*keys, default=None):
        for k in keys:
            v = session.get(k)
            if v is None:
                continue
            try:
                x = float(v)
            except (TypeError, ValueError):
                continue
            if x > 1.5:
                x = x / 100.0
            return max(0.0, min(1.0, x))
        return default

    eq = _pct_key("cc_equity_ex_liquid_pct", "cc_equity_pct")
    fcnr = _pct_key("cc_fcnr_pct")
    gold = _pct_key("cc_gold_pct")
    liquid = _pct_key("cc_liquid_pct")
    if eq is None:
        eq = 0.24
    if fcnr is None:
        fcnr = 0.45
    if gold is None:
        gold = 0.06
    if liquid is None:
        liquid = 0.04
    other = max(0.0, 1.0 - eq - fcnr - gold - liquid)
    if total <= 0:
        total = float(session.get("cc_net_worth") or 0) or 1.0
    return SleeveWeights(equity=eq, fcnr=fcnr, gold=gold, liquid=liquid, other=other, total_assets=total)


def run_monte_carlo(sleeves: SleeveWeights, *, years: int = 5, n_paths: int = 8000, seed: int = 42) -> MonteCarloResult:
    years = int(max(1, min(30, years)))
    n_paths = int(max(500, min(20000, n_paths)))
    rng = np.random.default_rng(seed)
    w = sleeves.as_dict()
    names = list(w.keys())
    mu = np.array([ASSUMPTIONS[n]["mu"] for n in names], dtype=float)
    sig = np.array([ASSUMPTIONS[n]["sigma"] for n in names], dtype=float)
    weights = np.array([w[n] for n in names], dtype=float)
    start = float(sleeves.total_assets)

    end_vals = np.empty(n_paths, dtype=float)
    dd_flags = np.zeros(n_paths, dtype=bool)
    for i in range(n_paths):
        value = start
        peak = start
        for _ in range(years):
            r = rng.normal(mu, sig)
            port_r = float(np.dot(weights, r))
            value *= max(0.05, 1.0 + port_r)
            peak = max(peak, value)
            if peak > 0 and (peak - value) / peak >= 0.20:
                dd_flags[i] = True
        end_vals[i] = value

    median_end = float(np.median(end_vals))
    p10 = float(np.percentile(end_vals, 10))
    p90 = float(np.percentile(end_vals, 90))
    mean_end = float(np.mean(end_vals))
    prob_dd = float(np.mean(dd_flags))
    prob_below = float(np.mean(end_vals < start))
    if start > 0 and median_end > 0:
        median_cagr = (median_end / start) ** (1.0 / years) - 1.0
    else:
        median_cagr = 0.0
    note = (
        "Priors: "
        + "; ".join(f"{k} mu={ASSUMPTIONS[k]['mu']:.0%} sig={ASSUMPTIONS[k]['sigma']:.0%}" for k in names)
        + ". Independent annual shocks; not a forecast."
    )
    return MonteCarloResult(
        years=years, n_paths=n_paths, start_value=start, median_end=median_end,
        p10_end=p10, p90_end=p90, mean_end=mean_end, prob_dd_gt_20=prob_dd,
        prob_end_below_start=prob_below, median_cagr=median_cagr, assumptions_note=note,
    )


def run_stress(sleeves: SleeveWeights, scenario_key: str) -> Optional[StressResult]:
    sc = STRESS_SCENARIOS.get(scenario_key)
    if not sc:
        return None
    start = float(sleeves.total_assets)
    w = sleeves.as_dict()
    impact = {}
    end = 0.0
    for name, weight in w.items():
        shock = float(sc["shocks"].get(name, 0.0))
        sleeve_start = start * weight
        sleeve_end = sleeve_start * (1.0 + shock)
        impact[name] = {"weight": weight, "shock": shock, "start": sleeve_start, "end": sleeve_end, "delta": sleeve_end - sleeve_start}
        end += sleeve_end
    pct = (end / start - 1.0) if start > 0 else 0.0
    return StressResult(key=scenario_key, label=sc["label"], start_value=start, end_value=end, pct_change=pct, note=sc["note"], sleeve_impact=impact)


def all_stress(sleeves: SleeveWeights) -> list:
    return [run_stress(sleeves, k) for k in STRESS_SCENARIOS]


def render_risk_panel(st, session=None) -> None:
    session = session if session is not None else st.session_state
    sleeves = sleeves_from_session(session)
    st.caption(
        f"Sleeves used for simulation — equity {sleeves.equity:.0%} · FCNR/USD {sleeves.fcnr:.0%} · "
        f"gold {sleeves.gold:.0%} · liquid {sleeves.liquid:.0%} · other {sleeves.other:.0%} · "
        f"start ₹{sleeves.total_assets:,.0f}"
    )
    c1, c2, c3 = st.columns([1, 1.2, 1])
    with c1:
        years = st.selectbox(
            "Horizon (years)",
            [1, 2, 3, 5, 7, 10],
            index=3,
            key="mc_years",
            help="How far ahead to project portfolio value under random annual returns.",
        )
    with c2:
        n_paths = st.selectbox(
            "Simulations",
            [1000, 2000, 5000, 8000],
            index=2,
            key="mc_paths",
            help="Number of random future paths. More = smoother median/P10/P90. Not related to SIP or holdings count.",
        )
    with c3:
        run = st.button("Run simulation", type="primary", key="mc_run")

    st.caption(
        "**What this is:** each simulation draws random yearly returns for equity / FCNR / gold / liquid "
        "from long-run assumptions, then compounds your *current sleeve mix*. "
        "Median / P10–P90 are the middle and wide range of those endings. "
        "**P(drawdown >20%)** = share of paths where peak-to-trough fall exceeded 20%. Not a forecast."
    )

    if run or "mc_last" in st.session_state:
        if run:
            result = run_monte_carlo(sleeves, years=int(years), n_paths=int(n_paths))
            st.session_state["mc_last"] = result
        else:
            result = st.session_state["mc_last"]
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Median end", f"₹{result.median_end/1e7:.2f} Cr")
        k2.metric("P10 – P90", f"₹{result.p10_end/1e7:.2f} – {result.p90_end/1e7:.2f} Cr")
        k3.metric("P(drawdown >20%)", f"{result.prob_dd_gt_20:.0%}")
        k4.metric("Median CAGR", f"{result.median_cagr:.1%}")
        st.caption(result.assumptions_note)

    st.markdown("##### Stress tests (one-shot shocks on current mix)")
    stress_rows = []
    for s in all_stress(sleeves):
        if s is None:
            continue
        stress_rows.append({
            "Scenario": s.label,
            "End": round(s.end_value),
            "Change": f"{s.pct_change:+.1%}",
            "Note": s.note[:72],
        })
    if stress_rows:
        try:
            import pandas as pd
            st.dataframe(
                pd.DataFrame(stress_rows),
                hide_index=True,
                use_container_width=True,
                column_config={
                    "Scenario": st.column_config.TextColumn("Scenario", width="medium"),
                    "End": st.column_config.NumberColumn("End ₹", format="₹%.0f", width="small"),
                    "Change": st.column_config.TextColumn("%", width="small"),
                    "Note": st.column_config.TextColumn("Note", width="large"),
                },
            )
        except Exception:
            for r in stress_rows:
                st.markdown(f"- **{r['Scenario']}**: {r['Change']}")
