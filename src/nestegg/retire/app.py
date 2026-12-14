"""Local Streamlit adapter. Financial calculations belong to the retire package."""

import hashlib
import json
from dataclasses import MISSING, fields
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from nestegg.retire.analysis import analyze
from nestegg.retire.inputs import import_portfolio, stale_splits
from nestegg.retire.report import render_report
from nestegg.retire.scenario import Expense, Scenario, scenario_from_dict


def main():
    st.set_page_config(
        page_title="NestEgg · Retirement",
        page_icon="◒",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(
        """<style>
    .stApp{background:#181818;color:#e8e8e8}section[data-testid=stSidebar]{background:#222}
    [data-testid=stHeader]{background:#181818}h1{font-size:2rem!important;letter-spacing:-.05rem}
    .block-container{padding-top:2rem}div[data-testid=stForm]{border-color:#383838}
    </style>""",
        unsafe_allow_html=True,
    )
    st.title("Retirement projections")
    st.caption("Monarch balances · Local calculations · Exportable HTML")
    snapshot_path = Path("profiles/dashboard_snapshot.json")
    config_path = Path("profiles/dashboard_config.json")
    with st.sidebar.expander("Data sources", expanded=not snapshot_path.exists()):
        uploaded = st.file_uploader(
            "Monarch snapshot",
            type="json",
            help="The same accounts/history snapshot used by the dashboard.",
        )
        uploaded_config = st.file_uploader(
            "Classification settings",
            type="json",
            help="Optional dashboard configuration; contains classifications, not balances.",
        )
        uploaded_profile = st.file_uploader("Saved scenario", type="json")
    if uploaded is None and not snapshot_path.exists():
        st.info(
            "Load a Monarch dashboard snapshot to start. Balances stay in that data source."
        )
        return
    try:
        snapshot_bytes = (
            uploaded.getvalue() if uploaded is not None else snapshot_path.read_bytes()
        )
        snapshot = json.loads(snapshot_bytes)
        config = (
            json.loads(uploaded_config.getvalue())
            if uploaded_config is not None
            else (
                json.loads(config_path.read_bytes())
                if uploaded is None and config_path.exists()
                else {}
            )
        )
        defaults = {
            f.name: f.default for f in fields(Scenario) if f.default is not MISSING
        }
        defaults["salary"] = None
        if uploaded_profile is not None:
            defaults.update(
                scenario_from_dict(json.loads(uploaded_profile.getvalue())).to_dict()
            )
        stale = stale_splits(snapshot)
    except (ValueError, KeyError, TypeError) as exc:
        st.error(f"Invalid source data: {exc}")
        return
    with st.sidebar:
        st.caption(
            f"Monarch snapshot: {snapshot['as_of']}. Load a refreshed snapshot under Data sources."
        )
        st.header("Plan")
        with st.form("retirement-plan"):
            current_age = st.number_input(
                "Current age",
                min_value=18,
                max_value=79,
                value=defaults["current_age"],
                step=1,
            )
            retirement_age = st.number_input(
                "Retirement age",
                min_value=60,
                max_value=80,
                value=defaults["retirement_age"],
                step=1,
            )
            horizon = st.selectbox(
                "Longevity horizon",
                sorted({90, 95, 100, defaults["horizon"]}),
                index=sorted({90, 95, 100, defaults["horizon"]}).index(
                    defaults["horizon"]
                ),
            )
            salary = st.number_input(
                "Match-eligible gross salary",
                min_value=0.0,
                value=float(defaults["salary"])
                if defaults["salary"] is not None
                else None,
                step=5000.0,
                placeholder="Required",
                help="Needed for the 3% employer match. Net deposits do not establish gross salary.",
            )
            spending = st.number_input(
                "Annual retirement spending",
                min_value=1.0,
                value=float(defaults["annual_spending"]),
                step=10000.0,
                help="Today's dollars, after income tax, including ordinary healthcare.",
            )
            monthly = st.number_input(
                "Monthly taxable investments",
                min_value=0.0,
                value=float(defaults["monthly_taxable"]),
                step=500.0,
            )
            spending_policy = st.selectbox(
                "Spending policy",
                ["flexible", "fixed"],
                index=["flexible", "fixed"].index(defaults["spending_policy"]),
            )
            st.selectbox(
                "Retirement state",
                ["California"],
                help="More states will be added when their rules are implemented.",
            )
            st.selectbox("Filing status", ["Single"])
            with st.expander("Contributions"):
                match = st.number_input(
                    "Employer match (%)",
                    min_value=0.0,
                    max_value=100.0,
                    value=100 * defaults["employer_match"],
                    step=0.5,
                )
                hsa_eligible = st.checkbox(
                    "HSA eligible while working", value=defaults["hsa_eligible"]
                )
                employer_hsa = st.number_input(
                    "Annual employer HSA contribution",
                    min_value=0.0,
                    value=float(defaults["employer_hsa"]),
                    step=100.0,
                )
                st.caption(
                    "Maximum eligible 401(k) and individual HSA contributions. Traditional 401(k), except mandatory Roth catch-up. HSA contributions stop at 65."
                )
            with st.expander("Tax assumptions"):
                unknown = st.selectbox(
                    "Unresolved retirement balances",
                    ["traditional", "roth"],
                    index=["traditional", "roth"].index(defaults["unknown_tax"]),
                )
                basis = st.slider(
                    "Starting taxable cost basis (% of value)",
                    0,
                    100,
                    int(100 * defaults["taxable_basis_fraction"]),
                )
                hsa_basis = st.slider(
                    "Starting CA HSA basis (% of value)",
                    0,
                    100,
                    int(100 * defaults["hsa_ca_basis_fraction"]),
                )
                if stale:
                    st.warning(
                        "Manual tax-source amounts no longer reconcile. Refresh those amounts in Monarch, or explicitly treat these accounts as unresolved below."
                    )
                options = {account_id: name for account_id, name in stale}
                unresolved = st.multiselect(
                    "Stale accounts to treat as unresolved",
                    list(options),
                    default=[
                        i for i in defaults["unresolved_accounts"] if i in options
                    ],
                    format_func=options.__getitem__,
                )
            with st.expander("Spending and healthcare"):
                essential = st.slider(
                    "Essential spending (%)",
                    0,
                    100,
                    int(100 * defaults["essential_fraction"]),
                )
                st.caption(
                    "TODO: replace the provisional 70/30 split with a personal essential/discretionary budget."
                )
                healthcare = st.number_input(
                    "Ordinary healthcare inside annual spending",
                    min_value=0.0,
                    value=float(defaults["healthcare"]),
                    step=1000.0,
                )
                healthcare_growth = st.number_input(
                    "Annual real healthcare growth (%)",
                    min_value=0.0,
                    max_value=10.0,
                    value=100 * defaults["healthcare_real_growth"],
                    step=0.5,
                )
                qualified = st.slider(
                    "HSA-qualified share of ordinary healthcare (%)",
                    0,
                    100,
                    int(100 * defaults["hsa_qualified_fraction"]),
                )
                st.caption(
                    "$7k is an editable planning assumption, informed by KFF's $6,459 Medicare out-of-pocket average in 2023. Retiring before 65 requires appropriate insurance costs. Base healthcare is not added twice."
                )
                benefits = st.number_input(
                    "Annual Social Security estimate",
                    min_value=0.0,
                    value=float(defaults["social_security"]),
                    step=1000.0,
                )
                benefits_age = st.number_input(
                    "Social Security claiming age",
                    min_value=62,
                    max_value=70,
                    value=defaults["social_security_age"],
                    step=1,
                )
            with st.expander("Major expenses"):
                st.caption(
                    "Dated real-dollar expenses; no invented event probabilities. For example, KFF cites ~$130k/year gross private nursing-home costs. Insurance and other offsets need separate adjustment."
                )
                expense_table = pd.DataFrame(
                    defaults["expenses"], columns=["age", "amount", "years", "label"]
                ).astype(
                    {
                        "age": "int64",
                        "amount": "float64",
                        "years": "int64",
                        "label": "string",
                    }
                )
                events = st.data_editor(
                    expense_table,
                    num_rows="dynamic",
                    hide_index=True,
                    column_config={
                        "age": st.column_config.NumberColumn(
                            "Age", min_value=60, max_value=119, step=1, required=True
                        ),
                        "amount": st.column_config.NumberColumn(
                            "Annual cost", min_value=0.0, required=True
                        ),
                        "years": st.column_config.NumberColumn(
                            "Years", min_value=1, max_value=40, step=1, required=True
                        ),
                        "label": st.column_config.TextColumn(
                            "Description", required=True
                        ),
                    },
                )
            with st.expander("Simulation"):
                paths = st.selectbox(
                    "Paths",
                    sorted({1000, 10000, 50000, defaults["paths"]}),
                    index=sorted({1000, 10000, 50000, defaults["paths"]}).index(
                        defaults["paths"]
                    ),
                )
                seed = st.number_input(
                    "Random seed",
                    min_value=0,
                    max_value=2**53 - 1,
                    value=defaults["seed"],
                    step=1,
                )
                block = st.selectbox(
                    "Historical block length",
                    [1, 5, 10],
                    index=[1, 5, 10].index(defaults["block_years"]),
                )
                fee = st.number_input(
                    "Annual investment fee (%)",
                    min_value=0.0,
                    max_value=10.0,
                    value=100 * defaults["annual_fee"],
                    step=0.05,
                )
                dividend = st.number_input(
                    "Equity dividend yield (%)",
                    min_value=0.0,
                    max_value=20.0,
                    value=100 * defaults["equity_dividend_yield"],
                    step=0.5,
                )
                bond_yield = st.number_input(
                    "Bond income yield (%)",
                    min_value=0.0,
                    max_value=20.0,
                    value=100 * defaults["bond_income_yield"],
                    step=0.5,
                )
                compare = st.checkbox(
                    "Run contribution and assumption comparisons", value=True
                )
            submitted = st.form_submit_button(
                "Run projections", type="primary", use_container_width=True
            )
    if submitted:
        if salary is None or salary <= 0:
            st.error(
                "Enter a positive match-eligible gross salary before running your plan."
            )
        else:
            try:
                records = events.to_dict("records")
                expenses = tuple(
                    Expense(
                        age=int(e["age"]),
                        amount=float(e["amount"]),
                        years=int(e["years"]),
                        label=e["label"],
                    )
                    for e in records
                )
                scenario = Scenario(
                    salary=salary,
                    current_age=current_age,
                    retirement_age=retirement_age,
                    horizon=horizon,
                    annual_spending=spending,
                    monthly_taxable=monthly,
                    employer_match=match / 100,
                    employer_hsa=employer_hsa,
                    hsa_eligible=hsa_eligible,
                    essential_fraction=essential / 100,
                    healthcare=healthcare,
                    healthcare_real_growth=healthcare_growth / 100,
                    hsa_qualified_fraction=qualified / 100,
                    social_security=benefits,
                    social_security_age=benefits_age,
                    spending_policy=spending_policy,
                    unknown_tax=unknown,
                    taxable_basis_fraction=basis / 100,
                    hsa_ca_basis_fraction=hsa_basis / 100,
                    unresolved_accounts=tuple(unresolved),
                    expenses=expenses,
                    paths=paths,
                    seed=seed,
                    block_years=block,
                    annual_fee=fee / 100,
                    equity_dividend_yield=dividend / 100,
                    bond_income_yield=bond_yield / 100,
                )
                portfolio = import_portfolio(
                    snapshot, config, scenario.unresolved_accounts
                )
                bar = st.progress(0.0, text="Preparing matched paths")
                result = analyze(
                    portfolio,
                    scenario,
                    progress=lambda n, total, label: bar.progress(
                        n / total, text=label
                    ),
                    comparisons=compare,
                )
                bar.empty()
                st.session_state["retirement_result"] = result
                st.session_state["retirement_source"] = hashlib.sha256(
                    snapshot_bytes + json.dumps(config, sort_keys=True).encode()
                ).hexdigest()
            except (ValueError, KeyError, TypeError) as exc:
                st.error(f"Cannot project this plan: {exc}")
    if "retirement_result" in st.session_state:
        result = st.session_state["retirement_result"]
        source_hash = hashlib.sha256(
            snapshot_bytes + json.dumps(config, sort_keys=True).encode()
        ).hexdigest()
        st.caption(
            "Results show the last completed run. Submit the form to apply changed inputs."
        )
        if source_hash != st.session_state["retirement_source"]:
            st.warning(
                "The source data changed since this run. Rerun before using these results."
            )
        html = render_report(result)
        a, b, c = st.columns(3)
        a.download_button("Export HTML report", html, "retirement.html", "text/html")
        b.download_button(
            "Save scenario",
            json.dumps(result["scenario"], indent=2),
            "retirement_scenario.json",
            "application/json",
        )
        c.download_button(
            "Export result data",
            json.dumps(result, allow_nan=False),
            "retirement_results.json",
            "application/json",
        )
        components.html(html, height=2200, scrolling=True)
    else:
        try:
            if stale:
                st.info(
                    "Resolve the stale manual tax-source records in the sidebar before running."
                )
            else:
                portfolio = import_portfolio(snapshot, config)
                a, b, c = st.columns(3)
                a.metric("Invested assets", f"${portfolio.invested:,.0f}")
                b.metric(
                    "Unresolved tax classification", f"${portfolio.unresolved:,.0f}"
                )
                c.metric("Cash outside portfolio", f"${portfolio.cash_excluded:,.0f}")
        except (ValueError, KeyError, TypeError) as exc:
            st.error(f"Invalid source data: {exc}")
        st.info(
            "Enter gross salary, review the assumptions, and select Run projections."
        )
        st.markdown(
            "**Included:** success by retirement age and spending; fixed versus flexible spending; contribution comparisons; tax classification and basis sensitivity; historical stress sequences.\n\n**Later modes:** solve sustainable spending and earliest retirement age; additional states and filing statuses."
        )


if __name__ == "__main__":
    main()
