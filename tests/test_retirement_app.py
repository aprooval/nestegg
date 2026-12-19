import base64
import hashlib
import json
from pathlib import Path

import pytest

pytest.importorskip("numpy")

from test_retirement_inputs import fixture

from nestegg.cli import main
from nestegg.retire.analysis import analyze
from nestegg.retire.inputs import import_portfolio
from nestegg.retire.report import render_report
from nestegg.retire.scenario import Expense, Scenario


def test_report_has_matched_comparisons_reproducibility_and_no_remote_assets():
    s = Scenario(salary=100_000, paths=4)
    result = analyze(import_portfolio(fixture()), s)
    assert result["schema"] == "nestegg.retirement.report.v1"
    assert len([c for c in result["cases"] if c["group"] == "contributions"]) == 8
    assert [c["paths"] for c in result["cases"] if c["stress"]] == [1] * 4
    base = result["cases"][0]
    equal = next(c for c in result["cases"] if c["id"] == "contribution-2000-flexible")
    assert base["summary"] == equal["summary"]
    assert base["wealth"] == equal["wealth"]
    report = render_report(result)
    assert "connect-src 'none'" in report
    assert "script-src 'sha256-" in report
    script = report.split("<script>")[1].split("</script>")[0]
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in report
    assert "<script src=" not in report and "<link " not in report
    assert "__REPORT_DATA__" not in report
    assert "/*__SCRIPT__*/" not in report
    assert "localStorage" not in report


def test_untrusted_labels_cannot_close_script_or_replace_template_markers():
    s = Scenario(
        salary=100_000,
        paths=1,
        expenses=(
            Expense(
                age=85,
                amount=1,
                label="</script><script>alert(1)</script>/*__SCRIPT__*/",
            ),
        ),
    )
    result = analyze(import_portfolio(fixture()), s, comparisons=False)
    report = render_report(result)
    assert "</script><script>alert(1)" not in report
    encoded = report.split('<script id="report-data" type="application/json">')[1].split(
        "</script>"
    )[0]
    assert json.loads(encoded)["scenario"]["expenses"][0]["label"] == s.expenses[0].label


@pytest.mark.parametrize("explicit_output", [True, False])
def test_cli_report_export_and_validation(tmp_path, capsys, monkeypatch, explicit_output):
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps(fixture()))
    profile = tmp_path / "scenario.json"
    profile.write_text(json.dumps(Scenario(salary=100_000, paths=2).to_dict()))
    monkeypatch.setenv("NESTEGG_PROFILES_DIR", str(tmp_path / "data"))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    output = tmp_path / "report.html" if explicit_output else tmp_path / "data/retirement.html"
    main(
        [
            "retire",
            "report",
            "--snapshot",
            str(snapshot),
            "--profile",
            str(profile),
            *(["--output", str(output)] if explicit_output else []),
            "--selected-only",
            "--seed",
            "12",
        ]
    )
    assert output.exists() and "Retirement report written" in capsys.readouterr().out
    with pytest.raises(ValueError, match="Paths"):
        main(
            [
                "retire",
                "report",
                "--snapshot",
                str(snapshot),
                "--profile",
                str(profile),
                "--paths",
                "0",
            ]
        )


def test_streamlit_requires_salary_and_runs_then_exports(tmp_path, monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    app = Path(__file__).resolve().parents[1] / "apps/retirement_explorer.py"
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    (profiles / "dashboard_snapshot.json").write_text(json.dumps(fixture()))
    monkeypatch.setenv("NESTEGG_PROFILES_DIR", str(profiles))
    monkeypatch.chdir(tmp_path)
    at = AppTest.from_file(str(app), default_timeout=30).run()
    assert not at.exception
    next(b for b in at.button if b.label == "Run projections").click().run()
    assert not at.exception
    assert any("gross salary" in error.value for error in at.error)
    next(n for n in at.number_input if n.label == "Match-eligible gross salary").set_value(
        100_000.0
    )
    next(n for n in at.selectbox if n.label == "Paths").set_value(1000)
    next(
        n for n in at.checkbox if n.label == "Run contribution and assumption comparisons"
    ).uncheck()
    next(b for b in at.button if b.label == "Run projections").click().run()
    assert not at.exception
    assert not at.error
    assert at.session_state["retirement_result"]["scenario"]["salary"] == 100_000
    assert at.session_state["retirement_result"]["cases"][0]["paths"] == 1000


@pytest.mark.parametrize("error_type", [ValueError, KeyError, TypeError])
def test_internal_calculation_errors_surface_without_publishing_results(
    tmp_path, monkeypatch, error_type
):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    import nestegg.retire.app as app_module

    profiles = tmp_path / "profiles"
    profiles.mkdir()
    (profiles / "dashboard_snapshot.json").write_text(json.dumps(fixture()))
    monkeypatch.setenv("NESTEGG_PROFILES_DIR", str(profiles))
    monkeypatch.chdir(tmp_path)

    def broken_calculation(*args, **kwargs):
        raise error_type("internal calculation failure")

    monkeypatch.setattr(app_module, "analyze", broken_calculation)
    app = Path(__file__).resolve().parents[1] / "apps/retirement_explorer.py"
    at = AppTest.from_file(str(app)).run()
    next(n for n in at.number_input if n.label == "Match-eligible gross salary").set_value(
        100_000.0
    )
    next(b for b in at.button if b.label == "Run projections").click().run()
    assert at.exception
    assert "internal calculation failure" in at.exception[0].message
    assert not at.error
    assert "retirement_result" not in at.session_state


def test_invalid_plan_inputs_are_explained_before_calculation(tmp_path, monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    import nestegg.retire.app as app_module

    profiles = tmp_path / "profiles"
    profiles.mkdir()
    (profiles / "dashboard_snapshot.json").write_text(json.dumps(fixture()))
    monkeypatch.setenv("NESTEGG_PROFILES_DIR", str(profiles))
    monkeypatch.chdir(tmp_path)

    def unexpected_calculation(*args, **kwargs):
        pytest.fail("An invalid scenario reached the financial engine")

    monkeypatch.setattr(app_module, "analyze", unexpected_calculation)
    app = Path(__file__).resolve().parents[1] / "apps/retirement_explorer.py"
    at = AppTest.from_file(str(app)).run()
    next(n for n in at.number_input if n.label == "Match-eligible gross salary").set_value(
        100_000.0
    )
    next(n for n in at.number_input if n.label == "Current age").set_value(79)
    next(b for b in at.button if b.label == "Run projections").click().run()
    assert not at.exception
    assert any("Invalid plan inputs" in error.value for error in at.error)
    assert "retirement_result" not in at.session_state
