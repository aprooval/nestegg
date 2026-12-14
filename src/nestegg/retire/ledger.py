"""Vectorized stock/bond subledgers with proportional pooled cost basis.

Taxable and CA HSA investment gains are realized on sales/rebalancing. Total
returns already contain income; reinvested distributions increase basis without
adding a second return. This is a pooled long-term approximation, not tax lots.
"""

from dataclasses import dataclass

import numpy as np

TAXABLE, TRADITIONAL, ROTH, HSA = range(4)


@dataclass
class Ledger:
    values: np.ndarray  # [path, account, stock/bond]
    basis: np.ndarray  # same shape; used only for taxable and CA HSA

    @classmethod
    def start(cls, portfolio, scenario, weight, paths):
        balances = [portfolio.taxable, portfolio.traditional, portfolio.roth, portfolio.hsa]
        balances[TRADITIONAL if scenario.unknown_tax == "traditional" else ROTH] += (
            portfolio.unresolved
        )
        values = np.broadcast_to(
            np.asarray(balances, dtype=float)[None, :, None] * np.array([weight, 1 - weight]),
            (paths, 4, 2),
        ).copy()
        basis = values.copy()
        basis[:, TAXABLE] *= scenario.taxable_basis_fraction
        basis[:, HSA] *= scenario.hsa_ca_basis_fraction
        return cls(values, basis)

    def buy(self, account, amount, weight):
        addition = np.asarray(amount)[:, None] * np.array([weight, 1 - weight])
        self.values[:, account] += addition
        self.basis[:, account] += addition

    def sell(self, account, amount):
        values = self.values[:, account]
        total = values.sum(axis=1)
        paid = np.minimum(np.maximum(0, amount), total)
        fraction = np.divide(paid, total, out=np.zeros_like(total), where=total > 0)
        sold = values * fraction[:, None]
        basis = self.basis[:, account] * fraction[:, None]
        self.values[:, account] -= sold
        self.basis[:, account] -= basis
        return paid, (sold - basis).sum(axis=1)

    def rebalance(self, weight):
        target = self.values.sum(axis=2)[:, :, None] * np.array([weight, 1 - weight])
        sales = np.maximum(0, self.values - target)
        ratio = np.divide(sales, self.values, out=np.zeros_like(sales), where=self.values > 0)
        removed_basis = self.basis * ratio
        gains = (sales - removed_basis).sum(axis=2)
        self.basis += np.maximum(0, target - self.values) - removed_basis
        self.values = target
        return gains[:, TAXABLE], gains[:, HSA]

    def grow(self, total_returns, income_yields, annual_fee, fraction=0.5):
        gross = np.power(1 + total_returns, fraction) * (1 - annual_fee) ** fraction
        income = self.values * np.asarray(income_yields)[:, None, :] * fraction
        self.values *= gross[:, None, :]
        self.basis += income
        # Return income by account and asset. It is already inside total returns.
        return income

    @property
    def total(self):
        return self.values.sum(axis=(1, 2))
