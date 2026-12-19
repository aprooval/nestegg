"""Compute a full-year federal + California estimate for a profile and optional sale,
and sweep across sale sizes.

California is computed first because the federal SALT deduction depends on CA tax
*paid during the year*; California does not depend on federal tax.
"""

from dataclasses import dataclass
from datetime import date

from nestegg.core.validation import calendar_date, finite_number
from nestegg.tax.california import CaliforniaResult, compute_california
from nestegg.tax.federal import (
    FederalResult,
    additional_medicare_withheld,
    compute_federal,
    payroll_taxes,
)
from nestegg.tax.income import Income
from nestegg.tax.lots import LOT_METHODS, SaleResult, sell
from nestegg.tax.profile import Profile


@dataclass
class SalePlan:
    shares: float
    price: float
    sale_date: date
    lot_method: str = "hifo"

    def __post_init__(self):
        finite_number(self.shares, "Sale shares", 0)
        finite_number(self.price, "Sale price", 0)
        calendar_date(self.sale_date, "Sale date")
        if self.lot_method not in LOT_METHODS:
            raise ValueError("Unsupported lot method")


@dataclass
class TaxEstimate:
    profile: Profile
    sale: SaleResult | None
    federal: FederalResult
    california: CaliforniaResult
    fica: dict[str, float]
    federal_paid: float
    ca_paid: float

    @property
    def total_income_tax(self) -> float:
        return self.federal.income_tax + self.california.income_tax

    @property
    def federal_balance_due(self) -> float:
        return self.federal.income_tax - self.federal_paid

    @property
    def ca_balance_due(self) -> float:
        return self.california.income_tax - self.ca_paid


def estimate(profile: Profile, plan: SalePlan | None = None) -> TaxEstimate:
    if plan is not None and plan.sale_date.year != profile.tax_year:
        raise ValueError("Sale date must fall in tax_year")
    sale = (
        sell(profile.lots, plan.shares, plan.price, plan.sale_date, plan.lot_method)
        if plan and plan.shares
        else None
    )
    income = Income(profile, sale)

    ca = compute_california(income, federal_agi=_federal_agi_for_ca(income))
    state_paid = profile.state_income_tax_paid
    if state_paid is None:
        state_paid = profile.ca_withholding + profile.ca_estimated_payments + ca.sdi
    fed = compute_federal(income, state_income_tax_paid=state_paid)

    return TaxEstimate(
        profile=profile,
        sale=sale,
        federal=fed,
        california=ca,
        fica=payroll_taxes(income),
        federal_paid=profile.federal_withholding
        + profile.federal_estimated_payments
        + additional_medicare_withheld(income),
        ca_paid=profile.ca_withholding + profile.ca_estimated_payments,
    )


def _federal_agi_for_ca(income: Income) -> float:
    # Federal AGI does not depend on deductions, so compute it with a dummy SALT figure.
    return compute_federal(income, state_income_tax_paid=0.0).agi


@dataclass
class SweepRow:
    shares: float
    estimate: TaxEstimate
    baseline: TaxEstimate

    @property
    def proceeds(self) -> float:
        return self.estimate.sale.proceeds if self.estimate.sale else 0.0

    @property
    def gain(self) -> float:
        s = self.estimate.sale
        return (s.short_term_gain + s.long_term_gain) if s else 0.0

    @property
    def incremental_federal(self) -> float:
        return self.estimate.federal.income_tax - self.baseline.federal.income_tax

    @property
    def incremental_ca(self) -> float:
        return self.estimate.california.income_tax - self.baseline.california.income_tax

    @property
    def incremental_tax(self) -> float:
        return self.incremental_federal + self.incremental_ca

    @property
    def net_proceeds(self) -> float:
        return self.proceeds - self.incremental_tax


def sweep(
    profile: Profile,
    share_counts: list[float],
    price: float,
    sale_date: date,
    lot_method: str = "hifo",
) -> list[SweepRow]:
    baseline = estimate(profile)
    return [
        SweepRow(n, estimate(profile, SalePlan(n, price, sale_date, lot_method)), baseline)
        for n in share_counts
    ]
