"""Load year/jurisdiction tax parameters from nestegg/tax/data/<jurisdiction>_<year>.toml.

Adding a new tax year = adding new TOML files; no code changes.
"""

import tomllib
from copy import deepcopy
from functools import cache
from pathlib import Path

from nestegg.core import BracketSchedule, FilingStatus

DATA_DIR = Path(__file__).parent / "data"


@cache
def load_params(jurisdiction: str, year: int) -> dict:
    path = DATA_DIR / f"{jurisdiction}_{year}.toml"
    with path.open("rb") as f:
        return tomllib.load(f)


def schedule(params: dict, fs: FilingStatus) -> BracketSchedule:
    return BracketSchedule(params["brackets"][fs.value])


@cache
def projection_policy():
    with (DATA_DIR / "projection.toml").open("rb") as stream:
        return tomllib.load(stream)


@cache
def retirement_federal_params(year):
    """Single-filer projection tables; later years use the 2027 anchor plus CPI."""
    if year < 2026:
        raise ValueError("Retirement tax projections require 2026 or later")
    params = deepcopy(load_params("federal", 2026))
    if year >= 2027:
        for section, values in projection_policy()["federal_2027"].items():
            params[section].update(values)
    return params
