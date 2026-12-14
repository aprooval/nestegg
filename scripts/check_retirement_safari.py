"""Check the offline report with Apple's built-in SafariDriver.

Start safaridriver --port 49163 with Remote Automation enabled, then run:
  python scripts/check_retirement_safari.py --report profiles/retirement-demo.html
No browser or third-party driver is downloaded. Screenshots remain in profiles/.
"""

import argparse
import base64
import json
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--port", type=int, default=49163)
    parser.add_argument("--app", help="optional localhost app URL to check")
    args = parser.parse_args()
    origin = f"http://127.0.0.1:{args.port}"

    def command(method, path, payload=None):
        request = urllib.request.Request(
            origin + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.load(response)
        except urllib.error.HTTPError as exc:
            result = json.loads(exc.read())
        value = result["value"]
        if isinstance(value, dict) and "error" in value:
            raise RuntimeError(value)
        return value

    session = command(
        "POST", "/session", {"capabilities": {"alwaysMatch": {"browserName": "safari"}}}
    )
    prefix = f"/session/{session['sessionId']}"

    def js(script):
        return command("POST", prefix + "/execute/sync", {"script": script, "args": []})

    def wait(script, seconds=15):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if js(script):
                return
            time.sleep(0.1)
        raise AssertionError(script)

    def screenshot(name):
        (args.report.parent / name).write_bytes(
            base64.b64decode(command("GET", prefix + "/screenshot"))
        )

    wrapper = None
    try:
        command("POST", prefix + "/window/rect", {"width": 1440, "height": 1200})
        command("POST", prefix + "/url", {"url": args.report.resolve().as_uri()})
        wait("return document.querySelectorAll('.chart svg').length===2")
        assert js(
            "return !document.documentElement.scrollWidth || document.documentElement.scrollWidth<=innerWidth"
        )
        assert js("return document.getElementById('success').textContent.includes('%')")
        assert (
            js(
                "return performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)).length"
            )
            == 0
        )
        initial = js("return document.getElementById('retirement-assets').textContent")
        js(
            "const s=document.getElementById('case');s.value='contribution-6000-fixed';s.dispatchEvent(new Event('change'));return true;"
        )
        assert (
            js("return document.getElementById('retirement-assets').textContent")
            != initial
        )
        assert js("return document.querySelectorAll('tr.selected').length") == 1
        js(
            "document.querySelector('#wealth-chart svg').dispatchEvent(new KeyboardEvent('keydown',{key:'End',bubbles:true}));return true;"
        )
        assert "Age 100" in js(
            "return document.getElementById('wealth-readout').textContent"
        )
        js("document.documentElement.dataset.theme='dark';return true;")
        assert (
            js("return getComputedStyle(document.body).backgroundColor")
            == "rgb(24, 24, 24)"
        )
        screenshot("retirement-safari-dark.png")
        js(
            "const s=document.getElementById('case');s.value='stress-1929';s.dispatchEvent(new Event('change'));return true;"
        )
        assert "not a probability" in js(
            "return document.getElementById('sampling').textContent"
        )
        js("window.dispatchEvent(new Event('beforeprint'));return true;")
        assert js("return [...document.querySelectorAll('details')].every(d=>d.open)")
        js("window.dispatchEvent(new Event('afterprint'));return true;")
        assert js("return document.querySelectorAll('details[open]').length") == 1
        with tempfile.NamedTemporaryFile(
            suffix=".html", dir=args.report.resolve().parent, delete=False
        ) as temporary:
            wrapper = Path(temporary.name)
        wrapper.write_text(
            '<html><body style="margin:0"><iframe style="width:390px;height:1100px;border:0" src="'
            + args.report.resolve().as_uri()
            + '"></iframe></body></html>'
        )
        command("POST", prefix + "/url", {"url": wrapper.as_uri()})
        frame = command(
            "POST", prefix + "/element", {"using": "css selector", "value": "iframe"}
        )
        command("POST", prefix + "/frame", {"id": frame})
        wait("return document.querySelectorAll('.chart svg').length===2")
        assert js(
            "return innerWidth===390 && document.documentElement.scrollWidth<=390"
        )
        command("POST", prefix + "/frame", {"id": None})
        screenshot("retirement-safari-mobile.png")
        if args.app:
            command("POST", prefix + "/url", {"url": args.app})
            wait(
                "return document.body.textContent.includes('Match-eligible gross salary')",
                30,
            )
            assert js("return document.body.textContent.includes('Enter gross salary')")
            assert not js(
                "return !!document.querySelector('[data-testid=stException]')"
            )
            external = js(
                "return performance.getEntriesByType('resource').filter(r=>/^https?:/.test(r.name)&&!r.name.startsWith(location.origin)).map(r=>r.name)"
            )
            assert external == [], external
            screenshot("retirement-app-safari.png")
        print(
            "Safari passed: offline rendering, scenario switching, keyboard chart inspection, dark theme, print state, mobile layout, and local app (if supplied)."
        )
    finally:
        command("DELETE", prefix)
        if wrapper:
            wrapper.unlink()


if __name__ == "__main__":
    main()
