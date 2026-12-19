import json
from datetime import date

import pytest

from nestegg.accounts import classify, unwrap
from nestegg.dashboard.model import build_dashboard, project
from nestegg.dashboard.report import render_dashboard, write_dashboard


def snapshot(accounts=None, assets=1000, liabilities=-200):
    return {"as_of": "2026-12-13", "source": "test fixture", "accounts": {
        "accounts": accounts if accounts is not None else [
            {"id": "cash", "name": "Checking", "type": "Checking", "balance": 500},
            {"id": "debt", "name": "Loan", "type": "Auto", "balance": -150}],
        "total_asset_balance": assets, "total_liabilities_balance": liabilities,
        "total_balance": assets + liabilities,
        "finicity_excluded": {"hidden_account_count": 2, "institutions": ["Example bank"]}},
        "history": {"snapshots": [{"date": "2025-12-01", "net_worth": 600, "assets_balance": 800, "liabilities_balance": -200},
                                  {"date": "2026-12-13", "net_worth": 799, "assets_balance": 999, "liabilities_balance": -200}]}}


def test_totals_preserve_reported_coverage_and_gaps_are_explicit():
    data = build_dashboard(snapshot())
    assert data["totals"] == {"assets": 1000, "liabilities": 200, "net_worth": 800}
    assert data["coverage"]["asset_gap"] == 500
    assert data["coverage"]["liability_gap"] == 50
    assert data["history"][-1]["net_worth"] == data["totals"]["net_worth"]
    assert data["coverage"]["institutions"] == ["Example bank"]
    assert data["loans"][0]["projection"]["status"] == "missing"


@pytest.mark.parametrize("kind,expected", [("Checking", "cash"), ("Roth IRA", "tax_free"),
    ("401k", "tax_deferred"), ("Brokerage (Taxable)", "after_tax"), ("IRA", "unclassified"),
    ("Health Savings Account (HSA)", "tax_free"), ("HSA", "tax_free")])
def test_category_defaults_leave_ambiguous_types_unclassified(kind, expected):
    assert classify({"name": "Account", "type": kind})[0] == expected


def test_split_retirement_sources_reconcile_without_guessing_company_match():
    raw = snapshot([{"id": "retirement", "name": "Plan", "type": "401k", "balance": 1000,
                    "notes": "Sources\n\n" + json.dumps({"schema": "nestegg.account.v1", "asset_allocations": [
                        {"label": "Roth", "amount": 600, "category": "tax_free"},
                        {"label": "Pre-tax", "amount": 100, "category": "tax_deferred"},
                        {"label": "Match", "amount": 300, "category": "unclassified"}]})}], liabilities=0)
    account = build_dashboard(raw)["accounts"][0]
    assert account["category"] == "mixed"
    assert sum(p["amount"] for p in account["allocations"]) == account["balance"]
    assert account["allocations"][-1]["category"] == "unclassified"
    raw["accounts"]["accounts"][0]["balance"] = 1200
    with pytest.raises(ValueError, match="does not match"):
        build_dashboard(raw)


def test_closed_accounts_only_remain_in_history():
    raw = snapshot([{"id": "old", "name": "Closed loan", "balance": -100, "deactivated_at": "2026-12-13"}], assets=0, liabilities=0)
    raw["history"]["snapshots"] = [{"date": "2026-12-12", "net_worth": -100, "assets_balance": 0, "liabilities_balance": -100}]
    data = build_dashboard(raw)
    assert data["accounts"] == []
    assert data["history"][0]["net_worth"] == -100


def test_monthly_interest_is_on_principal_and_payments_clear_interest_first():
    result = project([{"principal": 1000, "interest": 100, "apr": .12}], 50, date(2026, 1, 31))
    assert result["points"][1] == {"month": 1, "date": "2026-02-28", "balance": 1060}
    assert result["points"][2]["balance"] == 1020
    assert result["status"] == "projected"
    assert result["total_paid"] == pytest.approx(1000 + result["interest_paid"], abs=.01)


def test_biweekly_uses_fourteen_day_intervals_and_daily_simple_interest():
    result = project([{"principal": 1000, "interest": 0, "apr": .052}], 200, date(2026, 1, 1), frequency="biweekly")
    assert result["points"][1]["date"] == "2026-01-15"
    assert result["points"][1]["balance"] == pytest.approx(round(1000 + 1000*.052*14/365-200, 2))
    assert result["periods"] == 6
    assert result["payoff_date"] == "2026-03-26"
    assert result["total_paid"] < 1200


def test_invalid_or_missing_loan_terms_never_generate_a_payoff_date():
    group = [{"principal": 1000, "interest": 0, "apr": None}]
    assert project(group, 100, date(2026, 1, 1))["status"] == "missing"
    assert project(group, None, date(2026, 1, 1))["status"] == "missing"
    group[0]["apr"] = .12
    result = project(group, 5, date(2026, 1, 1), max_months=12)
    assert result["status"] == "not_amortizing" and "payoff_date" not in result


def test_monarch_student_details_are_reconciled_and_quote_is_labeled():
    notes = {"schema": "nestegg.student_loans.v1", "loans": [{"name": "Group A", "principal": 1000,
        "accrued_interest": 100, "apr_percent": 4}], "repayment_options": [
        {"name": "Standard", "payment_type": "fixed", "initial_monthly_payment": 100}]}
    raw = snapshot([{"id": "student", "name": "Student loan", "type": "Student", "balance": -1100,
                     "notes": json.dumps(notes)}], assets=0, liabilities=-1100)
    loan = build_dashboard(raw)["loans"][0]
    assert loan["projection"]["status"] == "projected"
    assert "planning assumption" in loan["payment_source"]
    raw["accounts"]["accounts"][0]["balance"] = -1200
    raw["accounts"]["total_liabilities_balance"] = raw["accounts"]["total_balance"] = -1200
    with pytest.raises(ValueError, match="reconcile"):
        build_dashboard(raw)


def test_output_is_self_contained_and_script_data_is_escaped(tmp_path):
    raw = snapshot()
    raw["accounts"]["accounts"][0]["name"] = '</script><script>alert("unsafe")</script>'
    html = render_dashboard(build_dashboard(raw))
    assert '</script><script>alert' not in html
    assert '\\u003c/script\\u003e' in html
    assert 'src="https://' not in html and 'href="https://' not in html
    assert "__DASHBOARD_DATA__" not in html and "/*__SCRIPT__*/" not in html
    source = tmp_path / "snapshot.json"
    source.write_text(json.dumps(raw))
    output = write_dashboard(source, tmp_path / "report.html")
    assert output.exists() and 'id="assets-title">Assets</h2>' in output.read_text()


def test_mcp_wrappers_supported_and_errors_refused():
    assert unwrap({"structuredContent": {"result": '{"accounts": []}'}}) == {"accounts": []}
    with pytest.raises(ValueError):
        unwrap({"isError": True})


def test_replaced_loan_history_stitches_before_closure_without_false_zero():
    notes = {"schema": "nestegg.student_loans.v1", "replaces_account_id": "old",
             "replacement_date": "2026-12-13", "loans": [{"name": "Group A", "principal": 1000,
             "accrued_interest": 100, "apr_percent": 4}], "repayment_options": [
             {"name": "Standard", "payment_type": "fixed", "initial_monthly_payment": 100}]}
    raw = snapshot([{"id": "new", "name": "Student loan", "type": "Student", "balance": -1100,
                     "notes": json.dumps(notes)}], assets=0, liabilities=-1100)
    raw["account_history"] = {
        "old": {"snapshots": [{"date": "2025-01-01", "balance": -1500},
                               {"date": "2026-12-12", "balance": -1050},
                               {"date": "2026-12-13", "balance": 0}]},
        "new": {"snapshots": [{"date": "2026-12-13", "balance": -1100},
                               {"date": "2027-01-01", "balance": -999}]}}
    loan = build_dashboard(raw)["loans"][0]
    assert [(p["date"], p["balance"]) for p in loan["history"]] == [
        ("2025-01-01", 1500), ("2026-12-12", 1050), ("2026-12-13", 1100)]
    assert loan["history"][-1]["balance"] == loan["projection"]["points"][0]["balance"]
    assert loan["includes_predecessor_history"]


def test_missing_loan_history_is_not_backcast_from_current_terms():
    raw = snapshot()
    loan = build_dashboard(raw)["loans"][0]
    assert loan["history"] == [{"date": "2026-12-13", "balance": 150, "account_id": "debt"}]


def test_loan_history_can_use_unfiltered_per_account_observations():
    raw = snapshot()
    raw["history"]["snapshots"][0]["account_balances"] = [
        {"account_id": "debt", "balance": -300}, {"account_id": "different", "balance": -9999}]
    loan = build_dashboard(raw)["loans"][0]
    assert loan["history"][0]["balance"] == 300
    assert loan["history"][-1]["balance"] == 150


def test_cash_classification_rule_uses_source_balance_without_affecting_other_citi_accounts(tmp_path):
    config = {"classification_rules": [{"match": {"institution": "Citibank Online",
                "name_pattern": r"\b(HYSA|Accelerate|Savings)\b"}, "category": "cash"}]}
    raw = snapshot([
        {"id": "hysa", "name": "Accelerate Savings", "institution": "Citibank Online", "type": "Account", "balance": 100},
        {"id": "broker", "name": "Investments", "institution": "Citibank Online", "type": "Brokerage (Taxable)", "balance": 200},
        {"id": "card", "name": "Savings Card", "institution": "Citibank Online", "type": "Credit Card", "balance": -50}
    ], assets=300, liabilities=-50)
    data = build_dashboard(raw, config)
    assert data["accounts"][0]["category"] == "cash"
    assert data["accounts"][0]["balance"] == 100
    assert data["accounts"][1]["category"] == "after_tax"
    assert data["accounts"][2]["category"] != "cash"
    source = tmp_path / "snapshot.json"
    source.write_text(json.dumps(raw))
    (tmp_path / "dashboard_config.json").write_text(json.dumps(config))
    output = write_dashboard(source, tmp_path / "report.html")
    text = output.read_text()
    assert '"classification_note": "User classification"' in text
    raw["accounts"]["accounts"][0]["balance"] = 125
    raw["accounts"]["total_asset_balance"] = 325
    raw["accounts"]["total_balance"] = 275
    assert build_dashboard(raw, config)["accounts"][0]["balance"] == 125


def test_bank_savings_is_cash_and_cards_are_liabilities_without_loan_projections():
    raw = snapshot([
        {"id": "hysa", "name": "Accelerate Savings", "institution": "Bank", "type": "Savings", "balance": 700},
        {"id": "card1", "name": "Card One", "type": "Credit Card", "balance": -10},
        {"id": "card2", "name": "Card Two", "type": "Credit Card", "balance": -20},
        {"id": "loan", "name": "Auto Loan", "type": "Auto", "balance": -100}
    ], assets=700, liabilities=-130)
    data = build_dashboard(raw)
    assert data["accounts"][0]["category"] == "cash"
    assert len(data["liabilities"]) == 3
    assert sum(d["balance"] for d in data["liabilities"]) == data["totals"]["liabilities"]
    assert sum(d["kind"] == "credit_card" for d in data["liabilities"]) == 2
    assert [loan["id"] for loan in data["loans"]] == ["loan"]
    assert data["coverage"]["liability_gap"] == 0


@pytest.mark.parametrize("field", ["accounts", "total_asset_balance", "total_liabilities_balance", "total_balance"])
def test_missing_required_source_fields_fail_instead_of_reconstructing_totals(field):
    raw = snapshot()
    del raw["accounts"][field]
    with pytest.raises(KeyError, match=field):
        build_dashboard(raw)


@pytest.mark.parametrize("value", [None, "not a balance", float("nan"), float("inf")])
def test_invalid_account_balance_is_not_silently_omitted(value):
    raw = snapshot()
    raw["accounts"]["accounts"][0]["balance"] = value
    with pytest.raises((TypeError, ValueError)):
        build_dashboard(raw)


@pytest.mark.parametrize("field", ["date", "net_worth", "assets_balance", "liabilities_balance"])
def test_incomplete_historical_observation_fails(field):
    raw = snapshot()
    del raw["history"]["snapshots"][0][field]
    with pytest.raises(KeyError, match=field):
        build_dashboard(raw)


@pytest.mark.parametrize("schema", ["nestegg.account.v1", "nestegg.student_loans.v1"])
def test_malformed_structured_notes_stop_report_generation(schema):
    raw = snapshot()
    raw["accounts"]["accounts"][1]["notes"] = '{"schema": "' + schema + '", bad JSON}'
    with pytest.raises(json.JSONDecodeError):
        build_dashboard(raw)


def test_invalid_recorded_loan_balance_is_not_dropped():
    raw = snapshot()
    raw["account_history"] = {"debt": {"snapshots": [{"date": "2025-01-01", "balance": "invalid"}]}}
    with pytest.raises(ValueError):
        build_dashboard(raw)


@pytest.mark.parametrize("field,value", [("total_asset_balance", 400), ("total_balance", 999)])
def test_inconsistent_source_totals_stop_report_generation(field, value):
    raw = snapshot()
    raw["accounts"][field] = value
    with pytest.raises(ValueError):
        build_dashboard(raw)


@pytest.mark.parametrize("payment", [0, -1, float("nan"), float("inf")])
def test_invalid_payment_is_an_error_even_when_apr_is_missing(payment):
    with pytest.raises(ValueError, match="Payment"):
        project([{"principal": 1000, "interest": 0, "apr": None}], payment, date(2026, 1, 1))


def test_invalid_payment_frequency_is_an_error():
    with pytest.raises(ValueError, match="Unsupported payment frequency"):
        project([{"principal": 1000, "interest": 0, "apr": .05}], 100, date(2026, 1, 1), frequency="typo")
