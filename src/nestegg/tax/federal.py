"""Federal individual income tax: regular tax, AMT (Form 6251), NIIT, Additional Medicare Tax.

Scope: W-2 employee with investment income. Not modeled: self-employment, credits,
QBI, 25%/28% collectibles / unrecaptured 1250 gain, the 2026 itemized-deduction
limitation for the 37% bracket, senior deduction, and AMT basis differences other than ISOs.
"""

from dataclasses import dataclass

from nestegg.core import BracketSchedule, FilingStatus
from nestegg.tax import rules
from nestegg.tax.income import CapitalNet, Income
from nestegg.tax.params import load_params, schedule


@dataclass
class FederalResult:
    agi: float
    capital: CapitalNet
    deduction_method: str
    deduction: float
    salt_deduction: float
    taxable_income: float
    preferential_income: float  # qualified dividends + net capital gain
    regular_tax: float
    amti: float
    amt_exemption: float
    tentative_minimum_tax: float
    amt: float
    niit: float
    additional_medicare_tax: float
    marginal_ordinary_rate: float

    @property
    def income_tax(self) -> float:
        """Total federal income-tax-type liability (excludes base FICA)."""
        return self.regular_tax + self.amt + self.niit + self.additional_medicare_tax


def preferential_tax(
    taxable_income: float,
    preferential: float,
    ordinary: BracketSchedule,
    zero_max: float,
    fifteen_max: float,
) -> float:
    """Qualified Dividends and Capital Gain Tax Worksheet."""
    pref = max(0.0, min(preferential, taxable_income))
    tax = ordinary.tax(taxable_income - pref) + rules.capital_tax(
        preferential=pref,
        ordinary=taxable_income - pref,
        zero_max=zero_max,
        fifteen_max=fifteen_max,
    )
    return min(tax, ordinary.tax(taxable_income))


def salt_cap(p: dict, fs: FilingStatus, magi: float) -> float:
    s = p["salt"]
    reduced = s["cap"][fs.value] - s["phasedown_rate"] * max(
        0.0, magi - s["phasedown_magi"][fs.value]
    )
    return max(s["floor"][fs.value], reduced)


def amt_rate_tax(excess: float, p: dict, fs: FilingStatus) -> float:
    a = p["amt"]
    return rules.amt_tax(
        income=excess,
        threshold=a["high_rate_threshold"][fs.value],
        low_rate=a["low_rate"],
        high_rate=a["high_rate"],
    )


def tentative_minimum_tax(
    excess: float, preferential: float, regular_ordinary: float, p: dict, fs: FilingStatus
) -> float:
    """Form 6251 lines 6-9, using Part III when there are capital gains / qualified dividends."""
    a, cg = p["amt"], p["capital_gains"]
    return rules.tentative_minimum_tax(
        income=excess,
        preferential=preferential,
        ordinary=regular_ordinary,
        zero_max=cg["zero_rate_max"][fs.value],
        fifteen_max=cg["fifteen_rate_max"][fs.value],
        threshold=a["high_rate_threshold"][fs.value],
        low_rate=a["low_rate"],
        high_rate=a["high_rate"],
    )


def compute_federal(income: Income, state_income_tax_paid: float) -> FederalResult:
    prof = income.profile
    fs = prof.filing_status
    p = load_params("federal", prof.tax_year)

    cap = income.capital(p["capital_loss_limit"][fs.value])
    agi = (
        prof.federal_wages
        + prof.other_ordinary_income
        + prof.taxable_interest
        + prof.us_treasury_interest
        + prof.ordinary_dividends
        + cap.allowed
    )

    # Deductions (Schedule A vs. standard)
    taxes = state_income_tax_paid + prof.property_tax
    salt = min(taxes, salt_cap(p, fs, agi))
    itemized = salt + prof.mortgage_interest + prof.charitable
    standard = p["standard_deduction"][fs.value]
    method = prof.deduction_method
    if method == "auto":
        method = "itemized" if itemized > standard else "standard"
    deduction = itemized if method == "itemized" else standard
    taxable = max(0.0, agi - deduction)

    ordinary = schedule(p, fs)
    pref = min(taxable, prof.qualified_dividends + cap.net_capital_gain)
    cg = p["capital_gains"]
    regular = preferential_tax(
        taxable, pref, ordinary, cg["zero_rate_max"][fs.value], cg["fifteen_rate_max"][fs.value]
    )

    # AMT: add back SALT (or the standard deduction) + ISO bargain element (Form 6251 lines 2a, 2i)
    addback = salt if method == "itemized" else standard
    amti = taxable + addback + prof.iso_bargain_element
    a = p["amt"]
    exemption = rules.exemption(
        income=amti,
        amount=a["exemption"][fs.value],
        start=a["phaseout_start"][fs.value],
        rate=a["phaseout_rate"],
    )
    tmt = tentative_minimum_tax(amti - exemption, pref, taxable - pref, p, fs)
    amt = max(0.0, tmt - regular)

    nii = max(
        0.0,
        prof.taxable_interest + prof.us_treasury_interest + prof.ordinary_dividends + cap.allowed,
    )
    niit = rules.investment_surtax(
        income=nii, magi=agi, threshold=p["niit"]["threshold"][fs.value], rate=p["niit"]["rate"]
    )

    am = p["additional_medicare"]
    addl_medicare = am["rate"] * max(0.0, prof.medicare_wages - am["threshold"][fs.value])

    return FederalResult(
        agi=agi,
        capital=cap,
        deduction_method=method,
        deduction=deduction,
        salt_deduction=salt if method == "itemized" else 0.0,
        taxable_income=taxable,
        preferential_income=pref,
        regular_tax=regular,
        amti=amti,
        amt_exemption=exemption,
        tentative_minimum_tax=tmt,
        amt=amt,
        niit=niit,
        additional_medicare_tax=addl_medicare,
        marginal_ordinary_rate=ordinary.marginal_rate(taxable - pref),
    )


def payroll_taxes(income: Income) -> dict[str, float]:
    """Employee-side FICA (not affected by selling stock; shown for completeness)."""
    prof = income.profile
    p = load_params("federal", prof.tax_year)["payroll"]
    ss = p["social_security_rate"] * min(prof.medicare_wages, p["social_security_wage_base"])
    medicare = p["medicare_rate"] * prof.medicare_wages
    return {"social_security": ss, "medicare": medicare}


def additional_medicare_withheld(income: Income) -> float:
    """Employers withhold 0.9% on Medicare wages over $200k regardless of filing status."""
    prof = income.profile
    am = load_params("federal", prof.tax_year)["additional_medicare"]
    return am["rate"] * max(0.0, prof.medicare_wages - am["employer_withholding_threshold"])
