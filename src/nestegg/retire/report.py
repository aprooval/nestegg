"""Private standalone report. No remote scripts, analytics, or browser storage."""

import base64
import hashlib
import json
from pathlib import Path

from nestegg.disclaimer import FINANCIAL_DISCLAIMER


def render_report(data):
    root = Path(__file__).parent
    script = (root / "report.js").read_text()
    script_hash = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    payload = (
        json.dumps(data, allow_nan=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    # Insert untrusted strings last so a label cannot act as a template marker.
    return (
        (root / "template.html")
        .read_text()
        .replace("__FINANCIAL_DISCLAIMER__", FINANCIAL_DISCLAIMER)
        .replace("__SCRIPT_HASH__", script_hash)
        .replace("/*__STYLES__*/", (root / "report.css").read_text())
        .replace("/*__SCRIPT__*/", script)
        .replace("__REPORT_DATA__", payload)
    )


def write_report(data, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report(data))
    return path
