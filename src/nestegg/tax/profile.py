"""Taxpayer profile: everything about your year *except* the sale you're considering.

Loaded from a TOML file (see profiles/example_2026.toml for the documented format).
"""

import tomllib
from dataclasses import dataclass, field, fields
from datetime import date
from pathlib import Path

from nestegg.core import FilingStatus
from nestegg.core.validation import calendar_date, finite_number, known_fields
from nestegg.tax.lots import LOT_METHODS, Lot


@dataclass
class RSUVest:
    """An RSU vest during the tax year. FMV x shares is W-2 wage income (Pub. 525)."""

    date: date
    shares: float
    fmv: float

    def __post_init__(self):
        calendar_date(self.date, "RSU vest date")
        finite_number(self.shares, "RSU shares", 0)
        finite_number(self.fmv, "RSU fair market value", 0)

    @property
    def income(self) -> float:
        return self.shares * self.fmv


@dataclass
class Profile:
    tax_year: int
    filing_status: FilingStatus
    dependents: int = 0

    # Cash compensation (salary + cash bonus), gross, EXCLUDING RSU vest income.
    salary_and_bonus: float = 0.0
    other_ordinary_income: float = 0.0
    taxable_interest: float = 0.0
    us_treasury_interest: float = 0.0  # federally taxable, exempt in CA
    ordinary_dividends: float = 0.0  # total, including qualified
    qualified_dividends: float = 0.0
    realized_short_term_gains: float = 0.0  # other sales already made this year
    realized_long_term_gains: float = 0.0
    short_term_loss_carryover: float = 0.0  # positive numbers
    long_term_loss_carryover: float = 0.0
    iso_bargain_element: float = 0.0  # AMT adjustment for ISOs exercised and held (not RSUs)

    pretax_401k: float = 0.0
    pretax_hsa_payroll: float = 0.0  # HSA via payroll (W-2 box 12 code W)
    pretax_section_125: float = 0.0  # health premiums etc. via payroll

    property_tax: float = 0.0
    mortgage_interest: float = 0.0
    charitable: float = 0.0
    state_income_tax_paid: float | None = None  # default: CA withholding + estimates + SDI
    deduction_method: str = "auto"  # auto | standard | itemized

    federal_withholding: float = 0.0  # federal income tax withheld (W-2 box 2), incl. RSU vests
    ca_withholding: float = 0.0  # CA income tax withheld (W-2 box 17), incl. RSU vests
    federal_estimated_payments: float = 0.0
    ca_estimated_payments: float = 0.0

    rsu_vests: list[RSUVest] = field(default_factory=list)
    lots: list[Lot] = field(default_factory=list)

    # Defaults for the sale scenario
    default_sale_price: float | None = None
    default_sale_date: date | None = None
    default_lot_method: str = "hifo"

    def __post_init__(self):
        if type(self.tax_year) is not int or not 1 <= self.tax_year <= 9999:
            raise ValueError("tax_year must be a calendar year")
        if not isinstance(self.filing_status, FilingStatus):
            raise ValueError("filing_status must be a FilingStatus")
        if type(self.dependents) is not int or self.dependents < 0:
            raise ValueError("dependents must be a nonnegative integer")
        for item in fields(self):
            value = getattr(self, item.name)
            if item.type is float or (item.type == float | None and value is not None):
                minimum = (
                    None
                    if item.name in {"realized_short_term_gains", "realized_long_term_gains"}
                    else 0
                )
                finite_number(value, item.name, minimum)
        if self.deduction_method not in {"auto", "standard", "itemized"}:
            raise ValueError("deduction_method must be auto, standard, or itemized")
        if self.default_lot_method not in LOT_METHODS:
            raise ValueError("Unsupported default lot method")
        if self.default_sale_date is not None:
            calendar_date(self.default_sale_date, "Sale date")
            if self.default_sale_date.year != self.tax_year:
                raise ValueError("Sale date must fall in tax_year")
        if any(vest.date.year != self.tax_year for vest in self.rsu_vests):
            raise ValueError("RSU vests must fall in tax_year")
        if self.qualified_dividends > self.ordinary_dividends:
            raise ValueError("Qualified dividends cannot exceed total ordinary dividends")
        if self.federal_wages < 0 or self.medicare_wages < 0:
            raise ValueError("Payroll deductions cannot exceed gross wages")

    @property
    def rsu_income(self) -> float:
        return sum(v.income for v in self.rsu_vests if v.date.year == self.tax_year)

    @property
    def gross_wages(self) -> float:
        return self.salary_and_bonus + self.rsu_income

    @property
    def federal_wages(self) -> float:
        """Approximates W-2 box 1."""
        return (
            self.gross_wages - self.pretax_401k - self.pretax_hsa_payroll - self.pretax_section_125
        )

    @property
    def medicare_wages(self) -> float:
        """Approximates W-2 box 5 (401k deferrals are still subject to FICA)."""
        return self.gross_wages - self.pretax_hsa_payroll - self.pretax_section_125

    @property
    def shares_held(self) -> float:
        return sum(lot.shares for lot in self.lots)


_SECTIONS = {
    "income": "salary_and_bonus other_ordinary_income taxable_interest us_treasury_interest ordinary_dividends qualified_dividends realized_short_term_gains realized_long_term_gains short_term_loss_carryover long_term_loss_carryover iso_bargain_element".split(),
    "pretax": "pretax_401k pretax_hsa_payroll pretax_section_125".split(),
    "deductions": "property_tax mortgage_interest charitable state_income_tax_paid deduction_method".split(),
    "payments": "federal_withholding ca_withholding federal_estimated_payments ca_estimated_payments".split(),
}


def load_profile(path: str | Path) -> Profile:
    with open(path, "rb") as f:
        raw = tomllib.load(f)

    known_fields(
        raw,
        {*_SECTIONS, "tax_year", "filing_status", "dependents", "rsu_vests", "lots", "sale"},
        "profile",
    )
    kwargs: dict = {
        "tax_year": raw["tax_year"],
        "filing_status": FilingStatus(raw["filing_status"]),
        "dependents": raw.get("dependents", 0),
    }
    for section, allowed in _SECTIONS.items():
        values = raw.get(section, {})
        known_fields(values, allowed, section)
        kwargs.update(values)

    kwargs["rsu_vests"] = [RSUVest(**v) for v in raw.get("rsu_vests", [])]
    kwargs["lots"] = [Lot(**lot) for lot in raw.get("lots", [])]
    sale = raw.get("sale", {})
    known_fields(sale, {"price", "date", "lot_method"}, "sale")
    kwargs["default_sale_price"] = sale.get("price")
    kwargs["default_sale_date"] = sale.get("date")
    kwargs["default_lot_method"] = sale.get("lot_method", "hifo")

    return Profile(**kwargs)
