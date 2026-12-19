"""A private, self-contained HTML dashboard generated from Monarch snapshots."""

from nestegg.accounts import load_snapshot

from .model import build_dashboard
from .report import write_dashboard

__all__ = ["build_dashboard", "load_snapshot", "write_dashboard"]
