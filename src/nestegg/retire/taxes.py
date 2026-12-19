"""Vectorized retirement tax projection, reusing the tax package's policy tables.

Single / CA; standard deductions, qualified Roth/HSA, pooled long-term gains.
No payroll taxes on distributions. Future indexing approximates statutory COLAs
with sampled annual CPI; this is a projection, not a tax-return preparation API.
"""

from dataclasses import dataclass

import numpy as np

from nestegg.tax.params import load_params

from .policy import policy


def progressive(income, brackets, index):
    result = np.zeros_like(np.asarray(income, dtype=float))
    prior = 0
    for floor, rate in brackets:
        result += np.maximum(0, income - floor * index) * (rate - prior)
        prior = rate
    return result


def taxable_social_security(other_income, benefits):
    provisional = other_income + benefits * 0.5
    low = np.minimum(benefits * 0.5, np.maximum(0, provisional - 25_000) * 0.5)
    high = np.minimum(
        benefits * 0.85,
        np.maximum(0, provisional - 34_000) * 0.85 + np.minimum(4500, benefits * 0.5),
    )
    return np.where(provisional > 34_000, high, low)


@dataclass
class Taxes:
    federal: np.ndarray
    california: np.ndarray
    magi: np.ndarray

    @property
    def total(self):
        return self.federal + self.california


def liability(
    *,
    ordinary,
    gains,
    qualified_dividends,
    treasury_interest,
    ca_hsa_income,
    social_security,
    age,
    year,
    index,
):
    """Nominal amounts; caller nets each jurisdiction's capital losses separately.

    ordinary excludes dividends/Treasury interest/SS; gains may include the $3k
    capital loss deduction. ca_hsa_income includes its own net capital loss limit.
    """
    f = load_params("federal", 2026)
    c = load_params("california", 2026)
    p = policy()["federal_2027"]
    if year < 2027:
        brackets = f["brackets"]["single"]
        standard, age_add = f["standard_deduction"]["single"], 2050
        zero, fifteen = (
            f["capital_gains"]["zero_rate_max"]["single"],
            f["capital_gains"]["fifteen_rate_max"]["single"],
        )
        exempt, phase, high = (
            f["amt"]["exemption"]["single"],
            f["amt"]["phaseout_start"]["single"],
            f["amt"]["high_rate_threshold"]["single"],
        )
    else:
        brackets, standard, age_add = p["brackets"], p["standard"], p["age65_addition"]
        zero, fifteen = p["capital_zero"], p["capital_fifteen"]
        exempt, phase, high = p["amt_exemption"], p["amt_phaseout"], p["amt_high_threshold"]
    other = ordinary + gains + qualified_dividends + treasury_interest
    taxable_ss = taxable_social_security(other, social_security)
    agi = other + taxable_ss
    deduction = (standard + (age_add if age >= 65 else 0)) * index
    # Temporary 2025–28 senior deduction (current user's cohort never qualifies).
    if age >= 65 and year <= 2028:
        deduction += np.maximum(0, 6000 - 0.06 * np.maximum(0, agi - 75_000))
    taxable = np.maximum(0, agi - deduction)
    pref = np.minimum(taxable, np.maximum(0, gains) + qualified_dividends)
    ord_taxable = taxable - pref
    zero_amount = np.minimum(pref, np.maximum(0, zero * index - ord_taxable))
    fifteen_amount = np.minimum(
        pref - zero_amount, np.maximum(0, fifteen * index - ord_taxable - zero_amount)
    )
    capital_tax = 0.15 * fifteen_amount + 0.20 * (pref - zero_amount - fifteen_amount)
    regular = np.minimum(
        progressive(taxable, brackets, index),
        progressive(ord_taxable, brackets, index) + capital_tax,
    )
    exemption = np.maximum(0, exempt * index - 0.5 * np.maximum(0, agi - phase * index))
    amt_base = np.maximum(0, agi - exemption)
    amt_ord = np.maximum(0, amt_base - pref)
    amt = np.minimum(
        0.26 * amt_base + 0.02 * np.maximum(0, amt_base - high * index),
        0.26 * amt_ord + 0.02 * np.maximum(0, amt_ord - high * index) + capital_tax,
    )
    nii = np.maximum(0, gains + qualified_dividends + treasury_interest)
    federal = np.maximum(regular, amt) + 0.038 * np.maximum(0, np.minimum(nii, agi - 200_000))

    ca_agi = ordinary + gains + qualified_dividends + ca_hsa_income  # SS/Treasury interest exempt.
    ca_taxable = np.maximum(0, ca_agi - c["standard_deduction"]["single"] * index)
    credit = c["exemption_credit"]
    steps = np.ceil(
        np.maximum(0, agi - credit["agi_threshold"]["single"] * index) / credit["step"]["single"]
    )
    credits = np.maximum(
        0,
        credit["personal_each"] * index * (2 if age >= 65 else 1)
        - 6 * steps * (2 if age >= 65 else 1),
    )
    california = np.maximum(0, progressive(ca_taxable, c["brackets"]["single"], index) - credits)
    ca_exempt = np.maximum(
        0,
        c["amt"]["exemption"]["single"] * index
        - 0.25 * np.maximum(0, ca_agi - c["amt"]["phaseout_start"]["single"] * index),
    )
    california = np.maximum(california, 0.07 * np.maximum(0, ca_agi - ca_exempt))
    california += 0.01 * np.maximum(0, ca_taxable - 1_000_000)  # Not indexed.
    return Taxes(federal, california, agi)
