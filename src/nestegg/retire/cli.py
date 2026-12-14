"""CLI adapters; keep optional NumPy/Streamlit imports outside the tax CLI path."""

import importlib.util
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path


def register(groups):
    group = groups.add_parser(
        "retire", help="local retirement projections and HTML reports"
    )
    commands = group.add_subparsers(dest="retire_command", required=True)
    report = commands.add_parser(
        "report", help="calculate and export a standalone HTML report"
    )
    report.add_argument("--snapshot", required=True)
    report.add_argument(
        "--profile", required=True, help="retirement scenario JSON; no balances"
    )
    report.add_argument(
        "--config",
        help="dashboard classification JSON; defaults to snapshot's sibling dashboard_config.json",
    )
    report.add_argument("--seed", type=int)
    report.add_argument("--paths", type=int)
    report.add_argument("--output", default="profiles/retirement.html")
    report.add_argument(
        "--selected-only", action="store_true", help="omit comparison runs"
    )
    report.set_defaults(func=_report)
    app = commands.add_parser(
        "app", help="serve only on localhost; open the URL in Safari"
    )
    app.add_argument("--port", type=int, default=8502)
    app.set_defaults(func=_app)


def _report(args):
    if importlib.util.find_spec("numpy") is None:
        raise SystemExit('Install retirement dependencies: pip install -e ".[retire]"')
    from .analysis import analyze
    from .inputs import import_portfolio
    from .report import write_report
    from .scenario import load_scenario

    scenario = load_scenario(args.profile)
    overrides = {
        name: getattr(args, name)
        for name in ("seed", "paths")
        if getattr(args, name) is not None
    }
    scenario = replace(scenario, **overrides)
    config_path = (
        Path(args.config)
        if args.config
        else Path(args.snapshot).with_name("dashboard_config.json")
    )
    config = (
        json.loads(config_path.read_text())
        if args.config or config_path.exists()
        else {}
    )
    portfolio = import_portfolio(
        json.loads(Path(args.snapshot).read_text()),
        config,
        scenario.unresolved_accounts,
    )
    result = analyze(portfolio, scenario, comparisons=not args.selected_only)
    path = write_report(result, args.output)
    print(f"Retirement report written to {path.resolve()}")


def _app(args):
    if not 1024 <= args.port <= 65535:
        raise SystemExit("Port must be 1024–65535")
    for module in ("numpy", "streamlit"):
        if importlib.util.find_spec(module) is None:
            raise SystemExit('Install app dependencies: pip install -e ".[app,retire]"')
    script = Path(__file__).with_name("app.py")
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(script),
        "--server.address=127.0.0.1",
        f"--server.port={args.port}",
        "--server.headless=true",
        "--browser.gatherUsageStats=false",
        "--server.enableXsrfProtection=true",
        "--server.enableCORS=true",
        "--server.maxUploadSize=10",
        "--theme.base=dark",
        "--theme.primaryColor=#82bd9e",
        "--theme.backgroundColor=#181818",
        "--theme.secondaryBackgroundColor=#222222",
    ]
    raise SystemExit(subprocess.call(command))
