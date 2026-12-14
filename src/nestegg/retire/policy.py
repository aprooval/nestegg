"""Contribution and longevity rules, separate from market mechanics."""

import tomllib
from functools import cache
from pathlib import Path

import numpy as np


@cache
def policy():
    with (Path(__file__).parent / "data/policy.toml").open("rb") as stream:
        return tomllib.load(stream)


def stock_weight(age, retirement_age):
    """Simplified Vanguard-inspired 90% → 50% → 30% glide path."""
    return float(
        np.interp(
            age, [retirement_age - 25, retirement_age, retirement_age + 7], [0.90, 0.50, 0.30]
        )
    )


def contributions(scenario, age, year, inflation_index, prior_salary):
    limits = policy()["limits"]
    anchor = min(year, max(map(int, limits)))
    published = limits[str(anchor)]
    factor = inflation_index if year > anchor else np.ones_like(inflation_index)

    def limit(name, increment=500):
        return (
            np.floor(published[name] * factor / increment) * increment
            if year > anchor
            else np.full_like(factor, published[name])
        )

    salary = scenario.salary * inflation_index
    employee = np.minimum(salary, limit("employee"))
    catchup = (
        limit("super_catchup" if 60 <= age <= 63 else "catchup")
        if age >= 50
        else np.zeros_like(salary)
    )
    catchup = np.minimum(catchup, np.maximum(0, salary - employee))
    roth = np.where(prior_salary > limit("roth_threshold", 5000), catchup, 0)
    traditional = employee + catchup - roth
    match = np.minimum(salary, limit("compensation", 5000)) * scenario.employer_match
    match = np.minimum(match, np.maximum(0, np.minimum(salary, limit("total")) - employee))
    hsa = np.zeros_like(salary)
    if scenario.hsa_eligible and age < 65:  # Medicare assumed at 65.
        hsa = limit("hsa", 50) + (1000 if age >= 55 else 0)  # HSA catch-up is not indexed.
        if np.any(scenario.employer_hsa * inflation_index > hsa):
            raise ValueError("Employer HSA contribution exceeds the annual HSA limit")
    return traditional + match, roth, hsa, traditional, salary


def required_distribution(prior_year_traditional, age):
    data = policy()["rmd"]
    if age < data["start_age"]:
        return np.zeros_like(prior_year_traditional)
    return prior_year_traditional / data["divisors"][age - data["first_age"]]


def medicare_surcharge(magi_two_years_ago, inflation_index):
    data = policy()["irmaa"]
    # Project thresholds and surcharges with general CPI, not a forecast of CMS rates.
    # All thresholds use a CPI proxy here; actual statutory top-tier timing differs.
    tier = np.zeros_like(magi_two_years_ago, dtype=int)
    for threshold in data["thresholds"]:
        tier += magi_two_years_ago > threshold * inflation_index
    tier = np.where(magi_two_years_ago >= data["thresholds"][-1] * inflation_index, 5, tier)
    return 12 * np.asarray(data["monthly_surcharges"])[tier] * inflation_index
