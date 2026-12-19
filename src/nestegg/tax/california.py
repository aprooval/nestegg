"""California resident income tax (Form 540): regular tax, exemption credits,
Behavioral Health Services Tax, and AMT (Schedule P).

California taxes capital gains as ordinary income (no preferential rate).
Not modeled: CA credits other than exemption credits, renter's credit, CA-specific
depreciation / basis differences, nonresident/part-year rules.
"""

from dataclasses import dataclass

from nestegg.tax import rules
from nestegg.tax.income import CapitalNet, Income
from nestegg.tax.params import load_params, schedule


@dataclass
class CaliforniaResult:
    agi: float
    capital: CapitalNet
    deduction_method: str
    deduction: float
    taxable_income: float
    regular_tax: float
    exemption_credits: float
    behavioral_health_tax: float
    amti: float
    amt_exemption: float
    tentative_minimum_tax: float
    amt: float
    marginal_rate: float
    sdi: float

    @property
    def income_tax(self) -> float:
        return (
            max(0.0, self.regular_tax - self.exemption_credits)
            + self.amt
            + self.behavioral_health_tax
        )


def compute_california(income: Income, federal_agi: float) -> CaliforniaResult:
    prof = income.profile
    fs = prof.filing_status
    p = load_params("california", prof.tax_year)

    cap = income.capital(p["capital_loss_limit"][fs.value])  # same limit as federal
    # Start from federal AGI and apply the Schedule CA adjustments we model:
    # US Treasury interest is exempt; HSA contributions are not deductible in CA.
    agi = federal_agi - prof.us_treasury_interest + prof.pretax_hsa_payroll

    # Deductions: no state income tax deduction, no SALT cap in CA.
    itemized_raw = prof.property_tax + prof.mortgage_interest + prof.charitable
    il = p["itemized_limitation"]
    limit = min(
        il["max_fraction"] * itemized_raw,
        il["rate"] * max(0.0, federal_agi - il["agi_threshold"][fs.value]),
    )
    itemized = itemized_raw - limit
    standard = p["standard_deduction"][fs.value]
    method = prof.deduction_method
    if method == "auto":
        method = "itemized" if itemized > standard else "standard"
    deduction = itemized if method == "itemized" else standard
    taxable = max(0.0, agi - deduction)

    sched = schedule(p, fs)
    regular = sched.tax(taxable)

    # Exemption credits (Form 540 line 32 AGI Limitation Worksheet)
    ec = p["exemption_credit"]
    credit_rules = dict(
        income=federal_agi,
        threshold=ec["agi_threshold"][fs.value],
        step=ec["step"][fs.value],
        reduction=ec["reduction_per_step"],
    )
    personal = rules.exemption_credit(
        amount=ec["personal_each"], count=ec["personal_count"][fs.value], **credit_rules
    )
    dependent = rules.exemption_credit(
        amount=ec["dependent_each"], count=prof.dependents, **credit_rules
    )
    credits = personal + dependent

    bh = p["behavioral_health_tax"]
    bhst = bh["rate"] * max(0.0, taxable - bh["threshold"])

    # AMT (Schedule P): add back standard deduction or property taxes, undo the itemized
    # limitation (line 18), add ISO bargain element.
    if method == "itemized":
        amti = taxable + prof.property_tax - limit + prof.iso_bargain_element
    else:
        amti = taxable + standard + prof.iso_bargain_element
    a = p["amt"]
    exemption = rules.exemption(
        income=amti,
        amount=a["exemption"][fs.value],
        start=a["phaseout_start"][fs.value],
        rate=a["phaseout_rate"],
    )
    tmt = a["rate"] * max(0.0, amti - exemption)
    amt = max(0.0, tmt - regular)

    sdi = p["payroll"]["sdi_rate"] * prof.medicare_wages

    return CaliforniaResult(
        agi=agi,
        capital=cap,
        deduction_method=method,
        deduction=deduction,
        taxable_income=taxable,
        regular_tax=regular,
        exemption_credits=credits,
        behavioral_health_tax=bhst,
        amti=amti,
        amt_exemption=exemption,
        tentative_minimum_tax=tmt,
        amt=amt,
        marginal_rate=sched.marginal_rate(taxable)
        + (bh["rate"] if taxable > bh["threshold"] else 0.0),
        sdi=sdi,
    )
