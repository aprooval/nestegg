from dataclasses import replace

import pytest

np = pytest.importorskip("numpy")

from nestegg.retire.engine import guardrail, simulate
from nestegg.retire.inputs import Portfolio
from nestegg.retire.scenario import Expense, Scenario


def settings(**changes):
    return replace(
        Scenario(
            salary=100_000,
            current_age=64,
            retirement_age=65,
            horizon=70,
            paths=2,
            annual_spending=20_000,
            healthcare=0,
            employer_match=0,
            monthly_taxable=0,
            hsa_eligible=False,
            annual_fee=0,
            equity_dividend_yield=0,
            bond_income_yield=0,
        ),
        **changes,
    )


def test_zero_return_projection_has_hand_calculable_cash_flows():
    s = settings()
    result = simulate(Portfolio(roth=1_000_000), s, np.zeros((2, 6, 4)))
    # 2027 age64 contribution is $25,500 + $8,500 catch-up (salary below Roth threshold).
    assert result.wealth[0, 1] == 1_034_000
    assert result.spending[0, 1:].tolist() == pytest.approx([20_000] * 5)
    # Retiree income includes some traditional distributions only after Roth draw
    # ordering reaches them: traditional first, with a standard deduction.
    assert result.wealth[0, -1] == pytest.approx(934_000 - result.taxes[0].sum(), abs=0.01)
    assert result.summary()["success"] == 1
    assert result.summary()["full_budget_success"] == 1


def test_reproducibility_and_matching_paths_do_not_mutate_draws():
    s = settings(paths=20)
    p = Portfolio(roth=100_000)
    first, second = simulate(p, s), simulate(p, s)
    np.testing.assert_array_equal(first.wealth, second.wealth)
    assert first.summary() == second.summary()


def test_essential_success_distinct_from_full_budget_and_depletion():
    s = settings(annual_spending=100_000)
    result = simulate(Portfolio(roth=10_000), s, np.zeros((2, 6, 4)))
    assert result.summary()["success"] == 0
    assert result.summary()["essential_success"] == 0
    assert result.wealth.min() >= -1e-8
    assert result.summary()["median_failure_age"] == 65


def test_guardrails_respect_floor_and_restore_only_to_original_budget():
    fraction = np.ones(1)
    for _ in range(20):
        fraction = guardrail(fraction, np.array([0.10]), np.array([0.04]))
    assert fraction[0] == 0.5
    for _ in range(20):
        fraction = guardrail(fraction, np.array([0.01]), np.array([0.04]))
    assert fraction[0] == 1


def test_healthcare_is_inside_baseline_and_major_expense_added_once():
    s = settings(
        healthcare=7000, healthcare_real_growth=0, expenses=(Expense(age=67, amount=10_000),)
    )
    result = simulate(Portfolio(roth=2_000_000), s, np.zeros((2, 6, 4)))
    assert result.desired[0, 1] == 20_000
    assert result.desired[0, 3] == 30_000
    assert result.desired[0, 4] == 20_000
    assert result.essential[0, 1] == 14_000


def test_year_end_income_tax_settlement_is_not_omitted():
    s = settings(bond_income_yield=0.06, equity_dividend_yield=0.04)
    result = simulate(Portfolio(taxable=1_000_000), s, np.zeros((2, 6, 4)))
    assert result.taxes[0, 1] > 0
    assert result.wealth[0, -1] < 934_000


def test_invalid_draws_and_unsupported_birth_cohort_fail_at_boundary():
    with pytest.raises(ValueError, match="Draws"):
        simulate(Portfolio(), settings(), np.zeros((0, 6, 4)))
    with pytest.raises(ValueError, match="1960"):
        simulate(Portfolio(as_of="2000-12-31"), settings())


def test_rmds_start_at75_even_if_retirement_is_later():
    s = settings(retirement_age=80, horizon=85)
    result = simulate(Portfolio(traditional=1_000_000), s, np.zeros((2, 21, 4)))
    assert result.taxes[0, 74 - s.current_age] == 0
    assert result.taxes[0, 75 - s.current_age] > 0


def test_claimed_social_security_while_working_is_reinvested_and_taxed():
    s = settings(retirement_age=68, social_security=20_000, social_security_age=65)
    draws = np.zeros((2, 6, 4))
    with_benefits = simulate(Portfolio(roth=1_000_000), s, draws)
    without = simulate(Portfolio(roth=1_000_000), replace(s, social_security=0), draws)
    assert with_benefits.wealth[0, 2] - without.wealth[0, 2] == pytest.approx(20_000)
    assert with_benefits.taxes[0, 1] > without.taxes[0, 1]


def test_deterministic_budgets_share_storage_across_paths():
    result = simulate(Portfolio(roth=100_000), settings(paths=32))
    assert result.desired.shape == result.spending.shape
    assert result.essential.shape == result.spending.shape
    assert result.desired.strides[0] == result.essential.strides[0] == 0


def test_medicare_uses_exactly_two_year_old_magi_after_buffer_wraps(monkeypatch):
    import nestegg.retire.engine as engine
    import nestegg.retire.withdrawals as withdrawals

    original_tax = engine.liability
    original_surcharge = engine.medicare_surcharge
    magi, lookbacks = {}, []

    def record_tax(*args, **kwargs):
        tax = original_tax(*args, **kwargs)
        magi[kwargs["year"]] = tax.magi.copy()
        return tax

    def record_working_tax(*args, **kwargs):
        tax = original_tax(*args, **kwargs)
        magi.setdefault(kwargs["year"], tax.magi.copy())
        return tax

    def record_surcharge(income, index):
        lookbacks.append(income.copy())
        return original_surcharge(income, index)

    monkeypatch.setattr(engine, "liability", record_working_tax)
    monkeypatch.setattr(withdrawals, "liability", record_tax)
    monkeypatch.setattr(engine, "medicare_surcharge", record_surcharge)
    s = settings(paths=3)
    simulate(Portfolio(taxable=1_000_000), s)
    for year, lookback in zip(range(2028, 2033), lookbacks, strict=True):
        expected = np.full(3, s.salary) if year == 2028 else magi[year - 2]
        np.testing.assert_array_equal(lookback, expected)
