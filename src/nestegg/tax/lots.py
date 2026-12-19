"""Share lots and sale-lot selection.

RSU basis = FMV on the vest date (the amount already taxed as wages); the holding
period starts when the shares vest (IRS Pub. 525, "Restricted Property"). Gain is
long-term only if held MORE than one year (IRS Topic 409).
"""

from dataclasses import dataclass
from datetime import date, timedelta

from nestegg.core.validation import calendar_date, finite_number


@dataclass
class Lot:
    acquired: date
    shares: float
    basis_per_share: float
    label: str = ""

    def __post_init__(self):
        calendar_date(self.acquired, "Lot acquisition date")
        finite_number(self.shares, "Lot shares", 0)
        finite_number(self.basis_per_share, "Lot basis", 0)


@dataclass
class LotSale:
    lot: Lot
    shares: float
    price: float
    sale_date: date

    @property
    def proceeds(self) -> float:
        return self.shares * self.price

    @property
    def gain(self) -> float:
        return self.shares * (self.price - self.lot.basis_per_share)

    @property
    def long_term(self) -> bool:
        return is_long_term(self.lot.acquired, self.sale_date)


@dataclass
class SaleResult:
    sales: list[LotSale]

    @property
    def shares(self) -> float:
        return sum(s.shares for s in self.sales)

    @property
    def proceeds(self) -> float:
        return sum(s.proceeds for s in self.sales)

    @property
    def short_term_gain(self) -> float:
        return sum(s.gain for s in self.sales if not s.long_term)

    @property
    def long_term_gain(self) -> float:
        return sum(s.gain for s in self.sales if s.long_term)


def one_year_after(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # Feb 29
        return d.replace(year=d.year + 1, day=28) + timedelta(days=1)


def is_long_term(acquired: date, sold: date) -> bool:
    return sold > one_year_after(acquired)


LOT_METHODS = {
    "fifo": "oldest shares first",
    "lifo": "newest shares first",
    "hifo": "highest basis first (usually smallest gain)",
    "lofo": "lowest basis first (usually largest gain)",
}


def order_lots(lots: list[Lot], method: str) -> list[Lot]:
    keys = {
        "fifo": lambda lot: lot.acquired,
        "lifo": lambda lot: lot.acquired,
        "hifo": lambda lot: lot.basis_per_share,
        "lofo": lambda lot: lot.basis_per_share,
    }
    if method not in keys:
        raise ValueError(f"lot method must be one of {list(LOT_METHODS)}")
    return sorted(lots, key=keys[method], reverse=method in ("lifo", "hifo"))


def sell(
    lots: list[Lot], shares: float, price: float, sale_date: date, method: str = "hifo"
) -> SaleResult:
    finite_number(shares, "Sale shares", 0)
    finite_number(price, "Sale price", 0)
    calendar_date(sale_date, "Sale date")
    if any(lot.acquired > sale_date for lot in lots):
        raise ValueError("Sale date cannot precede lot acquisition")
    available = sum(lot.shares for lot in lots)
    if shares > available + 1e-9:
        raise ValueError(f"Cannot sell {shares} shares; only {available} held")
    remaining = shares
    sales = []
    for lot in order_lots(lots, method):
        if remaining <= 0:
            break
        n = min(lot.shares, remaining)
        sales.append(LotSale(lot, n, price, sale_date))
        remaining -= n
    return SaleResult(sales)
