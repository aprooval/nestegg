# NestEgg

*Net-worth Estimates, Simulations, Taxes, Equity, Growth & Gains*

Personal finance models in plain Python. This first module estimates **federal and California
income tax, including AMT**, for a W-2 employee with RSUs, and shows how the total changes
with the number of shares you sell.

## Setup
```sh
python3 -m venv .venv
.venv/bin/pip install -e ".[dev,app]"
cp profiles/example_2026.toml profiles/me_2026.toml   # git-ignored; put your real numbers here
```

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
