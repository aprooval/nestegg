"""Optional UI checks using Apple's built-in SafariDriver and Python's stdlib.

Start `safaridriver --port 49163` with Safari remote automation enabled, then:
  .venv/bin/python scripts/check_dashboard_safari.py --report profiles/dashboard.html
No browser, browser driver, or third-party Python package is downloaded.
"""

import argparse
import base64
import json
from pathlib import Path
import tempfile
import time
import urllib.error
import urllib.request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=Path("profiles/dashboard.html"))
    parser.add_argument("--port", type=int, default=49163)
    args = parser.parse_args()
    origin = f"http://127.0.0.1:{args.port}"

    def command(method, path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(origin + path, data=body, method=method,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.load(response)
        except urllib.error.HTTPError as exc:
            result = json.loads(exc.read())
        value = result["value"]
        if isinstance(value, dict) and "error" in value:
            raise RuntimeError(f"{value['error']}: {value['message']}")
        return value

    session = command("POST", "/session", {"capabilities": {"alwaysMatch": {"browserName": "safari"}}})
    prefix = f"/session/{session['sessionId']}"

    def js(script):
        return command("POST", prefix + "/execute/sync", {"script": script, "args": []})

    def wait_for(script):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if js(script):
                return
            time.sleep(.05)
        raise AssertionError(f"Safari condition did not become true: {script}")

    def click(selector):
        js(f"document.querySelector({json.dumps(selector)}).scrollIntoView({{block:'center',inline:'nearest',behavior:'instant'}});return true;")
        element = command("POST", prefix + "/element", {"using": "css selector", "value": selector})
        element_id = element["element-6066-11e4-a52e-4f735466cecf"]
        command("POST", prefix + f"/element/{element_id}/click", {})

    def screenshot(name):
        command("POST", prefix + "/execute/async", {"script": "const done=arguments[arguments.length-1]; requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(()=>done(true),80)));", "args": []})
        target = args.report.resolve().parent / name
        target.write_bytes(base64.b64decode(command("GET", prefix + "/screenshot")))
        return target

    wrapper = None
    try:
        command("POST", prefix + "/window/rect", {"width": 1440, "height": 1200, "x": 0, "y": 0})
        command("POST", prefix + "/url", {"url": args.report.resolve().as_uri()})
        js("document.documentElement.style.scrollBehavior='auto';return true;")
        initial = js("return {net:document.getElementById('net-worth').textContent, width:innerWidth, height:innerHeight, overflow:document.documentElement.scrollWidth>innerWidth, charts:document.querySelectorAll('.donut svg').length, rows:document.querySelectorAll('#accounts tr[data-balance]').length, loans:document.querySelectorAll('.loan-chart-card').length};")
        assert initial["net"] != "—", initial
        assert initial["charts"] == 2 and initial["rows"] > 0 and not initial["overflow"], initial
        print("Safari initial render:", initial)
        reconciliation = js("const d=JSON.parse(document.getElementById('dashboard-data').textContent);const balances=[...document.querySelectorAll('#accounts tr[data-balance]')].map(r=>Number(r.dataset.balance));return {assets:balances.filter(v=>v>0).reduce((a,b)=>a+b,0),liabilities:-balances.filter(v=>v<0).reduce((a,b)=>a+b,0),expected:d.totals};")
        assert abs(reconciliation["assets"] - reconciliation["expected"]["assets"]) < .005, reconciliation
        assert abs(reconciliation["liabilities"] - reconciliation["expected"]["liabilities"]) < .005, reconciliation
        print("Account sources and explicit unavailable-balance summaries reconcile to reported totals.")
        grouping = js("return {groups:[...document.querySelectorAll('.account-group')].map(g=>({category:g.dataset.category,total:Number(g.querySelector('[data-group-total]').dataset.groupTotal),rows:[...g.querySelectorAll('tr[data-balance]')].map(r=>Number(r.dataset.balance))})),liabilities:[...document.querySelectorAll('#liability-accounts tr[data-balance]')].map(r=>Number(r.dataset.balance))};")
        assert grouping["groups"] and all(g["rows"] for g in grouping["groups"]), grouping
        assert all(all(v >= 0 for v in g["rows"]) and abs(sum(g["rows"]) - g["total"]) < .005 for g in grouping["groups"]), grouping
        assert all(v < 0 for v in grouping["liabilities"]), grouping
        assert abs(sum(g["total"] for g in grouping["groups"]) - reconciliation["expected"]["assets"]) < .005, grouping
        assert js("return document.querySelectorAll('.account-group[open]').length") == 0
        click('.account-group[data-category="cash"] summary')
        assert js("return document.querySelector('.account-group[data-category=cash]').open")
        click('.account-group[data-category="cash"] summary')
        assert not js("return document.querySelector('.account-group[data-category=cash]').open")
        click('#asset-legend button[data-item="0"]')
        filtered = js("return {categories:[...document.querySelectorAll('.account-group')].map(g=>g.dataset.category),liabilityCount:document.querySelectorAll('#liability-accounts tr[data-balance]').length};")
        assert filtered["categories"] == ["cash"], filtered
        assert filtered["liabilityCount"] == len(grouping["liabilities"]), filtered
        click('#clear-filter')
        assert js("return document.querySelectorAll('.account-group').length") == len(grouping["groups"])
        assert js("return document.querySelector('.account-group[data-category=cash]').open")
        click('.account-group[data-category="cash"] summary')
        js("window.dispatchEvent(new Event('beforeprint'));return true;")
        assert js("return [...document.querySelectorAll('.account-group')].every(g=>g.open)")
        js("window.dispatchEvent(new Event('afterprint'));return true;")
        assert js("return document.querySelectorAll('.account-group[open]').length") == 0
        print("Asset subtotals reconcile; category expansion, filtering, and print-state restoration passed.")
        layout = js("return Object.fromEntries(['history','asset','liability','repayment'].map(name=>{const r=document.querySelector('.'+name+'-panel').getBoundingClientRect();return [name,{x:r.x,y:r.y,width:r.width,bottom:r.bottom}]}));")
        assert abs(layout["asset"]["y"] - layout["liability"]["y"]) < 1, layout
        assert layout["asset"]["y"] >= layout["history"]["bottom"], layout
        assert layout["liability"]["x"] > layout["asset"]["x"], layout
        assert abs(layout["history"]["width"] - layout["repayment"]["width"]) < 1, layout
        assert layout["repayment"]["y"] >= layout["asset"]["bottom"], layout
        print("Full-width history, paired allocation charts, and full-width repayment rows passed.")
        click('[data-range="ALL"]')
        assert js("return document.querySelector('[data-range=ALL]').getAttribute('aria-pressed')") == "true"
        click('[data-range="1Y"]')
        lender_count = js("return document.querySelectorAll('#liability-legend button').length")
        js("const s=document.getElementById('liability-view');s.value='loan';s.dispatchEvent(new Event('change'));return true;")
        assert js("return document.querySelectorAll('#liability-legend button').length") >= lender_count
        js("const s=document.getElementById('liability-view');s.value='lender';s.dispatchEvent(new Event('change'));return true;")
        click('#classify-button')
        assert js("return document.getElementById('classification-dialog').open")
        click('#save-classifications')
        assert not js("return document.getElementById('classification-dialog').open")
        click('#coverage-button')
        assert js("return document.getElementById('coverage-dialog').open")
        click('[data-close-dialog="coverage-dialog"]')
        if initial["loans"]:
            loan_charts = js("return [...document.querySelectorAll('.loan-amount-chart')].map(chart=>({solid:!!chart.querySelector('.loan-recorded'),dashed:chart.querySelector('.loan-projected')?.getAttribute('stroke-dasharray'),sameColor:chart.querySelector('.loan-recorded')?.getAttribute('stroke')===chart.querySelector('.loan-projected')?.getAttribute('stroke'),present:!!chart.querySelector('.loan-present-line')}))")
            assert all(c["solid"] and c["dashed"] and c["sameColor"] and c["present"] for c in loan_charts), loan_charts
            js("const s=document.querySelector('.loan-amount-chart svg');s.focus();s.dispatchEvent(new KeyboardEvent('keydown',{key:'End',bubbles:true}));return true;")
            assert js("return !document.getElementById('chart-tooltip').hidden && document.getElementById('chart-tooltip').textContent.includes('Projected')")
            js("document.querySelector('.loan-amount-chart svg').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));return true;")
        js("document.documentElement.dataset.theme='light';window.scrollTo({top:0,behavior:'instant'});return true;")
        wait_for("return scrollY === 0")
        desktop = screenshot("dashboard-safari.png")
        click('#theme-button')
        wait_for("return document.documentElement.dataset.theme === 'dark'")
        screenshot("dashboard-safari-dark.png")
        click('#theme-button')
        js("document.getElementById('repayment').scrollIntoView({block:'center',behavior:'instant'});return true;")
        screenshot("dashboard-safari-repayment.png")
        js("document.getElementById('asset-accounts').scrollIntoView({block:'start',behavior:'instant'});return true;")
        screenshot("dashboard-safari-accounts.png")

        # A real 390px iframe viewport avoids Safari's minimum desktop window width.
        with tempfile.NamedTemporaryFile(mode="w", suffix=".html", prefix=".safari-preview-",
                                         dir=args.report.resolve().parent, delete=False) as f:
            wrapper = Path(f.name)
            f.write(f'<!doctype html><html><head><meta name="viewport" content="width=device-width"></head><body style="margin:0;background:#ddd"><iframe title="Mobile preview" src="{args.report.resolve().as_uri()}" style="width:390px;height:1000px;border:0;display:block;margin:auto"></iframe></body></html>')
        command("POST", prefix + "/url", {"url": wrapper.as_uri()})
        frame = command("POST", prefix + "/element", {"using": "css selector", "value": "iframe"})
        command("POST", prefix + "/frame", {"id": frame})
        mobile = js("return {width:innerWidth, overflow:document.documentElement.scrollWidth>innerWidth, net:document.getElementById('net-worth').textContent};")
        assert mobile["width"] == 390 and not mobile["overflow"] and mobile["net"] != "—", mobile
        command("POST", prefix + "/frame", {"id": None})
        screenshot("dashboard-safari-mobile.png")
        print("Safari 390px mobile viewport:", mobile)
        print("History ranges, loan breakdown, dialogs, solid/dashed loan charts, projection tooltips and theme switch passed.")
        print("Desktop screenshot:", desktop)
    except Exception:
        screenshot("dashboard-safari-check-failure.png")
        raise
    finally:
        command("DELETE", prefix)
        if wrapper:
            wrapper.unlink()


if __name__ == "__main__":
    main()
