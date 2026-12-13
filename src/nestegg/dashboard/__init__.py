"""A private, self-contained HTML dashboard generated from Monarch snapshots."""

from .model import build_dashboard, load_snapshot
from .report import write_dashboard

__all__ = ["build_dashboard", "load_snapshot", "write_dashboard"]
