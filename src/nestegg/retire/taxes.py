"""Vectorized retirement adapter over shared scalar/array tax rules and policy.

Single / CA; standard deductions, qualified Roth/HSA, pooled long-term gains.
Future indexing uses sampled CPI. This is a projection, not return preparation.
"""

from dataclasses import dataclass
from functools import partial

import numpy as np

from nestegg.core.brackets import progressive_tax
from nestegg.tax import rules
from nestegg.tax.params import load_params, projection_policy, retirement_federal_params

progressive = partial(progressive_tax, maximum=np.maximum)
_ARRAY_OPS = {"minimum": np.minimum, "maximum": np.maximum}


def taxable_social_security(other_income, benefits):
    p = projection_policy()["social_security"]
    provisional = other_income + benefits * p["low_rate"]
    low = np.minimum(
        benefits * p["low_rate"], np.maximum(0, provisional - p["low"]) * p["low_rate"]
    )
    high = np.minimum(
        benefits * p["high_rate"],
        np.maximum(0, provisional - p["high"]) * p["high_rate"]
        + np.minimum((p["high"] - p["low"]) * p["low_rate"], benefits * p["low_rate"]),
    )
    return np.where(provisional > p["high"], high, low)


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
    """Nominal amounts; caller nets jurisdiction-specific capital losses first."""
    f = retirement_federal_params(year)
    c = load_params("california", 2026)
    cg, amt = f["capital_gains"], f["amt"]
    zero = cg["zero_rate_max"]["single"] * index
    fifteen = cg["fifteen_rate_max"]["single"] * index
    other = ordinary + gains + qualified_dividends + treasury_interest
    agi = other + taxable_social_security(other, social_security)
    deduction = (
        f["standard_deduction"]["single"] + (f["age65_addition"]["single"] if age >= 65 else 0)
    ) * index
    senior = projection_policy()["senior_deduction"]
    if age >= 65 and year <= senior["last_year"]:
        deduction += rules.exemption(
            income=agi,
            amount=senior["amount"],
            start=senior["phaseout_start"],
            rate=senior["phaseout_rate"],
            maximum=np.maximum,
        )
    taxable = np.maximum(0, agi - deduction)
    pref = np.minimum(taxable, np.maximum(0, gains) + qualified_dividends)
    ord_taxable = taxable - pref
    capital_tax = rules.capital_tax(
        preferential=pref, ordinary=ord_taxable, zero_max=zero, fifteen_max=fifteen, **_ARRAY_OPS
    )
    regular = np.minimum(
        progressive(taxable, f["brackets"]["single"], index),
        progressive(ord_taxable, f["brackets"]["single"], index) + capital_tax,
    )
    exemption = rules.exemption(
        income=agi,
        amount=amt["exemption"]["single"] * index,
        start=amt["phaseout_start"]["single"] * index,
        rate=amt["phaseout_rate"],
        maximum=np.maximum,
    )
    tentative = rules.tentative_minimum_tax(
        income=agi - exemption,
        preferential=pref,
        ordinary=ord_taxable,
        zero_max=zero,
        fifteen_max=fifteen,
        threshold=amt["high_rate_threshold"]["single"] * index,
        low_rate=amt["low_rate"],
        high_rate=amt["high_rate"],
        **_ARRAY_OPS,
    )
    nii = np.maximum(0, gains + qualified_dividends + treasury_interest)
    federal = np.maximum(regular, tentative) + rules.investment_surtax(
        income=nii,
        magi=agi,
        threshold=f["niit"]["threshold"]["single"],
        rate=f["niit"]["rate"],
        **_ARRAY_OPS,
    )

    ca_agi = ordinary + gains + qualified_dividends + ca_hsa_income
    ca_taxable = np.maximum(0, ca_agi - c["standard_deduction"]["single"] * index)
    credit = c["exemption_credit"]
    credits = rules.exemption_credit(
        income=agi,
        amount=credit["personal_each"] * index,
        count=2 if age >= 65 else 1,
        threshold=credit["agi_threshold"]["single"] * index,
        step=credit["step"]["single"],
        reduction=credit["reduction_per_step"],
        maximum=np.maximum,
        ceiling=np.ceil,
    )
    california = np.maximum(0, progressive(ca_taxable, c["brackets"]["single"], index) - credits)
    ca_amt = c["amt"]
    ca_exempt = rules.exemption(
        income=ca_agi,
        amount=ca_amt["exemption"]["single"] * index,
        start=ca_amt["phaseout_start"]["single"] * index,
        rate=ca_amt["phaseout_rate"],
        maximum=np.maximum,
    )
    california = np.maximum(california, ca_amt["rate"] * np.maximum(0, ca_agi - ca_exempt))
    surcharge = c["behavioral_health_tax"]
    california += surcharge["rate"] * np.maximum(0, ca_taxable - surcharge["threshold"])
    return Taxes(federal, california, agi)
