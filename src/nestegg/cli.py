"""Command-line entry point. Each feature area registers a subcommand group here.

nestegg tax summary --profile profiles/me_2026.toml --sell 200
nestegg tax sweep   --profile profiles/me_2026.toml --step 50
"""

import argparse
from datetime import date
from math import ceil

from nestegg.core.validation import finite_number
from nestegg.tax import SalePlan, estimate, load_profile, sweep
from nestegg.tax.lots import LOT_METHODS
from nestegg.tax.report import breakdown, sweep_table


def _sale_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--profile", required=True, help="path to profile TOML")
    p.add_argument(
        "--price", type=float, help="sale price per share (default: profile [sale].price)"
    )
    p.add_argument(
        "--date",
        type=date.fromisoformat,
        help="sale date YYYY-MM-DD (default: profile [sale].date)",
    )
    p.add_argument(
        "--method", choices=list(LOT_METHODS), help="lot selection (default: profile, else hifo)"
    )


def _resolve(args):
    prof = load_profile(args.profile)
    price = prof.default_sale_price if args.price is None else args.price
    when = args.date or prof.default_sale_date or date.today()
    method = args.method or prof.default_lot_method
    if price is None:
        raise SystemExit("Need a sale price: pass --price or set [sale].price in the profile.")
    finite_number(price, "Sale price", 0)
    return prof, price, when, method


def cmd_tax_summary(args) -> None:
    prof, price, when, method = _resolve(args)
    base = estimate(prof)
    scen = estimate(prof, SalePlan(args.sell, price, when, method)) if args.sell else None
    if scen:
        print(
            f"Selling {args.sell:g} of {prof.shares_held:g} shares at ${price:,.2f} on {when} ({method})\n"
        )
    print(breakdown(base, scen))


def cmd_tax_sweep(args) -> None:
    prof, price, when, method = _resolve(args)
    top = args.max if args.max is not None else prof.shares_held
    finite_number(args.step, "Sweep step", 0)
    finite_number(top, "Maximum shares", 0)
    if args.step <= 0:
        raise ValueError("Sweep step must be positive")
    if top > prof.shares_held:
        raise ValueError("Maximum shares cannot exceed shares held")
    count = ceil(top / args.step)
    if count > 10_000:
        raise ValueError("Sweep must have at most 10,000 steps; increase --step")
    counts = [i * args.step for i in range(count)] + [top]
    print(f"Sale price ${price:,.2f} on {when}, lots {method}. Changes are vs. selling nothing.\n")
    print(sweep_table(sweep(prof, counts, price, when, method)))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="nestegg", description="Personal finance models")
    groups = parser.add_subparsers(dest="group", required=True)

    tax = groups.add_parser("tax", help="income tax / AMT estimates").add_subparsers(
        dest="cmd", required=True
    )
    s = tax.add_parser("summary", help="full breakdown, optionally with a sale")
    _sale_args(s)
    s.add_argument("--sell", type=float, default=0, help="shares to sell")
    s.set_defaults(func=cmd_tax_summary)
    w = tax.add_parser("sweep", help="tax vs. number of shares sold")
    _sale_args(w)
    w.add_argument("--step", type=float, default=50, help="share increment")
    w.add_argument("--max", type=float, help="max shares (default: all held)")
    w.set_defaults(func=cmd_tax_sweep)

    from nestegg.dashboard.report import register

    register(groups)
    from nestegg.retire.cli import register as register_retire

    register_retire(groups)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
