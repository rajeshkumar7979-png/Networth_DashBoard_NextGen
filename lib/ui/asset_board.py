"""Investor intelligence board. Every figure comes from the tape or the book row."""
from __future__ import annotations

import html
import pandas as pd

# Shared Investor Intelligence styles (stocks + MF)
NI_CSS = """
<style>
.ni { color:#e8edf2; }
.ni h2 { font-size:1.45rem; margin:0; letter-spacing:-0.03em; }
.ni-sub { color:#93a0ad; font-size:0.85rem; margin:0.2rem 0 0.8rem; }
.ni-sec { margin:1.1rem 0 0.45rem; font-size:0.72rem; letter-spacing:0.08em; color:#8b95a1; text-transform:uppercase; }
.ni-tag { letter-spacing:0.04em; color:#6b9eff; font-size:0.68rem; margin-left:0.4rem; text-transform:none; }
.ni-metrics { display:grid; grid-template-columns:repeat(auto-fit,minmax(110px,1fr)); gap:0.55rem; margin:0.3rem 0 0.6rem; }
.ni-metric { background:#141a22; border:1px solid #243041; border-radius:10px; padding:0.65rem 0.75rem; }
.ni-k { color:#8b95a1; font-size:0.7rem; display:block; margin-bottom:0.2rem; letter-spacing:0.04em; }
.ni-v { font-size:1.05rem; font-weight:600; color:#e8edf2; }
.ni-verdict { border-radius:10px; padding:0.85rem 1rem; margin:0.35rem 0 0.7rem; line-height:1.45; }
.ni-green { background:#10261a; border:1px solid #1e4a32; }
.ni-amber { background:#2a2412; border:1px solid #5a4a1a; }
.ni-red { background:#2a1416; border:1px solid #5a2228; }
.ni-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:0.55rem; }
@media (max-width:900px){ .ni-grid { grid-template-columns:repeat(2,minmax(0,1fr)); } }
.ni-box { border-radius:10px; padding:0.7rem; min-height:5.8rem; border:1px solid transparent; }
.ni-g { background:#10261a; border-color:#1e4a32; } .ni-r { background:#2a1416; border-color:#5a2228; }
.ni-w { background:#2a2412; border-color:#5a4a1a; } .ni-d { background:#141c2a; border-color:#2a3a55; }
.ni-li { margin:0.22rem 0; font-size:0.84rem; line-height:1.35; }
.ni-empty { color:#8b95a1; font-size:0.84rem; }
.ni-ai { background:#121820; border:1px solid #243041; border-radius:12px; padding:0.9rem 1rem; margin:0.3rem 0 0.6rem; }
.ni-ai-overall { font-size:0.95rem; line-height:1.5; margin-bottom:0.7rem; color:#d5dde6; }
.ni-ai-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:0.5rem; }
.ni-ai-card { background:#0e141c; border:1px solid #243041; border-radius:8px; padding:0.55rem 0.7rem; }
.ni-ai-title { font-size:0.72rem; letter-spacing:0.05em; color:#6b9eff; margin-bottom:0.25rem; text-transform:uppercase; }
.ni-ai-body { font-size:0.86rem; line-height:1.4; color:#c8d0d8; }
.ni-ai-foot { margin-top:0.65rem; font-size:0.72rem; color:#8b95a1; }
</style>
"""


def _num(value):
    try:
        n = float(str(value).replace("%", "").replace(",", "").replace("₹", ""))
    except (TypeError, ValueError):
        return None
    if n != n:
        return None
    return n


def _row(tape, label):
    for section in ("fundamentals", "technicals"):
        for row in ((tape or {}).get(section) or {}).get("rows") or []:
            if str(row.get("label") or "") == label:
                return row.get("value")
    return None


def _fmt(value, kind="num"):
    n = _num(value)
    if n is None:
        return "—"
    if kind == "px":
        return f"₹{n:,.2f}"
    if kind == "pct":
        return f"{n:.2f}%"
    if kind == "inr":
        return f"₹{n:,.0f}"
    if kind == "cr":
        return f"{n:,.2f}"
    return f"{n:,.2f}"


def _param(pack, name):
    for item in pack.parameters or []:
        if str(item.get("Parameter") or "") == name:
            return item.get("Value")
    return None


def _weight(pack):
    for item in pack.parameters or []:
        if item.get("Parameter") == "Weight of family assets":
            return item.get("Value")
    return None


def _verdict(pack, tape):
    """Band from deterministic pack flags only. No PE/sector ratios computed here."""
    if pack.red:
        return "RED", "Rule band: elevated flags on loaded inputs. Not a sell."
    if pack.watch:
        return "AMBER", "Rule band: watch flags on loaded inputs. Not an order."
    return "GREEN", "Rule band: no elevated input. Not a buy."


def _lines(flags):
    if not flags:
        return "<div class='ni-empty'>None on verified inputs.</div>"
    return "".join(
        "<div class='ni-li'><b>%s.</b> %s</div>" % (html.escape(f.label), html.escape(f.text))
        for f in flags[:5]
    )


def _metric_cards(items):
    cells = []
    for label, value in items:
        cells.append(
            "<div class='ni-metric'><span class='ni-k'>%s</span><span class='ni-v'>%s</span></div>"
            % (html.escape(label), value)
        )
    return "<div class='ni-metrics'>" + "".join(cells) + "</div>"


def _reading(pack, tape, rec):
    """Restate verified source rows only. Never compute premiums or peer spreads."""
    tone, line = _verdict(pack, tape)
    weight = _fmt(_weight(pack), "pct")
    pe = _fmt(_row(tape, "Trailing P/E"))
    sector = _fmt(_row(tape, "Trailing P/E sector"))
    pb = _fmt(_row(tape, "Price / Book"))
    bits = [
        "%s · weight %s of published family assets." % (pack.symbol or pack.name, weight),
        "Trailing P/E %s (source)." % pe,
        "Sector P/E %s (source)." % sector,
        "P/B %s (source)." % pb,
    ]
    profit = next(
        (r for r in (tape.get("statements") or []) if "operating profit" in str(r.get("Line") or "").lower()),
        None,
    )
    if profit:
        bits.append(
            "Latest %s %s %s (%s) (source)."
            % (profit.get("Line"), profit.get("Latest"), profit.get("Unit") or "", profit.get("Period") or "")
        )
    if not tape.get("news"):
        bits.append("No instrument news on this tape.")
    completeness = str(tape.get("completeness") or "").lower()
    if completeness == "partial":
        bits.append("Tape partial — missing sections are not zero.")
    bits.append(line)
    return tone, " ".join(bits)


def _ai_block(ai_assessment):
    if ai_assessment is None:
        return ""
    overall = str(getattr(ai_assessment, "overall_assessment", "") or "").strip()
    findings = list(getattr(ai_assessment, "findings", None) or [])[:8]
    if not overall and not findings:
        return ""
    parts = ["<div class='ni-sec'>DOSSIER READING <span class='ni-tag'>AI · evidence-only</span></div>"]
    parts.append("<div class='ni-ai'>")
    if overall:
        parts.append("<div class='ni-ai-overall'>%s</div>" % html.escape(overall))
    if findings:
        parts.append("<div class='ni-ai-grid'>")
        labels = (
            "Position", "Fundamentals", "Events", "Sentiment", "Uncertainty",
            "Bottom line", "Valuation", "Ownership", "Technical", "Risk",
        )
        for i, f in enumerate(findings):
            text = str(getattr(f, "text", f) or "").strip()
            if not text:
                continue
            title, body = "", text
            low = text.lower()
            for lab in labels:
                if low.startswith(lab.lower()):
                    title = lab
                    rest = text[len(lab):].lstrip(" :.-")
                    body = rest or text
                    break
            if not title:
                if ". " in text[:90]:
                    title, body = text.split(". ", 1)
                elif ": " in text[:70]:
                    title, body = text.split(": ", 1)
                else:
                    title = labels[min(i, len(labels) - 1)]
                    body = text
            if any(x in body.lower() for x in ("load full upstox", "load the upstox", "click load")):
                continue
            parts.append(
                "<div class='ni-ai-card'><div class='ni-ai-title'>%s</div><div class='ni-ai-body'>%s</div></div>"
                % (html.escape(title[:48]), html.escape(body))
            )
        parts.append("</div>")
    parts.append("<div class='ni-ai-foot'>Decision-support only. Not an order. Cite only verified tape rows.</div>")
    parts.append("</div>")
    return "".join(parts)


def render_ai_assessment(st, ai_assessment):
    """Shared AI dossier card grid — stocks and MF use the same look."""
    html_block = _ai_block(ai_assessment)
    if not html_block:
        return False
    st.markdown(NI_CSS, unsafe_allow_html=True)
    st.markdown(html_block, unsafe_allow_html=True)
    return True


def _mf_reading(pack, rec):
    """Restate verified Command Center / holdings-cache figures only."""
    tone, line = _verdict(pack, None)
    weight = _fmt(_weight(pack), "pct")
    y1 = _param(pack, "1Y %")
    y3 = _param(pack, "3Y %")
    y5 = _param(pack, "5Y %")
    klass = _param(pack, "Class") or _param(pack, "Category") or "—"
    bits = [
        "%s · weight %s of published family assets." % (pack.name or pack.symbol or "Scheme", weight),
        "Class %s (source)." % klass,
    ]
    if y1 is not None:
        bits.append("1Y %s%% (source, trailing not XIRR)." % y1)
    if y3 is not None:
        bits.append("3Y %s%% (source)." % y3)
    if y5 is not None:
        bits.append("5Y %s%% (source)." % y5)
    n_lt = len(pack.lookthrough or [])
    if n_lt:
        bits.append("%d disclosed holdings in cache (source)." % n_lt)
    else:
        bits.append("No look-through holdings on cache for this scheme.")
    bits.append(line)
    return tone, " ".join(bits)


def render_mf_board(st, pack, rec, ai_assessment=None):
    """MF Investor Intelligence — same visual language as the stock board."""
    rec = rec or {}
    tone, reading = _mf_reading(pack, rec)
    tone_cls = {"GREEN": "ni-green", "AMBER": "ni-amber", "RED": "ni-red"}[tone]

    st.markdown(NI_CSS, unsafe_allow_html=True)

    st.markdown(
        "<div class='ni'><h2>%s — INVESTOR INTELLIGENCE</h2>"
        "<div class='ni-sub'>%s · ISIN %s · MF · Command Center + holdings cache</div></div>"
        % (
            html.escape(pack.name or pack.symbol or "Fund"),
            html.escape(pack.member or "—"),
            html.escape(pack.isin or "—"),
        ),
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ni-sec'>Scheme snapshot</div>", unsafe_allow_html=True)
    st.markdown(
        _metric_cards(
            [
                ("Weight", _fmt(_weight(pack), "pct")),
                ("Current", _fmt(rec.get("Current Value"), "inr")),
                ("Invested", _fmt(rec.get("Invested"), "inr")),
                ("P&L", _fmt(rec.get("P&L"), "inr")),
                ("1Y %", "—" if _param(pack, "1Y %") is None else "%s" % _param(pack, "1Y %")),
                ("3Y %", "—" if _param(pack, "3Y %") is None else "%s" % _param(pack, "3Y %")),
                ("5Y %", "—" if _param(pack, "5Y %") is None else "%s" % _param(pack, "5Y %")),
            ]
        ),
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ni-sec'>Rule band</div>", unsafe_allow_html=True)
    st.markdown(
        "<div class='ni-verdict %s'><b>%s</b><div>%s</div></div>"
        % (tone_cls, tone, html.escape(reading)),
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ni-sec'>Green · Red · Watch · Gaps</div>", unsafe_allow_html=True)
    st.markdown(
        "<div class='ni-grid'>"
        "<div class='ni-box ni-g'><b>Green</b>%s</div>"
        "<div class='ni-box ni-r'><b>Red</b>%s</div>"
        "<div class='ni-box ni-w'><b>Watch</b>%s</div>"
        "<div class='ni-box ni-d'><b>Gaps</b>%s</div></div>"
        % (_lines(pack.green), _lines(pack.red), _lines(pack.watch), _lines(pack.gaps)),
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ni-sec'>Scheme parameters</div>", unsafe_allow_html=True)
    st.markdown(
        _metric_cards(
            [
                ("Class", str(_param(pack, "Class") or _param(pack, "Category") or "—")),
                ("Category", str(_param(pack, "Category") or "—")),
                ("vs Nifty 1Y", "—" if _param(pack, "vs Nifty50 1Y") is None else str(_param(pack, "vs Nifty50 1Y"))),
                ("vs Nifty 3Y", "—" if _param(pack, "vs Nifty50 3Y") is None else str(_param(pack, "vs Nifty50 3Y"))),
                ("vs Nifty 5Y", "—" if _param(pack, "vs Nifty50 5Y") is None else str(_param(pack, "vs Nifty50 5Y"))),
                ("AMC", str(_param(pack, "AMC") or _param(pack, "Fund House") or "—")),
            ]
        ),
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ni-sec'>Look-through holdings</div>", unsafe_allow_html=True)
    if pack.lookthrough:
        st.dataframe(pd.DataFrame(pack.lookthrough), hide_index=True, use_container_width=True)
    else:
        st.caption("No disclosed holdings in the MF holdings cache for this scheme.")

    st.markdown("<div class='ni-sec'>Portfolio context</div>", unsafe_allow_html=True)
    st.markdown(
        _metric_cards(
            [
                ("Weight", _fmt(_weight(pack), "pct")),
                ("Current", _fmt(rec.get("Current Value"), "inr")),
                ("Invested", _fmt(rec.get("Invested"), "inr")),
                ("P&L", _fmt(rec.get("P&L"), "inr")),
            ]
        ),
        unsafe_allow_html=True,
    )

    if pack.freshness:
        st.caption("Freshness: " + " · ".join(str(x) for x in pack.freshness[:6]))

    st.markdown("<div class='ni-sec'>News & developments</div>", unsafe_allow_html=True)
    dev_rows = [r for r in (pack.developments or []) if isinstance(r, dict) and any(r.values())]
    if dev_rows:
        st.dataframe(pd.DataFrame(dev_rows), hide_index=True, use_container_width=True)
    else:
        st.caption("No portfolio-mapped external developments for this scheme.")

    if ai_assessment is not None:
        st.markdown(_ai_block(ai_assessment), unsafe_allow_html=True)
    else:
        st.caption("Optional AI dossier reading: use the button below. Rule band above is the deterministic summary.")


def render_stock_board(st, pack, tape, rec, ai_assessment=None):
    tape = tape or {}
    rec = rec or {}
    tone, reading = _reading(pack, tape, rec)
    tone_cls = {"GREEN": "ni-green", "AMBER": "ni-amber", "RED": "ni-red"}[tone]
    pe = _row(tape, "Trailing P/E")
    sector = _row(tape, "Trailing P/E sector")
    completeness = str(tape.get("completeness") or "unknown").upper()
    loaded = tape.get("sections_loaded") or []
    missing = tape.get("sections_missing") or []

    st.markdown(NI_CSS, unsafe_allow_html=True)

    st.markdown(
        "<div class='ni'><h2>%s — INVESTOR INTELLIGENCE</h2>"
        "<div class='ni-sub'>%s · %s · %s · load %s</div></div>"
        % (
            html.escape(pack.symbol or pack.name or "Stock"),
            html.escape(pack.member or "—"),
            html.escape(pack.symbol or "NSE"),
            html.escape(str(tape.get("source") or "Tape")),
            html.escape(completeness),
        ),
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ni-sec'>Price / valuation snapshot</div>", unsafe_allow_html=True)
    st.markdown(
        _metric_cards(
            [
                ("Last", _fmt(_row(tape, "Last price"), "px")),
                ("Trailing P/E", _fmt(pe)),
                ("Sector P/E", _fmt(sector)),
                ("P/B", _fmt(_row(tape, "Price / Book"))),
                ("P/B sector", _fmt(_row(tape, "Price / Book sector"))),
                ("Portfolio weight", _fmt(_weight(pack), "pct")),
            ]
        ),
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ni-sec'>Rule band</div>", unsafe_allow_html=True)
    st.markdown(
        "<div class='ni-verdict %s'><b>%s</b><div>%s</div></div>"
        % (tone_cls, tone, html.escape(reading)),
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ni-sec'>Green · Red · Watch · Gaps</div>", unsafe_allow_html=True)
    st.markdown(
        "<div class='ni-grid'>"
        "<div class='ni-box ni-g'><b>Green</b>%s</div>"
        "<div class='ni-box ni-r'><b>Red</b>%s</div>"
        "<div class='ni-box ni-w'><b>Watch</b>%s</div>"
        "<div class='ni-box ni-d'><b>Gaps</b>%s</div></div>"
        % (_lines(pack.green), _lines(pack.red), _lines(pack.watch), _lines(pack.gaps)),
        unsafe_allow_html=True,
    )

    if tape.get("error") and completeness == "PARTIAL":
        st.caption(str(tape["error"]))
    elif missing:
        st.caption("Loaded: %s · Missing: %s (missing is not zero)." % (
            ", ".join(loaded) or "none",
            ", ".join(missing),
        ))

    st.markdown("<div class='ni-sec'>Quality ratios</div>", unsafe_allow_html=True)
    st.markdown(
        _metric_cards(
            [
                ("ROE", _fmt(_row(tape, "ROE"), "pct")),
                ("ROCE", _fmt(_row(tape, "ROCE"), "pct")),
                ("ROA", _fmt(_row(tape, "ROA"), "pct")),
                ("EV / EBITDA", _fmt(_row(tape, "EV / EBITDA"))),
                ("Debt / Equity", _fmt(_row(tape, "Debt / Equity"))),
                ("Dividend yield", _fmt(_row(tape, "Dividend Yield"), "pct")),
            ]
        ),
        unsafe_allow_html=True,
    )

    st.markdown("<div class='ni-sec'>Financial statements</div>", unsafe_allow_html=True)
    if tape.get("statements"):
        st.dataframe(pd.DataFrame(tape["statements"]), hide_index=True, use_container_width=True)
    else:
        st.caption("No statement rows returned on this tape.")

    st.markdown("<div class='ni-sec'>Technical health</div>", unsafe_allow_html=True)
    st.markdown(
        _metric_cards(
            [
                ("SMA 20", _fmt(_row(tape, "SMA 20"), "px")),
                ("SMA 50", _fmt(_row(tape, "SMA 50"), "px")),
                ("SMA 200", _fmt(_row(tape, "SMA 200"), "px")),
                ("RSI-14", _fmt(_row(tape, "RSI-14"))),
                ("52w low", _fmt(_row(tape, "52-week low"), "px")),
                ("52w high", _fmt(_row(tape, "52-week high"), "px")),
            ]
        ),
        unsafe_allow_html=True,
    )
    if tape.get("history"):
        st.line_chart(pd.DataFrame({"Close": tape["history"]}))

    left, right = st.columns(2)
    with left:
        st.markdown("<div class='ni-sec'>Ownership</div>", unsafe_allow_html=True)
        if tape.get("shareholding"):
            st.dataframe(pd.DataFrame(tape["shareholding"]), hide_index=True, use_container_width=True)
        else:
            st.caption("No shareholding rows returned.")
    with right:
        st.markdown("<div class='ni-sec'>Corporate actions</div>", unsafe_allow_html=True)
        if tape.get("actions"):
            st.dataframe(pd.DataFrame(tape["actions"]), hide_index=True, use_container_width=True)
        else:
            st.caption("No corporate action on this Upstox pull (historical dividends may exist off-tape).")

    st.markdown("<div class='ni-sec'>Portfolio context</div>", unsafe_allow_html=True)
    st.markdown(
        _metric_cards(
            [
                ("Weight", _fmt(_weight(pack), "pct")),
                ("Current", _fmt(rec.get("Current Value"), "inr")),
                ("Invested", _fmt(rec.get("Invested"), "inr")),
                ("P&L", _fmt(rec.get("P&L"), "inr")),
            ]
        ),
        unsafe_allow_html=True,
    )
    if pack.family_overlap:
        st.dataframe(pd.DataFrame(pack.family_overlap), hide_index=True, use_container_width=True)
    else:
        st.caption("No family fund in the holdings cache discloses this ISIN.")

    st.markdown("<div class='ni-sec'>News & developments</div>", unsafe_allow_html=True)
    news_rows = [r for r in (tape.get("news") or []) if isinstance(r, dict) and any(r.values())]
    dev_rows = [r for r in (pack.developments or []) if isinstance(r, dict) and any(r.values())]
    if news_rows:
        st.dataframe(pd.DataFrame(news_rows), hide_index=True, use_container_width=True)
    if dev_rows:
        st.dataframe(pd.DataFrame(dev_rows), hide_index=True, use_container_width=True)
    if not news_rows and not dev_rows:
        st.caption("No instrument news or mapped developments on this tape.")

    if ai_assessment is not None:
        st.markdown(_ai_block(ai_assessment), unsafe_allow_html=True)
    else:
        st.caption("Optional AI dossier reading: use the button below. Rule band above is the deterministic summary.")
