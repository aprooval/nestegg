from datetime import date

import pytest

from nestegg.core import BracketSchedule, FilingStatus
from nestegg.tax import SalePlan, estimate
from nestegg.tax.federal import preferential_tax
from nestegg.tax.income import net_capital
from nestegg.tax.lots import Lot, is_long_term, sell
from nestegg.tax.params import load_params, schedule
from nestegg.tax.profile import Profile, RSUVest

FED = load_params("federal", 2026)
CA = load_params("california", 2026)


# --- Parameter files reproduce the published tables -------------------------

@pytest.mark.parametrize("income,expected", [
    (12400, 1240), (50400, 5800), (105700, 17966), (201775, 41024), (256225, 58448), (640600, 192979.25),
])
def test_federal_single_matches_rev_proc(income, expected):
    assert schedule(FED, FilingStatus.SINGLE).tax(income) == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize("income,expected", [(100800, 11600), (403550, 82048), (768700, 206583.50)])
def test_federal_mfj_matches_rev_proc(income, expected):
    assert schedule(FED, FilingStatus.MFJ).tax(income) == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize("income,expected", [(75197, 3310.88), (384109, 32039.70), (768213, 74675.27)])
def test_california_single_matches_ftb(income, expected):
    assert schedule(CA, FilingStatus.SINGLE).tax(income) == pytest.approx(expected, abs=0.05)


@pytest.mark.parametrize("income,expected", [(150394, 6621.76), (1536426, 149350.54)])
def test_california_mfj_matches_ftb(income, expected):
    assert schedule(CA, FilingStatus.MFJ).tax(income) == pytest.approx(expected, abs=0.05)


def test_amt_exemption_fully_phased_out_where_rev_proc_says():
    a = FED["amt"]
    for fs, complete in [("single", 680200), ("mfj", 1280400), ("mfs", 640200)]:
        assert a["phaseout_start"][fs] + a["exemption"][fs] / a["phaseout_rate"] == complete


# --- Building blocks ---------------------------------------------------------

def test_bracket_marginal_rate():
    s = BracketSchedule([[0, 0.1], [100, 0.2]])
    assert s.marginal_rate(50) == 0.1 and s.marginal_rate(150) == 0.2
    assert s.tax(150) == pytest.approx(20)


def test_holding_period_is_more_than_one_year():
    assert not is_long_term(date(2025, 3, 1), date(2026, 3, 1))
    assert is_long_term(date(2025, 3, 1), date(2026, 3, 2))
    assert is_long_term(date(2024, 2, 29), date(2025, 3, 2))


def test_capital_loss_limited():
    c = net_capital(-10000, 2000, 3000)
    assert c.allowed == -3000 and c.carryover == -5000 and c.net_capital_gain == 0


def test_net_capital_gain_reduced_by_short_term_loss():
    assert net_capital(-1000, 5000, 3000).net_capital_gain == 4000


def test_preferential_tax_zero_bracket():
    sched = schedule(FED, FilingStatus.SINGLE)
    # 40k of LTCG and nothing else: entirely in the 0% band
    assert preferential_tax(40000, 40000, sched, 49450, 545500) == 0


def test_lot_methods():
    lots = [Lot(date(2025, 1, 1), 10, 50), Lot(date(2026, 1, 1), 10, 100)]
    hifo = sell(lots, 10, 80, date(2026, 6, 1), "hifo")
    assert hifo.short_term_gain == -200 and hifo.long_term_gain == 0
    fifo = sell(lots, 10, 80, date(2026, 6, 1), "fifo")
    assert fifo.long_term_gain == 300
    with pytest.raises(ValueError):
        sell(lots, 21, 80, date(2026, 6, 1))


# --- End to end --------------------------------------------------------------

def _profile(**kw):
    base = dict(
        tax_year=2026, filing_status=FilingStatus.SINGLE, salary_and_bonus=200000,
        rsu_vests=[RSUVest(date(2026, 3, 1), 100, 100.0)],
        lots=[Lot(date(2026, 3, 1), 100, 100.0)],
    )
    base.update(kw)
    return Profile(**base)


def test_rsu_vest_is_wage_income():
    e = estimate(_profile())
    assert e.federal.agi == 210000


def test_selling_at_vest_price_adds_no_tax():
    p = _profile()
    assert estimate(p, SalePlan(100, 100.0, date(2026, 6, 1))).total_income_tax == pytest.approx(
        estimate(p).total_income_tax
    )


def test_short_term_gain_taxed_at_ordinary_plus_ca_rate():
    p = _profile()
    delta = (
        estimate(p, SalePlan(100, 110.0, date(2026, 6, 1))).total_income_tax - estimate(p).total_income_tax
    )
    # $1,000 gain: 24% federal + 9.3% CA (+3.8% NIIT once AGI > 200k)
    assert delta == pytest.approx(1000 * (0.24 + 0.093 + 0.038), abs=1)


def test_iso_bargain_element_triggers_federal_amt():
    e = estimate(_profile(iso_bargain_element=200000))
    assert e.federal.amt > 0


def test_ca_amt_uses_flat_7_percent():
    e = estimate(_profile(iso_bargain_element=500000))
    c = e.california
    assert c.tentative_minimum_tax == pytest.approx(0.07 * (c.amti - c.amt_exemption))
    assert c.amt > 0
