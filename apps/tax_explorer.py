"""Interactive RSU sale tax explorer.

    .venv/bin/streamlit run apps/tax_explorer.py
"""

import sys
from datetime import date
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nestegg.disclaimer import FINANCIAL_DISCLAIMER  # noqa: E402
from nestegg.paths import profiles_dir  # noqa: E402
from nestegg.tax import SalePlan, estimate, load_profile, sweep  # noqa: E402
from nestegg.tax.lots import LOT_METHODS  # noqa: E402

st.set_page_config(page_title="RSU Sale Tax Explorer", layout="wide")
st.title("RSU sale tax explorer")
st.caption(FINANCIAL_DISCLAIMER)

paths = sorted(profiles_dir().glob("*.toml"))
if not paths:
    st.info(f"Add a tax profile TOML to {profiles_dir()} to start.")
    st.stop()
choice = st.sidebar.selectbox("Profile", paths, format_func=lambda p: p.name)
prof = load_profile(choice)
held = prof.shares_held

price = st.sidebar.number_input(
    "Sale price / share", min_value=0.0,
    value=float(prof.default_sale_price) if prof.default_sale_price is not None else None, step=1.0,
)
if price is None:
    st.info("Enter a sale price in the sidebar to calculate the estimate.")
    st.stop()
when = st.sidebar.date_input("Sale date", value=prof.default_sale_date or date.today())
method = st.sidebar.selectbox(
    "Lot selection", list(LOT_METHODS), index=list(LOT_METHODS).index(prof.default_lot_method),
    format_func=lambda m: f"{m.upper()} - {LOT_METHODS[m]}",
)
shares = st.slider("Shares to sell", 0.0, float(held), 0.0, step=1.0)

base = estimate(prof)
scen = estimate(prof, SalePlan(shares, price, when, method))
gain = (scen.sale.short_term_gain + scen.sale.long_term_gain) if scen.sale else 0.0
extra = scen.total_income_tax - base.total_income_tax
proceeds = scen.sale.proceeds if scen.sale else 0.0

c = st.columns(5)
c[0].metric("Proceeds", f"${proceeds:,.0f}")
c[1].metric("Gain vs. basis", f"${gain:,.0f}")
c[2].metric("Extra tax from sale", f"${extra:,.0f}")
c[3].metric("Net cash", f"${proceeds - extra:,.0f}")
c[4].metric("Total income tax", f"${scen.total_income_tax:,.0f}", f"{extra:+,.0f}", delta_color="inverse")

st.subheader("Extra tax vs. shares sold")
step = max(1.0, round(held / 40))
counts = [min(held, i * step) for i in range(int(held // step) + 2)]
rows = sweep(prof, sorted(set(counts)), price, when, method)
st.line_chart(
    {"Shares sold": [r.shares for r in rows], "Extra tax ($)": [round(r.incremental_tax) for r in rows]},
    x="Shares sold", y="Extra tax ($)",
)

left, right = st.columns(2)
with left:
    st.subheader("Federal")
    f0, f1 = base.federal, scen.federal
    st.table({
        "": ["AGI", "Taxable income", "Regular tax", "AMTI", "AMT exemption", "Tentative min. tax", "AMT", "NIIT", "Add'l Medicare", "Total", "Balance due"],
        "No sale": [f"${v:,.0f}" for v in (f0.agi, f0.taxable_income, f0.regular_tax, f0.amti, f0.amt_exemption, f0.tentative_minimum_tax, f0.amt, f0.niit, f0.additional_medicare_tax, f0.income_tax, base.federal_balance_due)],
        "With sale": [f"${v:,.0f}" for v in (f1.agi, f1.taxable_income, f1.regular_tax, f1.amti, f1.amt_exemption, f1.tentative_minimum_tax, f1.amt, f1.niit, f1.additional_medicare_tax, f1.income_tax, scen.federal_balance_due)],
    })
with right:
    st.subheader("California")
    c0, c1 = base.california, scen.california
    st.table({
        "": ["CA AGI", "Taxable income", "Regular tax", "Exemption credits", "AMTI", "AMT exemption", "Tentative min. tax", "AMT", "Behavioral Health", "Total", "Balance due"],
        "No sale": [f"${v:,.0f}" for v in (c0.agi, c0.taxable_income, c0.regular_tax, c0.exemption_credits, c0.amti, c0.amt_exemption, c0.tentative_minimum_tax, c0.amt, c0.behavioral_health_tax, c0.income_tax, base.ca_balance_due)],
        "With sale": [f"${v:,.0f}" for v in (c1.agi, c1.taxable_income, c1.regular_tax, c1.exemption_credits, c1.amti, c1.amt_exemption, c1.tentative_minimum_tax, c1.amt, c1.behavioral_health_tax, c1.income_tax, scen.ca_balance_due)],
    })

if scen.sale:
    st.subheader("Lots sold")
    st.table([
        {"acquired": str(s.lot.acquired), "shares": s.shares, "basis/sh": f"${s.lot.basis_per_share:,.2f}",
         "gain": f"${s.gain:,.0f}", "term": "long" if s.long_term else "short"}
        for s in scen.sale.sales
    ])

st.caption("Planning estimate only. See docs/tax/amt-and-rsus.md for sources and what is not modeled.")
