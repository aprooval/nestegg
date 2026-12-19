from dataclasses import replace

import pytest

np = pytest.importorskip("numpy")

from nestegg.core import FilingStatus
from nestegg.retire.inputs import Portfolio
from nestegg.retire.ledger import TAXABLE, Ledger
from nestegg.retire.policy import contributions, required_distribution, stock_weight
from nestegg.retire.scenario import Scenario
from nestegg.retire.taxes import liability, taxable_social_security
from nestegg.retire.withdrawals import fund_retirement
from nestegg.tax.engine import estimate
from nestegg.tax.profile import Profile


@pytest.mark.parametrize(
    "income",
    [
        0,
        16_100,
        49_449,
        49_450,
        49_451,
        95_902,
        200_000,
        244_500,
        260_777,
        260_778,
        260_779,
        359_634,
        500_000,
        545_500,
        680_200,
        1_000_000,
    ],
)
@pytest.mark.parametrize(
    "gain,dividend",
    [(-3000, 0), (0, 0), (49_450, 2000), (90_100, 0), (545_500, 0), (1_000_000, 5000)],
)
def test_retirement_tax_matches_existing_engine_for_shared_rules(income, gain, dividend):
    p = Profile(
        tax_year=2026,
        filing_status=FilingStatus.SINGLE,
        other_ordinary_income=income,
        realized_long_term_gains=gain,
        ordinary_dividends=dividend,
        qualified_dividends=dividend,
    )
    expected = estimate(p)
    actual = liability(
        ordinary=np.array([income]),
        gains=np.array([gain]),
        qualified_dividends=np.array([dividend]),
        treasury_interest=0,
        ca_hsa_income=0,
        social_security=0,
        age=60,
        year=2026,
        index=1,
    )
    assert actual.federal[0] == pytest.approx(expected.federal.income_tax, abs=0.01)
    assert actual.california[0] == pytest.approx(expected.california.income_tax, abs=0.01)


def test_dividends_are_not_added_twice_and_reinvestment_changes_basis():
    scenario = Scenario(salary=100_000)
    ledger = Ledger.start(Portfolio(taxable=1000), scenario, 1, 1)
    income = ledger.grow(np.array([[0.10, 0]]), np.array([[0.02, 0]]), 0, fraction=1)
    assert ledger.total[0] == pytest.approx(1100)
    assert ledger.basis[0, TAXABLE].sum() == pytest.approx(1020)
    assert income[0, TAXABLE].sum() == pytest.approx(20)
    paid, gain = ledger.sell(TAXABLE, np.array([550.0]))
    assert paid[0] == 550 and gain[0] == pytest.approx(40)
    assert ledger.basis[0, TAXABLE].sum() == pytest.approx(510)


def test_rebalancing_realizes_only_sold_gains_and_conserves_assets():
    ledger = Ledger.start(Portfolio(taxable=1000, hsa=100), Scenario(salary=100_000), 0.5, 1)
    ledger.values[:, :, 0] *= 2
    before = ledger.total.copy()
    gain, hsa_gain = ledger.rebalance(0.5)
    np.testing.assert_allclose(ledger.total, before)
    assert gain[0] == 125 and hsa_gain[0] == 12.5
    assert ledger.basis[0, TAXABLE].sum() == 1125


def test_hsa_ca_earnings_taxed_while_qualified_federal_distribution_is_exempt():
    baseline = liability(
        ordinary=np.array([50_000.0]),
        gains=0,
        qualified_dividends=0,
        treasury_interest=0,
        ca_hsa_income=0,
        social_security=0,
        age=65,
        year=2027,
        index=1,
    )
    earnings = liability(
        ordinary=np.array([50_000.0]),
        gains=0,
        qualified_dividends=0,
        treasury_interest=0,
        ca_hsa_income=1000,
        social_security=0,
        age=65,
        year=2027,
        index=1,
    )
    assert earnings.federal[0] == baseline.federal[0]
    assert earnings.california[0] > baseline.california[0]


def test_social_security_and_fixed_niit_threshold():
    assert taxable_social_security(0, 20_000) == 0
    assert taxable_social_security(100_000, 20_000) == 17_000
    taxes = liability(
        ordinary=np.array([300_000.0]),
        gains=0,
        qualified_dividends=0,
        treasury_interest=0,
        ca_hsa_income=0,
        social_security=20_000,
        age=70,
        year=2050,
        index=2,
    )
    assert taxes.magi[0] == 317_000


def test_published_limits_match_cap_and_roth_catchup():
    scenario = Scenario(salary=200_000)
    traditional, roth, hsa, deduction, _salary = contributions(
        scenario, 55, 2027, np.ones(1), np.array([200_000])
    )
    assert traditional[0] == 25_500 + 6000
    assert roth[0] == 8500
    assert hsa[0] == 5500
    assert deduction[0] == 25_500
    low = contributions(replace(scenario, salary=10_000), 55, 2027, np.ones(1), np.array([10_000]))
    assert low[0][0] + low[1][0] <= 10_000
    very_high = contributions(
        replace(scenario, salary=1_000_000), 40, 2027, np.ones(1), np.array([1_000_000])
    )
    assert very_high[0][0] == 25_500 + 0.03 * 375_000


def test_glide_path_and_rmd_age75():
    assert [stock_weight(a, 65) for a in (32, 40, 65, 72, 100)] == [0.9, 0.9, 0.5, 0.3, 0.3]
    assert required_distribution(np.array([246_000.0]), 74)[0] == 0
    assert required_distribution(np.array([246_000.0]), 75)[0] == 10_000


def funding(ledger, spending, medical=0, rmd=0, age=65):
    z = np.zeros(ledger.values.shape[0])
    return fund_retirement(
        ledger,
        spending=np.full_like(z, spending),
        healthcare=np.full_like(z, medical),
        rmd=np.full_like(z, rmd),
        social_security=z,
        surcharge=z,
        dividends=z,
        treasury_interest=z,
        realized_gains=z,
        ca_hsa_income=z,
        ca_hsa_gains=z,
        loss_carry=z,
        ca_loss_carry=z,
        age=age,
        year=2027,
        index=np.ones_like(z),
        weight=0.5,
    )


def test_withdrawals_pay_taxes_and_preserve_cash_identity():
    ledger = Ledger.start(Portfolio(traditional=1_000_000), Scenario(salary=100_000), 0.5, 1)
    funded = funding(ledger, 100_000)
    assert funded.delivered[0] == pytest.approx(100_000, abs=0.01)
    assert funded.taxes[0] > 20_000
    assert ledger.total[0] + funded.delivered[0] + funded.taxes[0] == pytest.approx(
        1_000_000, abs=0.01
    )


def test_rmd_surplus_reinvested_and_hsa_is_available_after_65():
    ledger = Ledger.start(Portfolio(traditional=1_000_000), Scenario(salary=100_000), 0.5, 1)
    funded = funding(ledger, 1000, rmd=100_000, age=75)
    assert funded.reinvested[0] > 70_000
    assert ledger.values[:, TAXABLE].sum() == funded.reinvested[0]
    assert ledger.total[0] + funded.delivered[0] + funded.taxes[0] == pytest.approx(
        1_000_000, abs=0.01
    )
    ledger = Ledger.start(Portfolio(hsa=100_000), Scenario(salary=100_000), 0.5, 1)
    funded = funding(ledger, 20_000, medical=10_000)
    assert funded.delivered[0] == pytest.approx(20_000, abs=0.01)


def test_exhausted_portfolio_reports_actual_shortfall():
    ledger = Ledger.start(Portfolio(roth=100), Scenario(salary=100_000), 0.5, 1)
    funded = funding(ledger, 100_000)
    assert funded.delivered[0] == pytest.approx(100)
    assert ledger.total[0] == pytest.approx(0, abs=0.001)


def test_financial_array_arguments_cannot_be_passed_positionally():
    with pytest.raises(TypeError, match="positional"):
        liability(100_000, 0, 0, 0, 0, 0, 65, 2027, 1)
    with pytest.raises(TypeError, match="positional"):
        fund_retirement(None, 100_000)


def test_projection_tables_are_separate_from_annual_and_contribution_tables():
    from nestegg.retire.policy import policy
    from nestegg.tax.params import load_params, retirement_federal_params

    annual = load_params("federal", 2026)
    future = retirement_federal_params(2027)
    assert annual["standard_deduction"]["single"] == 16_100
    assert future["standard_deduction"]["single"] == 16_600
    assert future["niit"] == annual["niit"]
    assert "federal_2027" not in policy()
    with pytest.raises(ValueError, match="2026"):
        retirement_federal_params(2025)
