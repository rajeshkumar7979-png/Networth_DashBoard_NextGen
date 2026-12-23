# -------------------------------------------------
# Look-through panel — family underlying concentration + coverage.
# -------------------------------------------------
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Optional

from lib.overlap import family_look_through, concentration_flags, holding_key


def load_holdings_cache():
    """scheme_code + ISIN:… → holdings list (unwraps on-disk entry dicts)."""
    import json
    from pathlib import Path
    try:
        from lib.config import DATA_DIR
        path = DATA_DIR / "mf_holdings_cache.json"
    except Exception:
        path = Path("data/mf_holdings_cache.json")
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for key, val in data.items():
        holdings_list, isin = None, None
        if isinstance(val, list):
            holdings_list = val
        elif isinstance(val, dict):
            h = val.get("holdings")
            if isinstance(h, list):
                holdings_list = h
            isin = str(val.get("isin") or "").strip().upper() or None
        if not holdings_list:
            continue
        sk = str(key).strip()
        out[sk] = holdings_list
        if isin:
            out["ISIN:" + isin] = holdings_list
    return out


@dataclass
class LookthroughReport:
    coverage_pct: Optional[float]
    covered_value: float
    mf_value: float
    covered_funds: int
    missing_funds: int
    missing_names: list
    rows: list
    concentration: list
    direct_stock_rows: list
    total_assets: float
    top_combined: list
    notes: list = field(default_factory=list)


def _f(x):
    try:
        if x is None:
            return None
        v = float(x)
        if v != v:
            return None
        return v
    except (TypeError, ValueError):
        return None


def _s(x):
    if x is None:
        return ""
    return str(x).strip()


def build_lookthrough_report(session: dict) -> LookthroughReport:
    books = session.get("cc_books") or {}
    mf = books.get("mf")
    stocks = books.get("stocks")
    assets = session.get("cc_assets") or {}
    total_assets = _f(assets.get("total_assets")) or _f(session.get("cc_net_worth")) or 0.0

    cache = load_holdings_cache()
    notes = []
    if not cache:
        notes.append("Holdings cache empty — run holdings refresh workflow.")

    fund_by_isin = {}
    fund_name = {}
    mf_value = 0.0
    if mf is not None and hasattr(mf, "iterrows") and not getattr(mf, "empty", True):
        for _, row in mf.iterrows():
            isin = _s(row.get("ISIN")).upper()
            name = _s(row.get("Fund Name"))
            val = _f(row.get("Current Value")) or 0.0
            if val <= 0:
                val = _f(row.get("Invested Amount") or row.get("Invested")) or 0.0
            mf_value += max(val, 0.0)
            if isin:
                fund_by_isin[isin] = fund_by_isin.get(isin, 0.0) + max(val, 0.0)
                fund_name[isin] = fund_name.get(isin) or name

    if total_assets <= 0:
        total_assets = mf_value

    stock_exposure = defaultdict(list)
    covered_value = 0.0
    covered_funds = 0
    missing = []

    for isin, fval in fund_by_isin.items():
        holdings = cache.get("ISIN:" + isin)
        if not holdings:
            missing.append(fund_name.get(isin, isin))
            continue
        if isinstance(holdings, dict):
            holdings = holdings.get("holdings") or []
        if not isinstance(holdings, list) or not holdings:
            missing.append(fund_name.get(isin, isin))
            continue
        covered_funds += 1
        covered_value += fval
        fname = fund_name.get(isin, isin)
        for h in holdings:
            if not isinstance(h, dict):
                continue
            hname = _s(h.get("name"))
            hisin = _s(h.get("isin")).upper() or None
            w = _f(h.get("weight_pct") if h.get("weight_pct") is not None else h.get("weight"))
            if w is None or w <= 0 or not hname:
                continue
            key = holding_key(hisin, hname)
            if not key:
                continue
            stock_exposure[key].append((fname, w, fval, hname))

    rows = family_look_through(dict(stock_exposure), mf_value if mf_value > 0 else covered_value)
    conc = concentration_flags(rows, threshold_pct=5.0)

    direct = []
    if stocks is not None and hasattr(stocks, "iterrows") and not getattr(stocks, "empty", True):
        for _, row in stocks.iterrows():
            name = _s(row.get("Stock Name") or row.get("Name") or row.get("Symbol"))
            val = _f(row.get("Current Value") or row.get("Market Value")) or 0.0
            if not name or val <= 0:
                continue
            direct.append({
                "name": name,
                "exposure_inr": val,
                "pct_of_assets": (val / total_assets * 100.0) if total_assets else None,
                "source": "direct",
            })

    combined = defaultdict(lambda: {"exposure_inr": 0.0, "sources": set(), "n_funds": 0})
    for r in rows:
        nm = (r.get("name") or "").strip()
        if not nm:
            continue
        combined[nm]["exposure_inr"] += float(r.get("exposure_inr") or 0)
        combined[nm]["n_funds"] = max(combined[nm]["n_funds"], int(r.get("n_funds") or 0))
        combined[nm]["sources"].add("mf")
    for d in direct:
        nm = d["name"]
        combined[nm]["exposure_inr"] += float(d["exposure_inr"])
        combined[nm]["sources"].add("direct")

    top_combined = []
    for nm, v in combined.items():
        exp = v["exposure_inr"]
        top_combined.append({
            "name": nm,
            "exposure_inr": exp,
            "pct_of_assets": (exp / total_assets * 100.0) if total_assets else None,
            "n_funds": v["n_funds"],
            "sources": "+".join(sorted(v["sources"])),
        })
    top_combined.sort(key=lambda x: -x["exposure_inr"])

    coverage_pct = (covered_value / mf_value * 100.0) if mf_value > 0 else None
    if coverage_pct is not None and coverage_pct < 50:
        notes.append(f"Holdings coverage {coverage_pct:.0f}% of MF book — concentration understated.")
    if not rows and mf_value > 0:
        notes.append("No look-through rows — check ISIN match to holdings cache.")

    return LookthroughReport(
        coverage_pct=coverage_pct,
        covered_value=covered_value,
        mf_value=mf_value,
        covered_funds=covered_funds,
        missing_funds=len(missing),
        missing_names=missing[:12],
        rows=rows[:25],
        concentration=conc[:15],
        direct_stock_rows=direct[:20],
        total_assets=total_assets,
        top_combined=top_combined[:15],
        notes=notes,
    )


def heavy_underlying_names(report: LookthroughReport, threshold_pct_assets: float = 3.0) -> set:
    out = set()
    for r in report.top_combined:
        pct = r.get("pct_of_assets")
        if pct is not None and pct >= threshold_pct_assets:
            out.add((r.get("name") or "").lower())
    return out


def render_lookthrough_panel(st, session=None):
    session = session if session is not None else st.session_state
    if not session.get("cc_books"):
        st.info("Open Command Center once so MF/stocks books load.")
        return None
    report = build_lookthrough_report(session)
    st.session_state["cc_lookthrough_report"] = report

    cov = f"{report.coverage_pct:.0f}%" if report.coverage_pct is not None else "n/a"
    st.markdown(
        f"**Holdings coverage** {cov} of MF book "
        f"(₹{report.covered_value:,.0f} / ₹{report.mf_value:,.0f}) · "
        f"{report.covered_funds} funds matched · {report.missing_funds} missing"
    )
    for n in report.notes:
        st.caption(n)

    if report.top_combined:
        st.markdown("##### Hidden concentration (MF look-through + direct)")
        try:
            import pandas as pd
            df = pd.DataFrame([
                {
                    "Name": r["name"][:40],
                    "₹": round(r["exposure_inr"]),
                    "% assets": None if r["pct_of_assets"] is None else round(r["pct_of_assets"], 2),
                    "Sources": r["sources"],
                    "Funds": r["n_funds"],
                }
                for r in report.top_combined[:12]
            ])
            st.dataframe(df, hide_index=True, use_container_width=True)
        except Exception:
            for r in report.top_combined[:8]:
                pct = r.get("pct_of_assets")
                if pct is not None:
                    st.markdown(f"- **{r['name']}** ₹{r['exposure_inr']:,.0f} ({pct:.1f}% assets)")
                else:
                    st.markdown(f"- **{r['name']}** ₹{r['exposure_inr']:,.0f}")

    if report.concentration:
        with st.expander(f"MF-book concentration ≥5% ({len(report.concentration)})", expanded=False):
            for r in report.concentration:
                st.markdown(
                    f"- {r.get('name')}: {r.get('pct_of_mf'):.1f}% of MF · "
                    f"{r.get('n_funds')} funds · ₹{r.get('exposure_inr'):,.0f}"
                )

    if report.missing_names:
        with st.expander(f"Unmatched funds ({len(report.missing_names)})", expanded=False):
            st.caption(", ".join(report.missing_names))

    return report
