# NestEgg

*Net-worth Estimates, Simulations, Taxes, Equity, Growth & Gains*

Personal finance models in plain Python, with a private **interactive HTML dashboard**
for net worth, asset tax categories, liabilities, and loan repayment timelines.
The tax module estimates **federal and California income tax, including AMT**, for
a W-2 employee with RSUs.

## License and financial disclaimer

NestEgg is proprietary. All rights reserved; see [LICENSE](LICENSE).

**Not financial, investment, or tax advice.** Calculations and projections are
estimates for informational and educational purposes. Verify inputs and results
independently and consult a qualified professional before making financial
decisions. See [DISCLAIMER.md](DISCLAIMER.md).

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) (CI uses
version 0.14.0), then run these commands from the checkout:

```sh
uv sync --locked --all-extras --python 3.11
cp profiles/example_2026.toml profiles/me_2026.toml   # git-ignored; put your real numbers here
```

Both apps and default report outputs use this checkout's `profiles/` directory,
even when launched from another directory. Set `NESTEGG_PROFILES_DIR` to an absolute
directory path to use a different location. An installed copy outside a checkout
defaults to `~/.nestegg/profiles`. Explicit CLI paths remain relative to the working
directory; classification settings default to the snapshot's sibling file.

`uv.lock` pins direct and transitive dependencies, including platform/Python-specific
versions and distribution hashes. The sync command creates `.venv`, installs the
project in editable mode, and fails if the lock is stale. Python 3.11 and 3.13 are
tested in CI. Setup downloads dependencies; calculations and reports work offline.
For an app-only environment, use `uv sync --locked --extra app --extra retire`.

To update dependencies intentionally, run `uv lock --upgrade`, then
`uv sync --locked --all-extras` and the verification checks below. Commit
`pyproject.toml` and `uv.lock` together when changing dependency requirements.
The build backend is pinned separately in `pyproject.toml`.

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

## Retirement projections

```sh
# Local app; open http://127.0.0.1:8502 in Safari.
.venv/bin/nestegg retire app

# Reproduce a saved scenario and export an interactive offline HTML report.
.venv/bin/nestegg retire report --snapshot profiles/dashboard_snapshot.json \
  --profile profiles/retirement_scenario.json --output profiles/retirement.html
```

The app loads the existing Monarch snapshot and classification settings, accepts
scenario changes, and exports HTML, scenario JSON, and result JSON. Gross salary
is required for the employer match; it is never inferred from deposits. Balances
stay in Monarch. The 10,000-path model compares fixed/flexible spending, contribution
amounts, longevity, unresolved tax sources, cost basis, block lengths, and historical
stress sequences. Calculation, source adaptation, tax policy, and presentation are
separate modules. NumPy and Streamlit remain optional; tax calculations still use
only the standard library.

The launcher binds to **127.0.0.1**, disables Streamlit usage telemetry and browser
auto-launch, and retains CORS/XSRF protection. No Google browser or browser package
is installed. Reports contain private financial information and work offline.
The app is a local tool, with no authentication or hosted multi-user service.
Keep it local; a shared deployment would need its own security architecture.

See [retirement methodology, limitations, and verification](docs/retirement.md).

## Architecture
```
src/nestegg/
  accounts.py      shared Monarch balances, classification, and reconciliation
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
  retire/          scenario/source adapters, historical calibration, account ledger,
                   contribution/tax policy, pure Monte Carlo engine, comparisons,
                   local app, CLI, and offline report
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
| Retirement spending / earliest-age solvers | `nestegg/retire/` | build on the success simulator with matched paths; more states/statuses follow |
| More tax years | `nestegg/tax/data/*_2027.toml` | data only |
