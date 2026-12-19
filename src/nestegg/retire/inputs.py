"""Monarch adapter. No balance constants or credentials in scenario profiles."""

from dataclasses import dataclass, field
from datetime import date

from nestegg.accounts import account_metadata, normalize_accounts, number, unwrap
from nestegg.core.validation import finite_number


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
            finite_number(getattr(self, name), name, 0)


def import_portfolio(snapshot, config=None, unresolved_accounts=()) -> Portfolio:
    """Use dashboard's source contract; stale manual splits require an explicit choice.

    Classification policy is shared. Simulation alternatives never write to Monarch
    or modify the caller's snapshot/configuration.
    """
    as_of = date.fromisoformat(snapshot["as_of"])
    accounts = normalize_accounts(snapshot, config, unresolved_accounts)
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
    for account in accounts["accounts"]:
        if account["balance"] < 0:
            continue
        if account["purpose"] == "education":
            raise ValueError(
                "529 assets cannot fund general retirement spending; explicitly exclude them first"
            )
        allocations = account["allocations"] or [
            {"category": account["category"], "amount": account["balance"]}
        ]
        for allocation in allocations:
            bucket = "hsa" if account["purpose"] == "hsa" else mapping[allocation["category"]]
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
    if abs(visible - accounts["totals"]["assets"]) > 0.01:
        raise ValueError(
            "Monarch asset coverage does not reconcile; refresh the snapshot before projecting"
        )
    return Portfolio(
        **totals,
        liabilities=accounts["totals"]["liabilities"],
        as_of=as_of.isoformat(),
        sources=tuple(sources),
    )


def stale_splits(snapshot):
    """Return actionable stale records before invoking the strict shared loader."""
    stale = []
    for account in unwrap(snapshot["accounts"])["accounts"]:
        notes = account.get("notes") or ""
        if "nestegg.account.v1" in notes:
            metadata = account_metadata(account)
            allocations = metadata.get("asset_allocations", [])
            if (
                allocations
                and abs(sum(number(a["amount"]) for a in allocations) - number(account["balance"]))
                > 0.005
            ):
                stale.append((str(account["id"]), account["name"]))
    return stale
