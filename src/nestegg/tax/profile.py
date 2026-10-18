"""Taxpayer profile: everything about your year *except* the sale you're considering.

Loaded from a TOML file (see profiles/example_2026.toml for the documented format).
"""

import tomllib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from nestegg.core import FilingStatus
from nestegg.tax.lots import Lot


@dataclass
class RSUVest:
    """An RSU vest during the tax year. FMV x shares is W-2 wage income (Pub. 525)."""
    date: date
    shares: float
    fmv: float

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

    @property
    def rsu_income(self) -> float:
        return sum(v.income for v in self.rsu_vests if v.date.year == self.tax_year)

    @property
    def gross_wages(self) -> float:
        return self.salary_and_bonus + self.rsu_income

    @property
    def federal_wages(self) -> float:
        """Approximates W-2 box 1."""
        return self.gross_wages - self.pretax_401k - self.pretax_hsa_payroll - self.pretax_section_125

    @property
    def medicare_wages(self) -> float:
        """Approximates W-2 box 5 (401k deferrals are still subject to FICA)."""
        return self.gross_wages - self.pretax_hsa_payroll - self.pretax_section_125

    @property
    def shares_held(self) -> float:
        return sum(lot.shares for lot in self.lots)


_SECTIONS = ("income", "pretax", "deductions", "payments")


def load_profile(path: str | Path) -> Profile:
    with open(path, "rb") as f:
        raw = tomllib.load(f)

    kwargs: dict = {
        "tax_year": raw["tax_year"],
        "filing_status": FilingStatus(raw["filing_status"]),
        "dependents": raw.get("dependents", 0),
    }
    for section in _SECTIONS:
        kwargs.update(raw.get(section, {}))

    kwargs["rsu_vests"] = [RSUVest(v["date"], v["shares"], v["fmv"]) for v in raw.get("rsu_vests", [])]
    kwargs["lots"] = [
        Lot(acquired=l["acquired"], shares=l["shares"], basis_per_share=l["basis_per_share"], label=l.get("label", ""))
        for l in raw.get("lots", [])
    ]
    sale = raw.get("sale", {})
    kwargs["default_sale_price"] = sale.get("price")
    kwargs["default_sale_date"] = sale.get("date")
    kwargs["default_lot_method"] = sale.get("lot_method", "hifo")

    known = set(Profile.__dataclass_fields__)
    unknown = set(kwargs) - known
    if unknown:
        raise ValueError(f"Unknown profile keys: {sorted(unknown)}")
    return Profile(**kwargs)
