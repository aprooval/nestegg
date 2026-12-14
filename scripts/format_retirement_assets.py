"""Format retirement report source assets without a Node/browser toolchain."""

import argparse
from pathlib import Path

import cssbeautifier
import jsbeautifier

ROOT = Path(__file__).resolve().parents[1] / "src/nestegg/retire"


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    changed = []
    for name, formatter in (("report.js", jsbeautifier), ("report.css", cssbeautifier)):
        path = ROOT / name
        before = path.read_text()
        options = formatter.default_options()
        options.indent_size = 2
        options.end_with_newline = True
        after = formatter.beautify(before, options)
        if after != before:
            changed.append(name)
            if not args.check:
                path.write_text(after)
    if args.check and changed:
        raise SystemExit("Formatting needed: " + ", ".join(changed))
    print("Retirement report asset formatting passed")


if __name__ == "__main__":
    main()
