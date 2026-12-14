"""Auditable historical calibration, aligned block resampling, and stress paths."""

import csv
import hashlib
import json
from functools import cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).parent / "data"


@cache
def load_history():
    metadata = json.loads((DATA / "history.json").read_text())
    if hashlib.sha256((DATA / "history.csv").read_bytes()).hexdigest() != metadata["sha256"]:
        raise ValueError("Historical calibration checksum does not match its metadata")
    with (DATA / "history.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    years = np.array([int(r["year"]) for r in rows])
    values = np.array(
        [[float(r[k]) for k in ("stocks", "bonds", "cash", "inflation")] for r in rows]
    )
    if not np.isfinite(values).all() or (values <= -1).any() or not np.all(np.diff(years) == 1):
        raise ValueError(
            "Historical calibration must contain contiguous complete years and valid total returns"
        )
    years.flags.writeable = values.flags.writeable = False
    return years, values


def sample_history(paths, periods, seed, block_years=5):
    """Non-wrapping moving blocks. All asset/inflation columns share year indices."""
    _, history = load_history()
    rng = np.random.Generator(np.random.PCG64(seed))
    starts = rng.integers(
        0, len(history) - block_years + 1, size=(paths, (periods + block_years - 1) // block_years)
    )
    indices = (starts[:, :, None] + np.arange(block_years)).reshape(paths, -1)[:, :periods]
    return history[indices]


def stress_history(periods, retirement_offset, start_year):
    """Place a named observed sequence at retirement, then continue cyclically.

    Pre-retirement years use chronological observations from the dataset start;
    these are illustrative sequences, never probability estimates.
    """
    years, history = load_history()
    start = int(np.flatnonzero(years == start_year)[0])
    indices = np.arange(periods) % len(history)
    indices[retirement_offset:] = (start + np.arange(periods - retirement_offset)) % len(history)
    return history[indices][None, :, :]


def diagnostics():
    years, history = load_history()
    return {
        "start": int(years[0]),
        "end": int(years[-1]),
        "observations": len(years),
        "series": {
            key: {
                "mean": float(col.mean()),
                "sigma": float(col.std(ddof=1)),
                "geometric": float(np.expm1(np.log1p(col).mean())),
                "loss_frequency": float((col < 0).mean()),
                "minimum": float(col.min()),
                "maximum": float(col.max()),
            }
            for key, col in zip(("stocks", "bonds", "cash", "inflation"), history.T, strict=True)
        },
        "stock_loss_20_frequency": float((history[:, 0] <= -0.20).mean()),
    }
