"""Aggregate a profile (+ optional sale) into the income items both returns need."""

from dataclasses import dataclass

from nestegg.tax.lots import SaleResult
from nestegg.tax.profile import Profile


@dataclass
class CapitalNet:
    """Schedule D netting result."""
    short_term: float  # net ST after carryover
    long_term: float  # net LT after carryover
    allowed: float  # amount included in AGI (losses capped at the limit)
    net_capital_gain: float  # LT gain eligible for preferential rates (>= 0)
    carryover: float  # disallowed loss carried to next year (<= 0)


def net_capital(short_term: float, long_term: float, loss_limit: float) -> CapitalNet:
    total = short_term + long_term
    if total >= 0:
        return CapitalNet(short_term, long_term, total, max(0.0, min(long_term, total)), 0.0)
    allowed = max(total, -loss_limit)
    return CapitalNet(short_term, long_term, allowed, 0.0, total - allowed)


@dataclass
class Income:
    profile: Profile
    sale: SaleResult | None

    @property
    def short_term(self) -> float:
        p = self.profile
        sale_st = self.sale.short_term_gain if self.sale else 0.0
        return p.realized_short_term_gains + sale_st - p.short_term_loss_carryover

    @property
    def long_term(self) -> float:
        p = self.profile
        sale_lt = self.sale.long_term_gain if self.sale else 0.0
        return p.realized_long_term_gains + sale_lt - p.long_term_loss_carryover

    def capital(self, loss_limit: float) -> CapitalNet:
        return net_capital(self.short_term, self.long_term, loss_limit)
