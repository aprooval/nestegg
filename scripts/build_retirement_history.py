"""Build the bundled calibration from downloaded public NYU HTML and BLS JSON.

Usage: python scripts/build_retirement_history.py --returns /tmp/returns.html
       --cpi '/tmp/cpi-*.json' --retrieved 2026-12-13
No network requests or personal data. Review the CSV and metadata diff on refresh.
"""

import argparse
import csv
import glob
import hashlib
import json
from collections import defaultdict
from datetime import date
from html.parser import HTMLParser
from pathlib import Path


class Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], [], None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag in {"td", "th"}:
            self.cell = ""

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append(" ".join(self.cell.split()))
            self.cell = None
        if tag == "tr":
            self.rows.append(self.row)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--returns", required=True, type=Path)
    parser.add_argument("--cpi", required=True)
    parser.add_argument("--retrieved", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    table = Table()
    table.feed(args.returns.read_text())
    assert table.rows[1][1:5] == [
        "S&P 500 (includes dividends)",
        "US Small cap (bottom decile)",
        "3-month T.Bill",
        "US T. Bond (10-year)",
    ]
    months = defaultdict(dict)
    for filename in glob.glob(args.cpi):
        raw = json.loads(Path(filename).read_text())
        assert raw["status"] == "REQUEST_SUCCEEDED"
        series = raw["Results"]["series"][0]
        assert series["seriesID"] == "CUUR0000SA0"
        for row in series["data"]:
            if row["period"] != "M13" and row["value"] != "-":
                months[int(row["year"])][row["period"]] = float(row["value"])
    cpi = {year: sum(values.values()) / 12 for year, values in months.items() if len(values) == 12}
    output = Path(__file__).resolve().parents[1] / "src/nestegg/retire/data"
    output.mkdir(exist_ok=True)
    included = []
    with (output / "history.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["year", "stocks", "bonds", "cash", "inflation"])
        for row in table.rows[2:]:
            if not row or not row[0].isdigit():
                continue
            year = int(row[0])
            if year >= args.retrieved.year or year not in cpi or year - 1 not in cpi:
                continue
            included.append(year)
            writer.writerow(
                [
                    year,
                    *[f"{float(row[i].rstrip('%')) / 100:.8f}" for i in (1, 4, 3)],
                    f"{cpi[year] / cpi[year - 1] - 1:.8f}",
                ]
            )
    metadata = {
        "schema": "nestegg.retirement.history.v1",
        "retrieved": str(args.retrieved),
        "start": min(included),
        "end": max(included),
        "observations": len(included),
        "sha256": hashlib.sha256((output / "history.csv").read_bytes()).hexdigest(),
        "returns_url": "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/histretSP.html",
        "cpi_url": "https://api.bls.gov/publicAPI/v2/timeseries/data/CUUR0000SA0",
        "inflation_definition": "CPI-U US city average all items, non-seasonally adjusted; change in annual average of 12 monthly observations",
        "alignment": "Nominal calendar-year S&P total returns, 10-year Treasury total returns, average 3-month T-bill return; same-year annual-average CPI change",
        "exclusions": "2025 omitted: BLS has only 11 numeric monthly CPI observations. No interpolation. No partial current years.",
        "caveats": "Rounded NYU HTML returns (two percentage decimals); annual-average CPI differs from December-to-December inflation; US-only proxies; historical sample is not a future forecast.",
    }
    (output / "history.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"Built {len(included)} aligned years ({min(included)}–{max(included)})")


if __name__ == "__main__":
    main()
