# Retirement projections

The retirement model uses a saved Monarch dashboard snapshot for balances and
separate scenario settings for decisions. It never stores balances in code or
updates Monarch classifications to suit a simulation. Personal inputs and reports
belong in the ignored `profiles/` directory. No MCP credentials are used by the app.

## Source contract

The importer shares the dashboard's classification and reconciliation rules.
HSA balances remain separate from Roth assets. Bank cash is outside the modeled
investment portfolio. Unknown retirement tax sources remain unresolved; the model
can compare traditional and Roth assignments without claiming either is true.
An inconsistent manual tax-source split raises an error. The user may deliberately
mark that account unresolved for a simulation, preserving the original snapshot.
Missing assets block a projection rather than disappearing from its starting value.

Gross match-eligible salary is required. Net paycheck deposits cannot establish it.
Contributions are assumed affordable after expenses and debt payments; this model
does not establish working-year affordability. Debt payoff does not automatically
increase contributions. Existing debt is shown separately from investable assets.

## Calibration

Bundled data cover **1928–2024**, 97 complete aligned years. S&P 500 returns include
dividends; bonds use a 10-year Treasury total-return proxy and cash uses 3-month
T-bills from [NYU Stern](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histretSP.html).
Inflation is the change in the annual average of all 12 non-seasonally adjusted
CPI-U monthly values from [BLS](https://www.bls.gov/cpi/data.htm), series
`CUUR0000SA0`. This differs from December-to-December inflation. The 2025 BLS series
has a missing monthly observation; that year is excluded rather than interpolated.

`retire/data/history.json` records retrieval date, definitions, limitations, and
the CSV checksum. `scripts/build_retirement_history.py` reproduces the dataset
from downloaded source files; refreshes require review of both data and metadata.
Returns use the source HTML's two-decimal percentage precision. There are no runtime
network requests. Annual loss frequencies describe this historical sample, not
peak-to-trough bear markets or promises about the next decade.

The primary sampler draws non-wrapping five-year moving blocks, keeping stocks,
bonds, cash, and inflation together. One- and ten-year blocks provide sensitivity
checks. A fixed PCG64 seed makes comparisons reproducible with a fixed dataset and
NumPy version. Named historical stress sequences are illustrative, not probabilities.
