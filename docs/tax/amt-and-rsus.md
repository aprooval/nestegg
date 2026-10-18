# RSUs, income tax, and AMT for a California resident (tax year 2026)

Researched from .gov sources only (IRS, SSA, CA FTB, CA EDD), 2026-10-17. Figures live in
`src/nestegg/tax/data/*.toml`, and each one cites its source there.

## 1. How RSUs are taxed

**At vest, the shares are wage income.** Under the restricted-property rules, you include
the FMV of the shares "when it becomes substantially vested", and "your holding period for
this property begins when the property becomes substantially vested"
([IRS Pub. 525](https://www.irs.gov/publications/p525), *Restricted Property*). That income
goes on your W-2, so it is subject to federal and CA income tax, Social Security (up to the
[$184,500 2026 wage base](https://www.ssa.gov/oact/cola/cbb.html)), Medicare, and CA SDI
(1.3%, with no wage cap, per [EDD](https://edd.ca.gov/en/payroll_taxes/rates_and_withholding/)).

**Your basis is the FMV at vest.** That is the amount you were already taxed on. When you
sell, only the change in price since vest is a capital gain or loss.

**Holding period.** A sale is long-term only if you held the shares for *more than* one year
after vest. Otherwise the gain is short-term and is taxed as ordinary income
([IRS Topic 409](https://www.irs.gov/taxtopics/tc409)). If net capital losses exceed gains,
you can deduct up to $3,000 of the excess ($1,500 if MFS), and the rest carries forward.

**Key takeaway:** the vest income is taxed whether or not you sell. If you sell shares
close to their vest price, almost no extra tax results. What a sale changes is the
*gain or loss since vest*, plus whether that gain is short- or long-term.

### Under-withholding is the usual surprise
Employers typically withhold on RSU vests at the flat supplemental rate: **22%** federal
(37% on supplemental wages over $1M) ([IRS Pub. 15](https://www.irs.gov/publications/p15))
and **10.23%** CA on stock and bonuses ([EDD DE 231PS](https://edd.ca.gov/siteassets/files/pdf_pub_ctr/de231ps.pdf)).
If your marginal rate is 32-37% federal plus 9.3-11.3% CA, the vests themselves can leave a
balance due. The tool reports a **balance due** line so you can see this.

## 2. Federal AMT, step by step ([Form 6251 instructions](https://www.irs.gov/instructions/i6251))

1. **AMTI** = regular taxable income + adjustments. For a typical employee the adjustments
   are:
   - line 2a: the state and local taxes you deducted on Schedule A, or your standard
     deduction if you didn't itemize;
   - line 2i: the ISO bargain element for ISOs you exercised and held. **RSUs never create
     an ISO adjustment.**
2. **Exemption (2026):** $90,100 single/HoH, $140,200 MFJ, $70,100 MFS. It phases out at
   **50%** of AMTI above $500,000 ($1,000,000 MFJ). It is fully gone at $680,200 single and
   $1,280,400 MFJ ([Rev. Proc. 2025-32](https://www.irs.gov/pub/irs-drop/rp-25-32.pdf) §4.10).
   The 50% rate is new for 2026. In 2025 it was 25%.
3. **Tentative minimum tax** = 26% of (AMTI − exemption) up to $244,500 ($122,250 MFS), and
   28% above that. Qualified dividends and long-term gains keep their 0/15/20% rates
   (Form 6251 Part III).
4. **AMT** = TMT − regular tax, if positive.

**What this means for selling RSUs.**
- RSUs don't create AMT preference items, and selling them doesn't create a basis
  difference between AMT and regular tax.
- A gain does raise AMTI. A large gain could therefore push you into the exemption
  phase-out above $500k, where each extra dollar costs about 50% of the exemption on top of
  the 26/28% rate.
- AMT mostly bites when there are big add-backs, such as SALT or ISO exercises. A taxpayer
  with only wages and RSUs usually has regular tax above TMT. The tool shows both numbers so
  you can see how much room you have.

**SALT cap interaction (2026):** the cap is $40,400, reduced by 30% of MAGI over $505,000,
with a floor of $10,000 ([Pub. 505](https://www.irs.gov/publications/p505),
[Schedule A instructions](https://www.irs.gov/instructions/i1040sca)). A large sale can
shrink your SALT deduction, which raises regular tax.

### Other federal taxes a sale can trigger
- **NIIT:** 3.8% on the lesser of net investment income (including gains) or MAGI over
  $200k single / $250k MFJ ([Pub. 505](https://www.irs.gov/publications/p505)). With wages
  above the threshold, every dollar of gain effectively costs an extra 3.8%.
- **Long-term gain rates (2026):** 0% up to $49,450 single / $98,900 MFJ of taxable income,
  15% up to $545,500 / $613,700, and 20% above (Rev. Proc. 2025-32 §4.03).

## 3. California

- **No capital-gains preference:** gains are taxed as ordinary income at 1% to 12.3%. The
  [2026 brackets are published](https://www.ftb.ca.gov/about-ftb/newsroom/tax-news/index.html).
  An extra 1% Behavioral Health Services Tax applies to taxable income over $1M
  ([540 booklet](https://www.ftb.ca.gov/forms/2025/2025-540-booklet.html), line 62).
- **CA AMT** ([Schedule P (540)](https://www.ftb.ca.gov/forms/2025/2025-540-p-instructions.html)):
  TMT = **7%** × (AMTI − exemption). The exemption phases out at 25%. The federal 2026 AMT
  changes do **not** apply to California. The 2025 exemption was $92,749 single, phasing out
  above $347,808. FTB has not yet published the 2026 amounts (expected late December), so
  the tool uses the 2025 amounts × 1.034 (FTB's 2026 inflation factor). These values are
  marked `ESTIMATED` in `california_2026.toml`.
- **Differences from federal that the tool models:**
  - There is no deduction for state income tax and no SALT cap.
  - HSA contributions are added back to income.
  - US Treasury interest is exempt.
  - Itemized deductions are reduced by the smaller of 6% of AGI over the threshold or 80% of
    the deductions ([Schedule CA instructions](https://www.ftb.ca.gov/forms/2025/2025-540-ca-instructions.html)).
  - Exemption credits shrink by $6 for each $2,500 of AGI over the threshold.

## 4. Not modeled (yet)
- Tax credits other than CA exemption credits.
- Self-employment income and QBI.
- Collectibles and section 1250 gain.
- The 2026 limit on itemized deductions in the 37% bracket.
- The senior deduction.
- AMT foreign tax credit and the prior-year AMT credit.
- Wash sales. Selling at a loss within 30 days of a vest or purchase can disallow the loss.
- Underpayment penalties. Safe harbor: pay 100% of last year's tax (110% if AGI is over
  $150k) or 90% of this year's ([Pub. 505](https://www.irs.gov/publications/p505)).

This is a planning tool, not tax advice. Check results against your actual return or a
professional.
