"""Application service: matched comparisons and compact, versioned report data."""

import hashlib
import json
from dataclasses import asdict, replace

import numpy as np

from . import MODEL_VERSION
from .engine import simulate
from .history import DATA, diagnostics, sample_history, stress_history
from .scenario import Scenario


def _compact(simulation, scenario, stress=False):
    horizons = sorted(
        {
            h
            for h in (90, 95, 100, scenario.horizon)
            if scenario.retirement_age < h <= scenario.horizon
        }
    )
    return {
        "scenario": scenario.to_dict(),
        "paths": simulation.wealth.shape[0],
        "stress": stress,
        "summary": simulation.summary(),
        "horizons": [simulation.summary(h) for h in horizons],
        "ages": simulation.ages.tolist(),
        "wealth": np.quantile(simulation.wealth, [0.05, 0.25, 0.50, 0.75, 0.95], axis=0)
        .round(2)
        .tolist(),
        "spending": np.quantile(simulation.spending, [0.1, 0.5, 0.9], axis=0).round(2).tolist(),
        "desired": simulation.desired[0].round(2).tolist(),
        "essential": simulation.essential[0].round(2).tolist(),
        "annual_tax": np.median(simulation.taxes, axis=0).round(2).tolist(),
    }


def analyze(portfolio, scenario: Scenario, progress=None, comparisons=True):
    """No personal files or credentials. Every MC comparison uses matched draws.

    Progress receives (completed, total, label). Large path matrices are discarded
    after aggregation rather than embedded in reports or shared global caches.
    """
    jobs = [("selected", "Selected plan", scenario, "selected", None)]
    if comparisons:
        for amount in sorted({0, 2000, 4000, 6000, scenario.monthly_taxable}):
            for spending in ("flexible", "fixed"):
                jobs.append(
                    (
                        f"contribution-{amount:g}-{spending}",
                        f"${amount:,.0f}/mo · {spending}",
                        replace(scenario, monthly_taxable=amount, spending_policy=spending),
                        "contributions",
                        None,
                    )
                )
        treatments = ("traditional", "roth") if portfolio.unresolved else (scenario.unknown_tax,)
        for tax in treatments:
            for basis in (0.0, 1.0):
                jobs.append(
                    (
                        f"tax-{tax}-{basis:g}",
                        f"Unresolved → {tax} · {basis:.0%} starting basis",
                        replace(scenario, unknown_tax=tax, taxable_basis_fraction=basis),
                        "assumptions",
                        None,
                    )
                )
        for block in (1, 5, 10):
            jobs.append(
                (
                    f"block-{block}",
                    f"{block}-year blocks",
                    replace(scenario, block_years=block),
                    "blocks",
                    None,
                )
            )
        for year in (1929, 1966, 2000, 2008):
            jobs.append(
                (
                    f"stress-{year}",
                    f"{year} retirement sequence",
                    scenario,
                    "stress",
                    year,
                )
            )
    cases, cached_cases = [None] * len(jobs), {}
    matched_draws, current_block = None, None
    # Process equal block lengths together, retaining one matched draw matrix.
    ordered = sorted(enumerate(jobs), key=lambda job: job[1][2].block_years)
    for completed, (index, (key, label, settings, group, stress)) in enumerate(ordered, 1):
        signature = json.dumps(settings.to_dict(), sort_keys=True) + str(stress)
        if signature not in cached_cases:
            periods = settings.horizon - settings.current_age
            if stress is not None:
                draws = stress_history(
                    periods, settings.retirement_age - settings.current_age, stress
                )
            else:
                if settings.block_years != current_block:
                    draws = matched_draws = None
                    matched_draws = sample_history(
                        settings.paths, periods, settings.seed, settings.block_years
                    )
                    current_block = settings.block_years
                draws = matched_draws
            cached_cases[signature] = _compact(
                simulate(portfolio, settings, draws), settings, stress is not None
            )
        cases[index] = dict(cached_cases[signature], id=key, label=label, group=group)
        if progress:
            progress(completed, len(jobs), label)
    calibration = json.loads((DATA / "history.json").read_text())
    request = {
        "portfolio": asdict(portfolio),
        "scenario": scenario.to_dict(),
        "calibration": calibration["sha256"],
        "model": MODEL_VERSION,
    }
    return {
        "schema": "nestegg.retirement.report.v1",
        "model_version": MODEL_VERSION,
        "numpy_version": np.__version__,
        "request_sha256": hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest(),
        "portfolio": asdict(portfolio),
        "scenario": scenario.to_dict(),
        "calibration": calibration,
        "diagnostics": diagnostics(),
        "cases": cases,
        "provisional": [
            "Starting taxable and California HSA basis are scenario assumptions.",
            "Essential/discretionary split, healthcare costs, and income yields need personal calibration.",
            "Future tax and contribution indexing uses an annual CPI approximation.",
        ]
        + (
            [
                "Unresolved retirement tax sources are assigned by scenario, not verified classifications."
            ]
            if portfolio.unresolved
            else []
        ),
        "assumptions": [
            "All results are in snapshot-date purchasing power. Bank cash is excluded from invested assets.",
            "The proposed glide path uses US stocks/Treasuries: 90% stocks 25 years before retirement, 50% at retirement, 30% seven years later. Actual holdings may differ.",
            "Annual rebalancing; geometric half-year returns; midyear contributions/spending and year-end tax settlement. No intra-year volatility.",
            "Working contributions and investment taxes are assumed affordable from salary after living costs and debt. Employment taxes are excluded. Debt payoff does not automatically increase investments.",
            "Retirement spending includes ordinary healthcare and excludes income taxes; taxes and Medicare income surcharges are funded separately from assets. Extraordinary events are added only if selected.",
            "Flexible spending cuts current discretionary spending 10% above 120% of the initial withdrawal rate and restores 10% below 80%; the floor is 50% of original discretionary spending. Essentials are never deliberately cut.",
            "Taxable and CA HSA assets use pooled basis and long-term sale treatment. Reinvested distributions increase basis. No tax-lot optimization, wash sales, or Roth conversions.",
            "Traditional contributions except mandatory Roth catch-up; employer match traditional. HSA individual limit, eligible while working until 65. Catch-up and qualified Roth withdrawals assumed permitted.",
            "Single filer, California; standard deductions. Existing CA 2026 AMT/credit phaseout estimates remain provisional. Future law and actual CMS premiums are unknown.",
            "Social Security is zero unless entered. Fixed longevity horizons, no sampled mortality. No automatic insurance/Medicaid offsets or major-expense deductions.",
            "Historical block resampling is not a forecast. Sampling intervals do not capture model or input uncertainty. Stress sequences are individual illustrations, not probabilities.",
        ],
    }
