import json
from pathlib import Path

import pytest
from test_dashboard import snapshot

from nestegg import paths
from nestegg.cli import main


def test_checkout_profiles_do_not_follow_working_directory(tmp_path, monkeypatch):
    monkeypatch.delenv("NESTEGG_PROFILES_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    assert paths.profiles_dir() == Path(__file__).resolve().parents[1] / "profiles"


def test_installed_package_keeps_data_outside_site_packages(tmp_path, monkeypatch):
    monkeypatch.delenv("NESTEGG_PROFILES_DIR", raising=False)
    monkeypatch.setattr(paths, "__file__", str(tmp_path / "site-packages/nestegg/paths.py"))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    assert paths.profiles_dir() == tmp_path / "home/.nestegg/profiles"


def test_dashboard_default_output_uses_profiles_override(tmp_path, monkeypatch):
    profiles = tmp_path / "data"
    monkeypatch.setenv("NESTEGG_PROFILES_DIR", str(profiles))
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "snapshot.json"
    source.write_text(json.dumps(snapshot()))
    main(["dashboard", "--snapshot", str(source)])
    assert (profiles / "dashboard.html").is_file()
    assert not (tmp_path / "profiles").exists()


def test_tax_app_reads_profiles_override_from_another_directory(tmp_path, monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    root = Path(__file__).resolve().parents[1]
    profiles = tmp_path / "data"
    profiles.mkdir()
    (profiles / "friend.toml").write_text((root / "profiles/example_2026.toml").read_text())
    monkeypatch.setenv("NESTEGG_PROFILES_DIR", str(profiles))
    monkeypatch.chdir(tmp_path)
    app = AppTest.from_file(str(root / "apps/tax_explorer.py")).run()
    assert not app.exception
    assert app.sidebar.selectbox[0].value == profiles / "friend.toml"


def test_tax_app_explains_empty_profiles_directory(tmp_path, monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    monkeypatch.setenv("NESTEGG_PROFILES_DIR", str(tmp_path))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "apps/tax_explorer.py")).run()
    assert not app.exception
    assert "Add a tax profile" in app.info[0].value
