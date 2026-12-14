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

## Contributions and tax projection

Published 2026 and 2027 limits live in `retire/data/policy.toml`, with IRS links.
Later limits are CPI-indexed and rounded projections, not future published limits.
Employee contributions are traditional except high-income mandatory Roth catch-up
contributions. Employer contributions are traditional, 3% of eligible compensation
by default, subject to compensation and annual-addition limits. The HSA uses the
individual limit, includes employer contributions, and stops contributions at 65
(assumed Medicare enrollment). HSA catch-up is $1,000 from age 55, not indexed.
Continued eligibility and a plan permitting catch-up are assumptions.

The vectorized retirement tax adapter shares the existing federal/California policy
tables and is cross-checked against the existing engine for their common rules.
Published 2027 federal single-filer adjustments are included. Standard deductions,
ordinary brackets, capital-gain brackets, AMT, NIIT, Social Security taxation, CA
exemption credits and the 1% CA tax above $1m are modeled. NIIT and Social Security
thresholds remain nominal. Future indexed thresholds use sampled annual CPI as a
COLA approximation; actual chained-CPI/California indexing and publication timing
differ. CA still contains the existing table's explicitly estimated 2026 AMT/credit
phaseout values. Future legislation, itemizing, tax credits beyond these exemptions,
Roth conversions, and tax-lot optimization are outside this first release.

Taxable sales and rebalancing use pooled proportional basis, assumed long-term;
short-term lots and wash sales are not modeled. Starting basis is an explicit
scenario input. Stock dividends and Treasury interest are reinvested and increase
basis; total returns already include that income. Dividend and bond-income yields
are editable approximations, not inferred from total returns. CA HSA income, basis,
realized gains, and capital-loss carryovers are tracked separately. Treasury interest
is state exempt; Treasury capital gains are not. Net losses carry forward after the
fixed $3,000 deduction. No tax-loss harvesting strategy is assumed.

For the modeled born-1960-or-later cohort, RMDs start at 75 using the IRS Uniform
Lifetime Table and the prior year-end traditional balance; no first-year deferral.
Retirement funding uses RMDs, qualified HSA spending, taxable assets, traditional
assets, Roth, then nonmedical HSA distributions at 65+. Roth withdrawals are assumed
qualified. Nonmedical HSA distributions at 65+ are federally ordinary income.
The withdrawal solver funds both spending and tax from the portfolio and reinvests
RMD surpluses. It reports shortfalls when accounts run out, rather than assuming a
flat effective tax rate or permitting negative balances.

Medicare income surcharges use a two-year MAGI lookback and the cited 2026 CMS
schedule, CPI-projected (including an approximation for the top bracket's indexing).
Only income surcharges are added; base premiums stay inside the healthcare budget.
Actual future CMS rates, appeals, and Medicare coverage choices are not projected.

## Simulation and spending

Install the optional `retire` extra for NumPy. The pure `simulate(portfolio,
scenario, draws=None)` API returns path-level real-dollar wealth, spending, taxes,
and failure ages. Supplied draws support deterministic checks and matched
comparisons. No simulation code reads personal files or accesses the network.

The allocation is a simplified [Vanguard-inspired glide path](https://workplace.vanguard.com/content/dam/inst/iig-transformation/insights/pdf/2022/Vanguards-approach-to-target-date-funds.pdf):
90% stocks 25+ years before retirement, linear to 50% at retirement, linear to 30%
seven years later. It is a proposed annually rebalanced allocation, not a claim
about current holdings. Proxies are US stocks and Treasuries, without international
diversification. The separate observed cash series is retained for diagnostics.
Fees default to 0.10%/year. Each sampled annual return is split geometrically into
two half-years. Contributions and spending occur at midyear; annual taxes settle
after second-half investment income. This omits intra-year volatility.

The snapshot is the starting valuation; the first modeled year is the next calendar
year. Ages represent annual intervals, not birthdays. Working investment taxes are
reported but assumed funded from salary **in addition to** the contribution plan.
Employment income tax/payroll tax and living expenses are not simulated. Retirement
taxes, including tax generated by paying tax, are withdrawn from the portfolio.

Default retirement spending is after income tax in today's purchasing power,
including ordinary healthcare. **70% essential / 30% discretionary is provisional**
(`TODO`: replace with a real spending budget). Flexible spending cuts current
discretionary spending by 10% when the current core withdrawal rate exceeds 120%
of the initial rate, restores it by 10% below 80%, and keeps it between 50% and 100%
of the original real discretionary budget. Fixed spending preserves the full real
budget. Essential spending is never deliberately cut; inability to fund it is
reported as an essential shortfall. A path that needs a cut can meet its adjusted
plan while failing the original full-budget measure. No bequest target is imposed.

Ordinary healthcare defaults to an editable $7,000/year inside the budget, with 1%
annual real growth after retirement (an assumption, not a fitted distribution).
[KFF's Medicare analysis](https://www.kff.org/medicare/key-facts-about-health-care-affordability-for-people-with-medicare/)
reports average out-of-pocket costs of $6,459 in 2023; this is a reference, not a
personal prediction. Half the modeled ordinary healthcare budget is assumed
HSA-qualified; edit this to fit coverage and qualified-expense records. Premiums
are not automatically all HSA-eligible. Pre-Medicare retirement requires the user
to supply appropriate coverage costs. The default retirement age is 65.

Major expenses are dated real-dollar scenarios. No unsupported healthcare/LTC
probability distribution is invented. [HHS's LTSS research](https://aspe.hhs.gov/sites/default/files/documents/08b8b7825f7bc12d2c79261fd7641c88/ltss-risks-financing-2022.pdf)
describes substantial lifetime risk and varied duration; total care costs and
personal out-of-pocket costs differ. KFF cites 2025 median private nursing-home
costs of $129,575/year; a $130k/year × three-year stress is an illustrative gross
expense before insurance/Medicaid, not an expected out-of-pocket bill. Events are
not presumed HSA-qualified, nor are housing/spending offsets or deductions assumed.

Social Security defaults explicitly to $0 until an estimate is supplied. It is not
inferred from salary history. Horizons of 90, 95 and 100 compare fixed longevity;
there is no sampled mortality model. Success means funding every modeled year
through the stated horizon. Wilson intervals describe finite-path sampling error
only; historical representativeness and tax/input uncertainty remain separate.
