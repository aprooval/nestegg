"""Load year/jurisdiction tax parameters from nestegg/tax/data/<jurisdiction>_<year>.toml.

Adding a new tax year = adding new TOML files; no code changes.
"""

import tomllib
from functools import cache
from pathlib import Path

from nestegg.core import BracketSchedule, FilingStatus

DATA_DIR = Path(__file__).parent / "data"


@cache
def load_params(jurisdiction: str, year: int) -> dict:
    path = DATA_DIR / f"{jurisdiction}_{year}.toml"
    if not path.exists():
        available = sorted(p.stem for p in DATA_DIR.glob("*.toml"))
        raise FileNotFoundError(f"No parameters for {jurisdiction} {year}. Available: {available}")
    with path.open("rb") as f:
        return tomllib.load(f)


def schedule(params: dict, fs: FilingStatus) -> BracketSchedule:
    return BracketSchedule(params["brackets"][fs.value])
