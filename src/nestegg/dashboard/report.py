"""Render one offline HTML file; no CDN assets, remote requests or credentials."""

import json
from pathlib import Path

from nestegg.accounts import load_snapshot
from nestegg.disclaimer import FINANCIAL_DISCLAIMER
from nestegg.paths import profiles_dir

from .model import build_dashboard


def render_dashboard(data):
    root = Path(__file__).parent
    template = (root / "template.html").read_text()
    script = (
        (root / "dashboard.js")
        .read_text()
        .replace("/*__LOAN_CHARTS__*/", (root / "loan_charts.js").read_text())
    )
    payload = (
        json.dumps(data, allow_nan=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    return (
        template.replace("__FINANCIAL_DISCLAIMER__", FINANCIAL_DISCLAIMER)
        .replace("/*__STYLES__*/", (root / "style.css").read_text())
        .replace("/*__SCRIPT__*/", script)
        .replace("__DASHBOARD_DATA__", payload)
    )


def write_dashboard(snapshot_path, output_path, config_path=None):
    if config_path is None:
        sidecar = Path(snapshot_path).with_name("dashboard_config.json")
        config_path = sidecar if sidecar.exists() else None
    config = load_snapshot(config_path) if config_path else None
    data = build_dashboard(load_snapshot(snapshot_path), config)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_dashboard(data))
    return output_path


def register(groups):
    p = groups.add_parser("dashboard", help="build a private interactive HTML financial dashboard")
    p.add_argument("--snapshot", required=True, help="Monarch MCP accounts/history snapshot JSON")
    p.add_argument(
        "--output", default=profiles_dir() / "dashboard.html", help="standalone HTML destination"
    )
    p.add_argument("--config", help="optional account classification / loan assumption JSON")

    def run(args):
        result = write_dashboard(args.snapshot, args.output, args.config)
        print(f"Dashboard written to {result.resolve()}")

    p.set_defaults(func=run)
