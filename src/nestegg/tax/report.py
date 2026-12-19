"""Plain-text renderings of tax estimates (used by the CLI)."""

from nestegg.core.fmt import money, pct, table
from nestegg.disclaimer import FINANCIAL_DISCLAIMER
from nestegg.tax.engine import SweepRow, TaxEstimate


def breakdown(base: TaxEstimate, scen: TaxEstimate | None = None) -> str:
    cols = [base] + ([scen] if scen else [])
    headers = ["", "No sale"] + (["With sale", "Change"] if scen else [])

    def row(label, f):
        vals = [f(c) for c in cols]
        cells = [money(v) for v in vals]
        if scen:
            cells.append(money(vals[1] - vals[0]))
        return [label, *cells]

    rows = [
        row("Federal AGI", lambda e: e.federal.agi),
        row("  short-term gain (net)", lambda e: e.federal.capital.short_term),
        row("  long-term gain (net)", lambda e: e.federal.capital.long_term),
        row("Federal deduction", lambda e: e.federal.deduction),
        row("Federal taxable income", lambda e: e.federal.taxable_income),
        row("Regular tax", lambda e: e.federal.regular_tax),
        row("AMTI", lambda e: e.federal.amti),
        row("AMT exemption", lambda e: e.federal.amt_exemption),
        row("Tentative minimum tax", lambda e: e.federal.tentative_minimum_tax),
        row("Federal AMT", lambda e: e.federal.amt),
        row("NIIT (3.8%)", lambda e: e.federal.niit),
        row("Additional Medicare (0.9%)", lambda e: e.federal.additional_medicare_tax),
        row("FEDERAL INCOME TAX", lambda e: e.federal.income_tax),
        row("CA taxable income", lambda e: e.california.taxable_income),
        row("CA regular tax", lambda e: e.california.regular_tax),
        row("CA exemption credits", lambda e: -e.california.exemption_credits),
        row("CA tentative minimum tax", lambda e: e.california.tentative_minimum_tax),
        row("CA AMT", lambda e: e.california.amt),
        row("CA Behavioral Health (1%)", lambda e: e.california.behavioral_health_tax),
        row("CALIFORNIA INCOME TAX", lambda e: e.california.income_tax),
        row("TOTAL INCOME TAX", lambda e: e.total_income_tax),
        row("Federal balance due", lambda e: e.federal_balance_due),
        row("CA balance due", lambda e: e.ca_balance_due),
    ]
    out = table(headers, rows)
    last = cols[-1]
    out += (
        f"\n\nMarginal rates: federal ordinary {pct(last.federal.marginal_ordinary_rate)}, "
        f"CA {pct(last.california.marginal_rate)}. Deduction: federal {last.federal.deduction_method}, "
        f"CA {last.california.deduction_method}."
    )
    out += (
        f"\nPayroll (not affected by a sale): SS {money(last.fica['social_security'])}, "
        f"Medicare {money(last.fica['medicare'])}, CA SDI {money(last.california.sdi)}."
    )
    if scen and scen.sale:
        out += "\n\nLots sold:\n" + table(
            ["acquired", "shares", "basis/sh", "gain", "term"],
            [
                [
                    str(s.lot.acquired),
                    f"{s.shares:g}",
                    f"{s.lot.basis_per_share:,.2f}",
                    money(s.gain),
                    "LT" if s.long_term else "ST",
                ]
                for s in scen.sale.sales
            ],
        )
    return out + "\n\n" + FINANCIAL_DISCLAIMER


def sweep_table(rows: list[SweepRow]) -> str:
    out = []
    for r in rows:
        rate = r.incremental_tax / r.gain if r.gain > 0 else 0.0
        out.append(
            [
                f"{r.shares:g}",
                money(r.proceeds),
                money(r.gain),
                money(r.incremental_federal),
                money(r.incremental_ca),
                money(r.estimate.federal.amt),
                money(r.estimate.california.amt),
                money(r.incremental_tax),
                pct(rate) if r.gain > 0 else "-",
                money(r.net_proceeds),
            ]
        )
    return (
        table(
            [
                "shares",
                "proceeds",
                "gain",
                "+fed tax",
                "+CA tax",
                "fed AMT",
                "CA AMT",
                "+total tax",
                "tax/gain",
                "net cash",
            ],
            out,
        )
        + "\n\n"
        + FINANCIAL_DISCLAIMER
    )
