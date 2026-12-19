import json
from copy import deepcopy
from dataclasses import replace

import pytest

np = pytest.importorskip("numpy")

from nestegg.retire.history import diagnostics, load_history, sample_history
from nestegg.retire.inputs import import_portfolio, stale_splits
from nestegg.retire.scenario import Scenario, load_scenario


def fixture():
    return {
        "as_of": "2026-12-13",
        "accounts": {
            "accounts": [
                {"id": "bank", "name": "Savings", "type": "Savings", "balance": 100},
                {"id": "hsa", "name": "Health Savings Account", "type": "HSA", "balance": 200},
                {
                    "id": "plan",
                    "name": "Mixed 401k",
                    "type": "401k",
                    "balance": 700,
                    "notes": json.dumps(
                        {
                            "schema": "nestegg.account.v1",
                            "asset_allocations": [
                                {"category": "tax_free", "amount": 400},
                                {"category": "unclassified", "amount": 300},
                            ],
                        }
                    ),
                },
            ],
            "total_asset_balance": 1000,
            "total_liabilities_balance": 0,
            "total_balance": 1000,
        },
        "history": {"snapshots": []},
    }


def test_monarch_balances_and_hsa_remain_distinct():
    data = fixture()
    saved = deepcopy(data)
    portfolio = import_portfolio(data)
    assert (portfolio.roth, portfolio.hsa, portfolio.unresolved, portfolio.cash_excluded) == (
        400,
        200,
        300,
        100,
    )
    assert portfolio.invested == 900
    assert data == saved


def test_stale_split_requires_deliberate_unresolved_choice():
    data = fixture()
    data["accounts"]["accounts"][-1]["balance"] = 800
    data["accounts"]["total_asset_balance"] = data["accounts"]["total_balance"] = 1100
    assert stale_splits(data) == [("plan", "Mixed 401k")]
    with pytest.raises(ValueError, match="does not match"):
        import_portfolio(data)
    assert import_portfolio(data, unresolved_accounts=("plan",)).unresolved == 800


def test_hidden_assets_cannot_silently_disappear():
    data = fixture()
    data["accounts"]["total_asset_balance"] = data["accounts"]["total_balance"] = 1200
    with pytest.raises(ValueError, match="coverage"):
        import_portfolio(data)


@pytest.mark.parametrize(
    "change",
    [
        {"salary": float("nan")},
        {"paths": 0},
        {"state": "NY"},
        {"annual_spending": -1},
        {"retirement_age": 50},
        {"taxable_basis_fraction": 1.1},
        {"seed": -1},
    ],
)
def test_input_boundary_rejects_invalid_scenarios(change):
    with pytest.raises(ValueError):
        replace(Scenario(salary=100_000), **change)


def test_profile_roundtrip_and_unknown_fields_fail(tmp_path):
    profile = tmp_path / "scenario.json"
    scenario = Scenario(salary=100_000)
    profile.write_text(json.dumps(scenario.to_dict()))
    assert load_scenario(profile) == scenario
    data = scenario.to_dict() | {"typo_salary": 1}
    profile.write_text(json.dumps(data))
    with pytest.raises(TypeError):
        load_scenario(profile)


def test_aligned_blocks_are_reproducible_complete_and_contiguous():
    years, history = load_history()
    paths = sample_history(4, 13, 123, 5)
    np.testing.assert_array_equal(paths, sample_history(4, 13, 123, 5))
    for path in paths:
        for start in (0, 5):
            index = next(i for i, row in enumerate(history) if np.array_equal(row, path[start]))
            np.testing.assert_array_equal(path[start : start + 5], history[index : index + 5])
    assert years[0] == 1928 and years[-1] >= 2024
    assert history[:, 0].min() < -0.40 and history[:, 0].max() > 0.45
    assert diagnostics()["stock_loss_20_frequency"] > 0


def test_retirement_import_needs_no_dashboard_history_or_loan_projection():
    data = fixture()
    del data["history"]
    data["accounts"]["accounts"].append(
        {
            "id": "loan",
            "name": "Loan",
            "type": "Student Loan",
            "balance": -100,
            "notes": '{"schema":"nestegg.student_loans.v1","loans":[]}',
        }
    )
    data["accounts"]["total_liabilities_balance"] = -100
    data["accounts"]["total_balance"] -= 100
    portfolio = import_portfolio(data)
    assert portfolio.invested == 900
    assert portfolio.liabilities == 100


def test_portfolio_import_does_not_import_dashboard_modules():
    import subprocess
    import sys

    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from nestegg.retire.inputs import import_portfolio; assert not any(n.startswith('nestegg.dashboard') for n in sys.modules)",
        ],
        check=True,
    )


def test_dashboard_settings_roundtrip_into_retirement_without_browser_state():
    from nestegg.accounts import classification_config
    from nestegg.dashboard.model import build_dashboard

    data = fixture()
    config = {"accounts": {"plan": {"category": "tax_deferred"}}}
    saved = deepcopy(config)
    dashboard = build_dashboard(data, config)
    exported = json.loads(json.dumps(dashboard["config"]))
    assert exported == classification_config(config)
    assert config == saved
    assert import_portfolio(data, exported).traditional == 700
    assert dashboard["accounts"][-1]["category"] == "tax_deferred"
    assert len(dashboard["accounts"][-1]["default_allocations"]) == 2
    del exported["accounts"]["plan"]["category"]
    assert import_portfolio(data, exported).roth == 400


@pytest.mark.parametrize(
    "config",
    [
        {"acounts": {}},
        {"schema": "unknown"},
        {"accounts": {"plan": {"category": "typo"}}},
        {"accounts": {"plan": {"balance": 100}}},
        {"classification_rules": [{"match": {}, "category": "cash"}]},
        {"classification_rules": [{"match": {"naem_pattern": "x"}, "category": "cash"}]},
    ],
)
def test_malformed_classification_settings_fail_even_for_unmatched_accounts(config):
    with pytest.raises(ValueError):
        import_portfolio(fixture(), config)


@pytest.mark.parametrize("with_rule,restored_roth", [(False, 400), (True, 700)])
def test_dashboard_javascript_exports_settings_accepted_by_retirement(
    tmp_path, with_rule, restored_roth
):
    import shutil
    import subprocess
    from pathlib import Path

    from nestegg.dashboard.model import build_dashboard

    if shutil.which("osascript") is None:
        pytest.skip("JavaScriptCore smoke check requires macOS osascript; no browser needed")
    root = Path(__file__).resolve().parents[1]
    assets = root / "src/nestegg/dashboard"
    data_path, script_path = tmp_path / "data.json", tmp_path / "dashboard.js"
    config = {
        "classification_rules": [{"match": {"name_pattern": "Mixed"}, "category": "tax_free"}]
    }
    if not with_rule:
        config = {}
    data_path.write_text(json.dumps(build_dashboard(fixture(), config)))
    script_path.write_text(
        (assets / "dashboard.js")
        .read_text()
        .replace("/*__LOAN_CHARTS__*/", (assets / "loan_charts.js").read_text())
    )
    output = subprocess.run(
        [
            "osascript",
            "-l",
            "JavaScript",
            str(root / "tests/dashboard_classifications.js"),
            str(data_path),
            str(script_path),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    settings, data_export, restored = json.loads(output.stdout)
    assert import_portfolio(fixture(), settings).traditional == 700
    assert data_export["config"] == settings
    assert import_portfolio(fixture(), restored).roth == restored_roth
    assert data_export["accounts"][-1]["category"] == "tax_deferred"


def test_rule_precedence_is_preserved_when_account_override_is_removed():
    from nestegg.dashboard.model import build_dashboard

    config = {
        "classification_rules": [{"match": {"name_pattern": "Mixed"}, "category": "tax_free"}],
        "accounts": {"plan": {"category": "tax_deferred"}},
    }
    data = build_dashboard(fixture(), config)
    account = data["accounts"][-1]
    assert account["default_category"] == "tax_free"
    assert account["default_allocations"] == []
    assert account["category"] == "tax_deferred"
    del config["accounts"]["plan"]["category"]
    assert import_portfolio(fixture(), config).roth == 700


@pytest.mark.parametrize("as_of", ["", "not-a-date", "2026-02-30"])
def test_imported_snapshot_date_cannot_fall_back_to_engine_default(as_of):
    data = fixture()
    data["as_of"] = as_of
    with pytest.raises(ValueError):
        import_portfolio(data)
