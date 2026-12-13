# NestEgg

*Net-worth Estimates, Simulations, Taxes, Equity, Growth & Gains*

Personal finance models in plain Python, with a private **interactive HTML dashboard**
for net worth, asset tax categories, liabilities, and loan repayment timelines.
The tax module estimates **federal and California income tax, including AMT**, for
a W-2 employee with RSUs.

## Setup
```sh
python3 -m venv .venv
.venv/bin/pip install -e ".[dev,app]"
cp profiles/example_2026.toml profiles/me_2026.toml   # git-ignored; put your real numbers here
```

The example profile documents the inputs. Tax profiles require `tax_year` and
`filing_status`; omitted optional income, deduction, and payment fields use the
`Profile` defaults. Profile construction rejects unknown fields in those sections.
Missing parameter files and malformed TOML raise their normal Python errors;
loaders do not substitute a different year or repair the source.

## Use
```sh
# Full breakdown for one sale, compared with not selling
.venv/bin/nestegg tax summary --profile profiles/me_2026.toml --sell 150 --price 172.50

# Table of extra tax and net cash in 25-share steps
.venv/bin/nestegg tax sweep --profile profiles/me_2026.toml --step 25 --method hifo

# Interactive: drag a slider for shares, change price, date, and lot method
.venv/bin/streamlit run apps/tax_explorer.py

.venv/bin/pytest
```
For an explanation of the tax rules and the sources behind them, see
[docs/tax/amt-and-rsus.md](docs/tax/amt-and-rsus.md).

Sale prices use the explicit CLI argument when supplied, including `$0`; otherwise
they use `[sale].price` from the profile. The CLI requires one of those inputs.
The explorer leaves the price input empty when the profile omits it and waits for
you to enter a value before calculating.

## Financial dashboard

```sh
# Generate one standalone HTML file; open it directly in Safari or another browser.
.venv/bin/nestegg dashboard --snapshot profiles/dashboard_snapshot.json --output profiles/dashboard.html
```

The report includes interactive net-worth history, asset and liability doughnut
charts, and loan balance charts joining solid recorded history to dashed payoff projections. It supports
light/dark themes, editable asset classifications, mobile layouts, printing, and
data export. It needs no web server, CDN, browser package, or internet connection
to view. All personal snapshots and generated reports remain git-ignored.

Monarch is the maintained source; the local snapshot is refreshed through its MCP
connection. Missing provider data and uncertain tax classifications remain explicit.
See [dashboard data and refresh instructions](docs/dashboard.md).

## Architecture
```
src/nestegg/
  core/            shared primitives: FilingStatus, BracketSchedule, formatting
  tax/
    data/          <jurisdiction>_<year>.toml: every rate/threshold, each with its .gov source
    params.py      loads the TOML files (a new tax year means new TOML files, not new code)
    profile.py     your inputs (wages, RSU vests, lots, deductions, withholding)
    lots.py        lots, holding period, FIFO/LIFO/HIFO/LOFO lot selection
    income.py      shared income aggregation and capital-gain netting
    federal.py     regular tax, Form 6251 AMT, NIIT, Additional Medicare Tax
    california.py  Form 540 tax, exemption credits, BHST, Schedule P AMT
    engine.py      estimate(profile, sale) and sweep(...); the API the CLI and app use
    report.py      text rendering
  cli.py           `nestegg <group> <command>`: each feature area adds a subcommand group
  dashboard/       Monarch normalization, repayment projections, standalone HTML renderer
apps/              UIs (Streamlit) on top of the library; no tax logic lives here
profiles/          your data (only the example is tracked by git)
docs/              research notes, one folder per domain
```
Design rules:
- Calculations are pure functions of inputs plus parameters.
- Parameters are data files with citations.
- UIs only call the engine.
- The core has no dependencies beyond the standard library.

## Roadmap: where future features go
| Feature | Package | Notes |
|---|---|---|
| Loans: payoff date, total interest, extra-payment scenarios | `nestegg/loans/` | amortization schedule as a pure function; `nestegg loan ...` subcommand |
| Account-value trend extrapolated to retirement vs. S&P 500 | `nestegg/invest/` | fit growth from your history; benchmark series in `data/`; chart in `apps/` |
| Retirement Monte Carlo (sequence of returns, spending, longevity) | `nestegg/retire/` | add `numpy`; can reuse `nestegg.tax` to model withdrawals after tax |
| More tax years | `nestegg/tax/data/*_2027.toml` | data only |
