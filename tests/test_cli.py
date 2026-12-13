from nestegg.cli import main


def test_explicit_zero_price_is_not_replaced_by_profile_default(capsys):
    main(["tax", "summary", "--profile", "profiles/example_2026.toml", "--sell", "1", "--price", "0"])
    assert "at $0.00" in capsys.readouterr().out


def test_omitted_price_uses_profile_default(capsys):
    main(["tax", "summary", "--profile", "profiles/example_2026.toml", "--sell", "1"])
    assert "at $175.00" in capsys.readouterr().out
