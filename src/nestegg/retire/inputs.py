"""Monarch adapter. No balance constants or credentials in scenario profiles."""

import json
from copy import deepcopy
from dataclasses import dataclass, field

from nestegg.dashboard.model import build_dashboard, number, unwrap


@dataclass(frozen=True)
class Portfolio:
    taxable: float = 0
    traditional: float = 0
    roth: float = 0
    hsa: float = 0
    unresolved: float = 0
    cash_excluded: float = 0
    liabilities: float = 0
    as_of: str = ""
    sources: tuple[dict, ...] = field(default_factory=tuple)

    @property
    def invested(self):
        return self.taxable + self.traditional + self.roth + self.hsa + self.unresolved

    def __post_init__(self):
        for name in (
            "taxable",
            "traditional",
            "roth",
            "hsa",
            "unresolved",
            "cash_excluded",
            "liabilities",
        ):
            if number(getattr(self, name)) < 0:
                raise ValueError(f"{name} must be nonnegative")


def import_portfolio(snapshot, config=None, unresolved_accounts=()) -> Portfolio:
    """Use dashboard's source contract; stale manual splits require an explicit choice.

    Classification policy is shared. Simulation alternatives never write to Monarch
    or modify the caller's snapshot/configuration.
    """
    snapshot = deepcopy(snapshot)
    config = deepcopy(config) if config is not None else {}
    raw = unwrap(snapshot["accounts"])
    requested = set(unresolved_accounts)
    available = {str(a["id"]) for a in raw["accounts"]}
    if requested - available:
        raise ValueError("Unresolved account selection contains unknown account IDs")
    for account in raw["accounts"]:
        if str(account["id"]) in requested:
            # The user deliberately discards the stale split for this simulation.
            account["notes"] = ""
            config.setdefault("accounts", {}).setdefault(str(account["id"]), {})["category"] = (
                "unclassified"
            )
    snapshot["accounts"] = raw
    dashboard = build_dashboard(snapshot, config)
    totals = dict(
        taxable=0.0, traditional=0.0, roth=0.0, hsa=0.0, unresolved=0.0, cash_excluded=0.0
    )
    sources = []
    mapping = {
        "cash": "cash_excluded",
        "tax_deferred": "traditional",
        "tax_free": "roth",
        "after_tax": "taxable",
        "unclassified": "unresolved",
    }
    raw_by_id = {str(a["id"]): a for a in raw["accounts"]}
    for account in dashboard["accounts"]:
        if account["balance"] < 0:
            continue
        source = raw_by_id[account["id"]]
        description = " ".join(str(source.get(k, "")) for k in ("name", "type", "subtype")).lower()
        is_hsa = "hsa" in description or "health savings" in description
        if "529" in description:
            raise ValueError(
                "529 assets cannot fund general retirement spending; explicitly exclude them first"
            )
        allocations = account["allocations"] or [
            {"category": account["category"], "amount": account["balance"]}
        ]
        for allocation in allocations:
            bucket = "hsa" if is_hsa else mapping[allocation["category"]]
            totals[bucket] += allocation["amount"]
            sources.append(
                {
                    "name": account["name"],
                    "bucket": bucket,
                    "amount": allocation["amount"],
                    "balance_source": "Monarch snapshot",
                    "classification_source": account["classification_note"],
                }
            )
    visible = sum(totals.values())
    if abs(visible - dashboard["totals"]["assets"]) > 0.01:
        raise ValueError(
            "Monarch asset coverage does not reconcile; refresh the snapshot before projecting"
        )
    return Portfolio(
        **totals,
        liabilities=dashboard["totals"]["liabilities"],
        as_of=snapshot["as_of"],
        sources=tuple(sources),
    )


def stale_splits(snapshot):
    """Return actionable stale records before invoking the strict shared loader."""
    stale = []
    for account in unwrap(snapshot["accounts"])["accounts"]:
        notes = account.get("notes") or ""
        if "nestegg.account.v1" in notes:
            metadata = json.loads(notes[notes.index("{") :])
            allocations = metadata.get("asset_allocations", [])
            if (
                allocations
                and abs(sum(number(a["amount"]) for a in allocations) - number(account["balance"]))
                > 0.005
            ):
                stale.append((str(account["id"]), account["name"]))
    return stale
