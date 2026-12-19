# Financial overview dashboard

Generate a single private HTML report:

```sh
.venv/bin/nestegg dashboard --snapshot profiles/dashboard_snapshot.json --output profiles/dashboard.html
```

Open the result in Safari. The file includes all data, styles, scripts, and SVG
charts. No external fonts, scripts, analytics, credentials, or web server are used.
Dark mode uses neutral gray backgrounds, surfaces, borders, and text, with a
restrained green accent. Asset, liability, and payoff-chart colors stay distinct
across both themes.

The content security policy prohibits network connections. Financial snapshots,
reports, and preview screenshots belong in git-ignored `profiles/`.

## What the report shows

- Reported net worth, assets, and liabilities, with date-range selection and
  pointer/keyboard inspection of history.
- Asset allocation into cash, tax-deferred, tax-free, and after-tax categories.
  An additional unclassified segment makes missing or uncertain information visible.
- Liabilities by lender or individual loan group.
- Credit cards are included in liabilities and account details, separately from
  installment-loan payoff projections. A savings account, including a HYSA, is cash.
- Loan balance charts with solid recorded history continuing as dashed payoff
  projections in the same color, a present marker, amount/date axes, and tooltips.
  Estimated payoff dates and future interest are shown alongside each chart.
- Separate asset and liability account lists. Assets are grouped into cash,
  tax-deferred, tax-free, after-tax, and unclassified. Each group starts collapsed,
  showing its category and subtotal; expand it to see accounts. Mixed accounts
  appear under their source categories without duplicating the full balance.
- Exportable category settings, theme switch, print styles, and normalized data export.

Account classifications can be changed in the report. Changes affect that browser's
view and are saved in local storage; they do not update Monarch. The data download
includes these overrides. Mixed retirement sources can be preserved as a statement
split rather than assigning the entire account one tax treatment. Selecting an
asset category filters the asset groups; liabilities remain visible. Group and
section totals update with the selected category and classification changes.
Selecting a chart category expands its account group. Expanded groups stay open
when the account list updates. Printing expands the visible groups for the printout
and then restores the on-screen state.

## Refresh from Monarch

The local Python app does not inherit the ChatGPT MCP connection's credentials.
Ask the connected agent to refresh the snapshot with these official read tools:

1. `GetAccounts`, without account filters, for current totals and account notes.
2. `GetNetWorthHistory`, without account filters, from the desired starting date
   through the observation date, using `interval="month"`. Unfiltered history
   retains historical contributions from closed accounts; some filtered queries
   omit them.
3. Optionally, `GetDebtPaydownPlan(method="planned")` for source context. The report
   computes its own labeled estimates and does not quote the plan's totals when
   its response identifies missing rates or payments.
4. For loan charts, retrieve per-account balance history and save it under
   `account_history` as shown below. A filtered single-active-account query is
   suitable for current accounts. To include a closed predecessor, use unfiltered
   history with `include_account_breakdown=true` in batches of at most 12 monthly
   snapshots and extract the matching account IDs. Larger responses can omit the
   per-account breakdown. Retain the current snapshot and the observation immediately
   before a replacement date where available.

Save the responses in this structure:

```json
{
  "as_of": "2026-12-13",
  "source": "Monarch Money MCP",
  "accounts": {"accounts": [], "total_asset_balance": 0, "total_liabilities_balance": 0, "total_balance": 0},
  "history": {"snapshots": []},
  "account_history": {
    "LOAN_ACCOUNT_ID": {"source": "Monarch GetNetWorthHistory", "snapshots": [
      {"date": "2026-01-01", "balance": -10000},
      {"date": "2026-12-13", "balance": -8000}
    ]}
  }
}
```

Required account fields, reported totals, historical observations, and structured
notes are read directly. Missing keys, malformed numbers or JSON, non-finite
values, and inconsistent totals raise errors rather than producing a partial
report or substituted balances. Optional loan terms and unavailable provider
details remain explicitly missing; these are supported source states. Browser
preferences use local storage directly, so storage errors are not silently ignored.

Each included account requires `id`, `name`, `type`, and `balance`. The accounts
response requires `accounts`, `total_asset_balance`, `total_liabilities_balance`,
and `total_balance`. Each net-worth observation requires `date`, `net_worth`,
`assets_balance`, and `liabilities_balance`; each per-account observation requires
`date` and `balance`. An empty history series is valid: its chart starts at the
current snapshot. Notes, subtype, institution, classification overrides, and
per-account history are optional. Closed or excluded accounts are deliberately
omitted from current balances while their history remains available.

Plain results and MCP wrappers (`structuredContent`, JSON `result`, or text
`content`) are supported. Retain `finicity_excluded` metadata. The report preserves
Monarch's reported totals even when individual account details are withheld by the
provider. The unmatched asset/liability amounts remain unclassified. Current
account data and the current history endpoint are reconciled to the same snapshot.
Historical changes include contributions, withdrawals, account coverage changes,
and debt repayment; they are not investment performance.

The asset panel shows the total unclassified amount and separates visible balances
with uncertain tax treatment from balances whose account breakdown is unavailable.
The account table includes clearly labeled combined coverage-summary rows for
unavailable assets/liabilities, so its source rows reconcile to the reported totals.
Those summary rows are not invented individual accounts and are not counted as
visible accounts.

Loan history uses actual recorded balances, displayed as positive amounts owed.
When a student-loan note identifies `replaces_account_id` and `replacement_date`,
the chart joins the predecessor's pre-replacement history to the current account.
The predecessor's zero balance on or after closure is omitted so account migration
does not appear as a payoff. The current account balance is the last historical
point and first projected point. This does not alter any source history in Monarch.
Missing historical dates are not backcast using today's payment or APR. If no
earlier observations exist, only the current point and any valid projection are
shown with a missing-history note. Hover or use arrow keys to inspect recorded
and projected observations.

## Maintaining tax sources and payment terms

Monarch's account notes can end with structured JSON. A human explanation can
precede it. Generic account metadata uses `nestegg.account.v1`:

**Manual data:** Monarch supplies the account's total balance, but does not supply
the Empower plan's Roth, traditional, and company-match breakdown. That split uses
user-reported statement amounts saved in Monarch account notes, not constants in
the application. These amounts do not refresh automatically. The report labels
them as a manual split, and generation fails if their sum stops matching the
connected balance. Refresh the statement amounts in Monarch notes in that case.

**TODO:** Replace manually maintained tax-source splits with connected source
balances when Monarch exposes that information. Do not infer the tax treatment of
company match or assume a mixed 401(k) is entirely traditional or Roth.

```json
{
  "schema": "nestegg.account.v1",
  "as_of": "2026-12-13",
  "source": "statement",
  "asset_allocations": [
    {"label": "Roth source", "category": "tax_free", "amount": 6000},
    {"label": "Pre-tax source", "category": "tax_deferred", "amount": 3000},
    {"label": "Unconfirmed match", "category": "unclassified", "amount": 1000}
  ]
}
```

The amounts must reconcile to the native account balance. A stale or malformed
split stops report generation until the source is corrected. Tax-free treatment assumes
qualified withdrawals. Vesting alone does not establish a contribution's tax source.

A loan can instead include:

```json
{
  "schema": "nestegg.account.v1",
  "as_of": "2026-12-13",
  "source": "statement",
  "repayment": {"apr_percent": 5.0, "payment_amount": 200, "payment_frequency": "biweekly"}
}
```

Native Monarch APR and minimum-payment fields are also read. Biweekly terms stay
biweekly; they are not saved as an invented monthly minimum. The displayed monthly
equivalent uses 26 payments per year for budgeting only. Projections accrue interest
for each actual 14-day step using APR / 365 and make a payment after each step.

The pre-existing `nestegg.student_loans.v1` note format is supported for grouped
student loans. Principal, accrued interest, and group APRs are reconciled to the
native Monarch balance. A quoted fixed Standard payment can provide a labeled
planning assumption; it is not treated as confirmation that the plan is selected.
Unknown Graduated schedules are not inferred or used.

Monthly projections use simple interest on principal at APR / 12. Payments first
clear accrued interest within each group, then principal. The total is allocated
by initial principal share; freed group allocations go to the highest remaining
APR. Payments stop at payoff. Initial accrued interest is kept separate and is
not silently capitalized. APRs and payments remain fixed. No subsidies, forgiveness,
future capitalization, fees, or tax deductions are modeled. An auto balance with
no separate accrued-interest detail is treated as principal. First payments are
assumed one month or 14 days after the snapshot; actual due dates can differ.

Optional local configuration can supply classifications or loan assumptions without
editing the snapshot:

```json
{"accounts": {"ACCOUNT_ID": {"category": "after_tax"}, "LOAN_ID": {"apr_percent": 5, "monthly_payment": 250}}}
```

Dashboard edits use this same `accounts[id].category` structure. Apply edits, then
choose **Download settings** and save `dashboard_config.json` alongside the snapshot,
or upload it under **Classification settings** in retirement. Account classifications
are no longer read from browser storage. **Reset edits** restores the configuration
embedded when the dashboard was generated. Data exports also include this configuration.

Pass it with `--config profiles/dashboard_config.json`. Real balances continue to
come from Monarch. Local assumptions do not write to external accounts.

A `dashboard_config.json` alongside the snapshot is loaded automatically unless
an explicit `--config` is supplied. It can also contain `classification_rules`,
each with a `match` (`institution`, `name_pattern`, and/or `type`) and a `category`.
These persistent rules classify newly available accounts without copying their
balances. Account-ID settings take precedence. Rules do not supply missing balances
or move the unmatched asset total into a guessed category.

## Validation

```sh
.venv/bin/pytest -q
```

Optional browser checks use Apple's built-in SafariDriver and Python's standard
library. Enable Safari Settings → Developer → Allow remote automation. If the
Developer settings are hidden, enable “Show features for web developers” under
Advanced. Then run:

```sh
safaridriver --port 49163
# In another terminal:
.venv/bin/python scripts/check_dashboard_safari.py --report profiles/dashboard.html
```

The script opens its own automation session, checks charts and controls, tests a
real 390px iframe viewport, saves preview screenshots alongside the report, and
closes the session. No Chrome, Chromium, or browser download is needed. Normal
viewing requires neither Safari automation nor these checks.
