from dataclasses import replace
from datetime import date

import pytest

from nestegg.cli import main
from nestegg.core import FilingStatus
from nestegg.tax import SalePlan, estimate
from nestegg.tax.lots import Lot, sell
from nestegg.tax.profile import Profile, load_profile


@pytest.mark.parametrize("section", ["incomes", "payment", "deduction"])
def test_misspelled_profile_sections_fail(tmp_path, section):
    path = tmp_path / "profile.toml"
    path.write_text(
        f'tax_year = 2026\nfiling_status = "single"\n[{section}]\nsalary_and_bonus = 200000\n'
    )
    with pytest.raises(ValueError, match="Unknown fields"):
        load_profile(path)


@pytest.mark.parametrize(
    "section,field",
    [("income", "salary_and_bouns"), ("payments", "salary_and_bonus"), ("sale", "prcie")],
)
def test_unknown_or_misplaced_fields_fail(tmp_path, section, field):
    path = tmp_path / "profile.toml"
    path.write_text(f'tax_year = 2026\nfiling_status = "single"\n[{section}]\n{field} = 100\n')
    with pytest.raises(ValueError, match="Unknown fields"):
        load_profile(path)


@pytest.mark.parametrize(
    "changes",
    [
        {"deduction_method": "typo"},
        {"default_lot_method": "typo"},
        {"salary_and_bonus": float("nan")},
        {"taxable_interest": float("inf")},
        {"salary_and_bonus": -1},
        {"salary_and_bonus": True},
        {"qualified_dividends": 1},
        {"dependents": -1},
        {"pretax_401k": 1},
        {"default_sale_date": date(2025, 1, 1)},
    ],
)
def test_invalid_tax_domain_inputs_fail(changes):
    with pytest.raises(ValueError):
        Profile(tax_year=2026, filing_status=FilingStatus.SINGLE, **changes)


@pytest.mark.parametrize("shares,price", [(-1, 50), (1, -1), (float("nan"), 50), (1, float("inf"))])
def test_invalid_sales_fail_at_construction_and_public_sale_boundary(shares, price):
    with pytest.raises(ValueError):
        SalePlan(shares, price, date(2026, 6, 1))
    with pytest.raises(ValueError):
        sell([Lot(date(2025, 1, 1), 10, 50)], shares, price, date(2026, 6, 1))


def test_sale_dates_do_not_silently_cross_tax_year_or_acquisition():
    profile = load_profile("profiles/example_2026.toml")
    with pytest.raises(ValueError, match="tax_year"):
        estimate(profile, SalePlan(1, 100, date(2027, 1, 1)))
    with pytest.raises(ValueError, match="acquisition"):
        sell(profile.lots, 1, 100, date(2025, 1, 1))


@pytest.mark.parametrize("step", ["0", "-1", "nan", "inf", "0.000000001"])
def test_invalid_sweep_is_rejected_before_any_output(step, capsys):
    with pytest.raises(ValueError):
        main(["tax", "sweep", "--profile", "profiles/example_2026.toml", "--step", step])
    assert not capsys.readouterr().out


def test_valid_zero_price_and_capital_losses_are_preserved():
    profile = load_profile("profiles/example_2026.toml")
    result = estimate(
        replace(profile, realized_long_term_gains=-1000), SalePlan(1, 0, date(2026, 11, 15))
    )
    assert result.sale.proceeds == 0
    assert result.sale.short_term_gain < 0


@pytest.mark.parametrize("value", [True, False])
def test_boolean_source_numbers_fail_instead_of_becoming_dollars(value):
    from nestegg.accounts import number

    with pytest.raises(ValueError, match="booleans"):
        number(value)
    assert number("0") == 0
    assert number("123.45") == 123.45


def test_duplicate_account_ids_fail_before_classification_or_totals():
    from nestegg.accounts import normalize_accounts

    snapshot = {
        "accounts": {
            "accounts": [
                {"id": "same", "name": "Roth", "type": "Roth IRA", "balance": 100},
                {"id": "same", "name": "Traditional", "type": "401k", "balance": 100},
            ],
            "total_asset_balance": 200,
            "total_liabilities_balance": 0,
            "total_balance": 200,
        }
    }
    with pytest.raises(ValueError, match="unique"):
        normalize_accounts(snapshot)
