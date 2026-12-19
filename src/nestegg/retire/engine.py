"""Pure, vectorized annual retirement simulation; no UI, disk, or network access."""

from dataclasses import dataclass
from datetime import date

import numpy as np

from .history import sample_history
from .inputs import Portfolio
from .ledger import HSA, ROTH, TAXABLE, TRADITIONAL, Ledger
from .policy import contributions, medicare_surcharge, required_distribution, stock_weight
from .scenario import Scenario
from .taxes import liability
from .withdrawals import fund_retirement


def guardrail(discretionary_fraction, withdrawal_rate, initial_rate):
    high = withdrawal_rate > 1.2 * initial_rate
    low = withdrawal_rate < 0.8 * initial_rate
    return np.clip(
        np.where(
            high,
            discretionary_fraction * 0.9,
            np.where(low, discretionary_fraction * 1.1, discretionary_fraction),
        ),
        0.5,
        1,
    )


def _spend(ledger, budget, medical, rmd, benefits, weight, age):
    """Midyear spending; annual taxes settle after second-half investment income."""
    draws = np.zeros_like(ledger.values.sum(axis=2))
    draws[:, TRADITIONAL], _ = ledger.sell(TRADITIONAL, rmd)
    draws[:, HSA], hsa_gain = ledger.sell(HSA, np.minimum(medical, budget))
    cash = draws[:, TRADITIONAL] + draws[:, HSA] + benefits
    short = np.maximum(0, budget - cash)
    taxable_gain = np.zeros_like(budget)
    nonmedical_hsa = np.zeros_like(budget)
    for account in (TAXABLE, TRADITIONAL, ROTH, HSA):
        if account == HSA and age < 65:
            continue
        paid, gains = ledger.sell(account, short)
        draws[:, account] += paid
        if account == TAXABLE:
            taxable_gain += gains
        if account == HSA:
            nonmedical_hsa += paid
            hsa_gain += gains
        short -= paid
        cash += paid
    excess = np.maximum(0, cash - budget)
    ledger.buy(TAXABLE, excess, weight)
    return (
        np.minimum(budget, cash),
        draws[:, TRADITIONAL] + nonmedical_hsa,
        taxable_gain,
        hsa_gain,
        nonmedical_hsa,
    )


@dataclass
class Simulation:
    ages: np.ndarray
    wealth: np.ndarray
    spending: np.ndarray
    desired: np.ndarray
    essential: np.ndarray
    taxes: np.ndarray
    cuts: np.ndarray
    first_failure: np.ndarray
    essential_failure: np.ndarray
    scenario: Scenario

    def summary(self, horizon=None):
        horizon = self.scenario.horizon if horizon is None else horizon
        if horizon > self.scenario.horizon or horizon <= self.scenario.retirement_age:
            raise ValueError("Summary horizon must fall within simulated retirement")
        index = horizon - self.scenario.current_age
        start = self.scenario.retirement_age - self.scenario.current_age
        count = self.wealth.shape[0]
        success = self.first_failure >= horizon
        essential = self.essential_failure >= horizon
        # Wilson binomial interval measures MC sampling error, not model accuracy.
        p, z = float(success.mean()), 1.96
        center = (p + z * z / (2 * count)) / (1 + z * z / count)
        radius = (
            z * np.sqrt(p * (1 - p) / count + z * z / (4 * count * count)) / (1 + z * z / count)
        )
        cut = self.cuts[:, start:index]
        return {
            "horizon": horizon,
            "success": p,
            "essential_success": float(essential.mean()),
            "sampling_interval": [float(max(0, center - radius)), float(min(1, center + radius))],
            "full_budget_success": float(
                (
                    (self.spending[:, start:index] + 0.01 >= self.desired[:, start:index]).all(
                        axis=1
                    )
                ).mean()
            ),
            "cut_probability": float((cut > 1e-8).any(axis=1).mean()),
            "mean_cut_years": float((cut > 1e-8).sum(axis=1).mean()),
            "median_max_discretionary_cut": float(np.median(cut.max(axis=1))),
            "terminal_median": float(np.median(self.wealth[:, index])),
            "terminal_p10": float(np.quantile(self.wealth[:, index], 0.1)),
            "retirement_median": float(np.median(self.wealth[:, start])),
            "median_lifetime_tax": float(np.median(self.taxes[:, :index].sum(axis=1))),
            "median_retirement_tax": float(np.median(self.taxes[:, start:index].sum(axis=1))),
            "median_failure_age": float(np.median(self.first_failure[self.first_failure < horizon]))
            if (self.first_failure < horizon).any()
            else None,
        }


def simulate(portfolio: Portfolio, scenario: Scenario, draws=None) -> Simulation:
    """All dollars nominal internally; outputs in snapshot-date purchasing power.

    No working cashflow inference. Contribution amounts and working investment
    taxes are assumed funded from salary, after living/debt expenses. Retirement
    income taxes and Medicare surcharges are funded from the portfolio.
    """
    s = scenario
    start_year = date.fromisoformat(portfolio.as_of).year + 1 if portfolio.as_of else 2027
    if start_year - 1 - s.current_age < 1960:
        raise ValueError("This release supports people born in 1960 or later (RMD age 75)")
    periods = s.horizon - s.current_age
    if draws is None:
        draws = sample_history(s.paths, periods, s.seed, s.block_years)
    draws = np.asarray(draws, dtype=float)
    if (
        draws.ndim != 3
        or not 1 <= draws.shape[0] <= 50_000
        or draws.shape[1:] != (periods, 4)
        or not np.isfinite(draws).all()
        or (draws <= -1).any()
    ):
        raise ValueError(
            "Draws must have shape [paths, years, stock/bond/cash/inflation], finite and > -100%"
        )
    n = draws.shape[0]
    ledger = Ledger.start(portfolio, s, stock_weight(s.current_age, s.retirement_age), n)
    wealth = np.zeros((n, periods + 1))
    wealth[:, 0] = ledger.total
    spending, taxes, cuts = (np.zeros((n, periods)) for _ in range(3))
    desired, essential = np.zeros(periods), np.zeros(periods)
    magi = np.zeros((n, 2))
    price = np.ones(n)
    loss_carry, ca_loss_carry = np.zeros(n), np.zeros(n)
    first_failure = np.full(n, s.horizon)
    essential_failure = np.full(n, s.horizon)
    discretion = np.ones(n)
    initial_rate = np.zeros(n)
    prior_salary = np.full(n, s.salary)
    zero = np.zeros(n)

    for t, age in enumerate(range(s.current_age, s.horizon)):
        year = start_year + t
        weight = stock_weight(age, s.retirement_age)
        previous_traditional = ledger.values[:, TRADITIONAL].sum(axis=1).copy()
        realized, hsa_realized = ledger.rebalance(weight)
        returns = draws[:, t, :2]
        # Income yields are separate explicit approximations, not extra returns.
        yields = np.broadcast_to([s.equity_dividend_yield, s.bond_income_yield], (n, 2))
        first_income = ledger.grow(returns, yields, s.annual_fee)
        mid_price = price * np.sqrt(1 + draws[:, t, 3])
        retirement = age >= s.retirement_age
        ordinary = zero.copy()
        nonmedical = zero.copy()
        benefits = np.full(n, s.social_security if age >= s.social_security_age else 0) * mid_price
        if not retirement:
            # Pooled traditional assets include IRAs: do not assume a working-plan
            # exception from RMDs. Reinvest distributions and benefits while working.
            rmd_paid, _ = ledger.sell(TRADITIONAL, required_distribution(previous_traditional, age))
            ledger.buy(TAXABLE, rmd_paid + benefits, weight)
            trad, roth, hsa, deduction, salary = contributions(
                s, age, year, mid_price, prior_salary
            )
            ledger.buy(TRADITIONAL, trad, weight)
            ledger.buy(ROTH, roth, weight)
            ledger.buy(HSA, hsa, weight)
            ledger.buy(TAXABLE, np.full(n, 12 * s.monthly_taxable) * mid_price, weight)
            employment_income = salary - deduction - np.maximum(0, hsa - s.employer_hsa * mid_price)
            ordinary = employment_income + rmd_paid
            prior_salary = salary
        else:
            healthcare_real = s.healthcare * (1 + s.healthcare_real_growth) ** (
                age - s.retirement_age
            )
            health_extra = healthcare_real - s.healthcare
            major = sum(e.amount for e in s.expenses if e.age <= age < e.age + e.years)
            base = s.annual_spending
            if age == s.retirement_age:
                initial_rate = np.divide(
                    np.maximum(0, base * mid_price - benefits),
                    ledger.total,
                    out=np.full(n, np.inf),
                    where=ledger.total > 0,
                )
            elif s.spending_policy == "flexible":
                target = (
                    base * s.essential_fraction + base * (1 - s.essential_fraction) * discretion
                ) * mid_price
                rate = np.divide(
                    np.maximum(0, target - benefits),
                    ledger.total,
                    out=np.full(n, np.inf),
                    where=ledger.total > 0,
                )
                discretion = guardrail(discretion, rate, initial_rate)
            desired[t] = base + health_extra + major
            essential[t] = base * s.essential_fraction + health_extra + major
            budget = (essential[t] + base * (1 - s.essential_fraction) * discretion) * mid_price
            paid, ordinary, gained, hsa_gain, nonmedical = _spend(
                ledger,
                budget,
                np.full(n, healthcare_real * s.hsa_qualified_fraction) * mid_price,
                required_distribution(previous_traditional, age),
                benefits,
                weight,
                age,
            )
            realized += gained
            hsa_realized += hsa_gain
            cuts[:, t] = 1 - discretion

        second_income = ledger.grow(returns, yields, s.annual_fee)
        income = first_income + second_income
        dividends = income[:, TAXABLE, 0]
        treasury = income[:, TAXABLE, 1]
        hsa_dividends = income[:, HSA, 0]  # Treasury interest exempt in CA.
        if retirement:
            lookback = magi[:, t % 2] if t >= 2 else np.full(n, s.salary)
            surcharge = medicare_surcharge(lookback, price) if age >= 65 else zero
            settlement = fund_retirement(
                ledger,
                spending=zero,
                healthcare=zero,
                rmd=zero,
                social_security=benefits,
                surcharge=surcharge,
                dividends=dividends,
                treasury_interest=treasury,
                realized_gains=realized,
                ca_hsa_income=hsa_dividends - nonmedical,
                ca_hsa_gains=hsa_realized,
                loss_carry=loss_carry,
                ca_loss_carry=ca_loss_carry,
                age=age,
                year=year,
                index=price,
                weight=weight,
                ordinary_before=ordinary,
                benefit_cash=zero,
            )
            loss_carry, ca_loss_carry = settlement.loss_carry, settlement.ca_loss_carry
            spending[:, t] = np.maximum(0, paid - settlement.unpaid_tax) / mid_price
            taxes[:, t] = settlement.taxes / mid_price
            magi[:, t % 2] = settlement.magi
            unmet = spending[:, t] + 0.01 < budget / mid_price
            essential_unmet = spending[:, t] + 0.01 < essential[t]
            first_failure = np.where(unmet & (first_failure == s.horizon), age, first_failure)
            essential_failure = np.where(
                essential_unmet & (essential_failure == s.horizon), age, essential_failure
            )
        else:
            fed_net = realized - loss_carry
            ca_net = realized + hsa_realized - ca_loss_carry
            fed_allowed, ca_allowed = np.maximum(fed_net, -3000), np.maximum(ca_net, -3000)
            hsa_addback = (
                hsa  # Federal employee + employer contribution exclusion; no CA exclusion.
            )
            tax = liability(
                ordinary=ordinary,
                gains=fed_allowed,
                qualified_dividends=dividends,
                treasury_interest=treasury,
                ca_hsa_income=hsa_dividends + hsa_addback + ca_allowed - fed_allowed,
                social_security=benefits,
                age=age,
                year=year,
                index=price,
            )
            base_tax = liability(
                ordinary=employment_income,
                gains=zero,
                qualified_dividends=zero,
                treasury_interest=zero,
                ca_hsa_income=hsa_addback,
                social_security=zero,
                age=age,
                year=year,
                index=price,
            )
            taxes[:, t] = (tax.total - base_tax.total) / mid_price
            magi[:, t % 2] = tax.magi
            loss_carry, ca_loss_carry = (
                np.maximum(0, -fed_net - 3000),
                np.maximum(0, -ca_net - 3000),
            )
        price *= 1 + draws[:, t, 3]
        wealth[:, t + 1] = ledger.total / price

    return Simulation(
        np.arange(s.current_age, s.horizon + 1),
        wealth,
        spending,
        np.broadcast_to(desired, (n, periods)),
        np.broadcast_to(essential, (n, periods)),
        taxes,
        cuts,
        first_failure,
        essential_failure,
        s,
    )
