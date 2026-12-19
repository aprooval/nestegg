"""Solve portfolio-funded spending and taxes together, without path-level loops."""

from dataclasses import dataclass

import numpy as np

from .ledger import HSA, ROTH, TAXABLE, TRADITIONAL, Ledger
from .taxes import liability


@dataclass
class Withdrawal:
    delivered: np.ndarray
    taxes: np.ndarray
    magi: np.ndarray
    loss_carry: np.ndarray
    ca_loss_carry: np.ndarray
    withdrawn: np.ndarray
    reinvested: np.ndarray
    unpaid_tax: np.ndarray


def fund_retirement(
    ledger: Ledger,
    *,
    spending,
    healthcare,
    rmd,
    social_security,
    surcharge,
    dividends,
    treasury_interest,
    realized_gains,
    ca_hsa_income,
    ca_hsa_gains,
    loss_carry,
    ca_loss_carry,
    age,
    year,
    index,
    weight,
    ordinary_before=0,
    benefit_cash=None,
):
    """RMD → qualified HSA → taxable → traditional → Roth → nonmedical HSA (65+).

    Capital-loss carryovers are positive amounts, independent by jurisdiction.
    CA HSA capital gains join taxable gains before applying the $3k loss cap.
    All sales use proportional pooled basis and assumed long-term treatment.
    """
    paths = ledger.values.shape[0]
    zero = np.zeros(paths)
    rmd_paid, _ = ledger.sell(TRADITIONAL, rmd)
    medical_paid, medical_gain = ledger.sell(HSA, np.minimum(healthcare, spending))
    balances = ledger.values.sum(axis=2)
    gain_fraction = np.divide(
        (ledger.values - ledger.basis).sum(axis=2),
        balances,
        out=np.zeros_like(balances),
        where=balances > 0,
    )
    cash = rmd_paid + medical_paid + (social_security if benefit_cash is None else benefit_cash)
    maximum = balances[:, TAXABLE] + balances[:, TRADITIONAL] + balances[:, ROTH]
    if age >= 65:
        maximum += balances[:, HSA]

    def evaluate(amount):
        left = amount.copy()
        draws = np.zeros_like(balances)
        for account in (TAXABLE, TRADITIONAL, ROTH, HSA):
            if account == HSA and age < 65:
                continue
            draws[:, account] = np.minimum(left, balances[:, account])
            left -= draws[:, account]
        taxable_gains = realized_gains + draws[:, TAXABLE] * gain_fraction[:, TAXABLE]
        fed_net = taxable_gains - loss_carry
        ca_net = (
            taxable_gains
            + ca_hsa_gains
            + medical_gain
            + draws[:, HSA] * gain_fraction[:, HSA]
            - ca_loss_carry
        )
        fed_allowed = np.maximum(fed_net, -3000)
        ca_allowed = np.maximum(ca_net, -3000)
        # Nonmedical HSA distributions after 65 are federally ordinary income;
        # CA taxes investment gains, not the distribution of already-taxed basis.
        ordinary = ordinary_before + rmd_paid + draws[:, TRADITIONAL] + draws[:, HSA]
        tax = liability(
            ordinary=ordinary,
            gains=fed_allowed,
            qualified_dividends=dividends,
            treasury_interest=treasury_interest,
            ca_hsa_income=ca_hsa_income + ca_allowed - fed_allowed - draws[:, HSA],
            social_security=social_security,
            age=age,
            year=year,
            index=index,
        )
        net = cash + amount - tax.total - surcharge
        return net, draws, tax, np.maximum(0, -fed_net - 3000), np.maximum(0, -ca_net - 3000)

    # Bisection handles ordinary taxes, preferential gains, NIIT, SS taxation,
    # RMD excess, and all account exhaustion points. No guessed effective rate.
    lower, upper = zero.copy(), maximum.copy()
    for _ in range(36):
        midpoint = (lower + upper) * 0.5
        net, _, _, _, _ = evaluate(midpoint)
        needs_more = net < spending
        lower = np.where(needs_more, midpoint, lower)
        upper = np.where(needs_more, upper, midpoint)
    amount = upper
    net_at_zero = evaluate(zero)[0]
    amount = np.where(net_at_zero >= spending, 0, amount)
    net, draws, tax, carry, ca_carry = evaluate(amount)
    for account in (TAXABLE, TRADITIONAL, ROTH, HSA):
        ledger.sell(account, draws[:, account])
    excess = np.maximum(0, net - spending)
    ledger.buy(TAXABLE, excess, weight)
    return Withdrawal(
        np.minimum(spending, np.maximum(0, net)),
        tax.total + surcharge,
        tax.magi,
        carry,
        ca_carry,
        rmd_paid + medical_paid + amount,
        excess,
        np.maximum(0, -net),
    )
