"""Validation at file, CLI, and domain-construction boundaries."""

from datetime import date
from math import isfinite


def finite_number(value, name, minimum=None):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")


def calendar_date(value, name):
    if type(value) is not date:
        raise ValueError(f"{name} must be a calendar date")


def known_fields(data, allowed, section):
    unknown = data.keys() - set(allowed)
    if unknown:
        raise ValueError(f"Unknown fields in {section}: {', '.join(sorted(unknown))}")
