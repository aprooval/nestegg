"""Shared Monarch account source, classification, and balance reconciliation."""

import json
import re
from math import isfinite

from nestegg.core.validation import finite_number, known_fields

CATEGORIES = {
    "cash": "Cash",
    "tax_deferred": "Tax-deferred",
    "tax_free": "Tax-free",
    "after_tax": "After-tax",
    "unclassified": "Unclassified",
}


def unwrap(raw):
    if raw.get("isError"):
        raise ValueError("Monarch returned an error")
    if "structuredContent" in raw:
        return unwrap(raw["structuredContent"])
    if "result" in raw:
        return unwrap(
            json.loads(raw["result"]) if isinstance(raw["result"], str) else raw["result"]
        )
    if "content" in raw:
        return unwrap(json.loads(next(c["text"] for c in raw["content"] if c["type"] == "text")))
    return raw


def load_snapshot(path):
    with open(path) as f:
        return json.load(f)


def number(value):
    """Read a source number without hiding malformed or non-finite values."""
    if isinstance(value, bool):
        raise ValueError("Source numbers cannot be booleans")
    value = float(value)
    if not isfinite(value):
        raise ValueError("Source numbers must be finite")
    return value


def classification_config(config=None):
    """One file format for dashboard edits and retirement classifications."""
    config = {} if config is None else config
    known_fields(config, {"schema", "accounts", "classification_rules"}, "classification settings")
    schema = "nestegg.classifications.v1"
    if config.get("schema", schema) != schema:
        raise ValueError("Unsupported classification settings schema")
    accounts = config.get("accounts", {})
    for account_id, setting in accounts.items():
        known_fields(
            setting, {"category", "apr_percent", "monthly_payment"}, f"account {account_id}"
        )
        if "category" in setting and setting["category"] not in CATEGORIES:
            raise ValueError(f"Unknown asset category: {setting['category']}")
        for field in ("apr_percent", "monthly_payment"):
            if field in setting:
                finite_number(setting[field], field, 0)
        if setting.get("monthly_payment") == 0:
            raise ValueError("monthly_payment must be positive")
    rules = config.get("classification_rules", [])
    for rule in rules:
        known_fields(rule, {"match", "category"}, "classification rule")
        known_fields(rule["match"], {"institution", "name_pattern", "type"}, "classification match")
        if not rule["match"]:
            raise ValueError("Classification rules require at least one match field")
        if rule["category"] not in CATEGORIES:
            raise ValueError(f"Unknown asset category: {rule['category']}")
        if "name_pattern" in rule["match"]:
            re.compile(rule["match"]["name_pattern"])
    return {"schema": schema, "accounts": accounts, "classification_rules": rules}


def classify(account):
    """Account-level defaults; traditional/Roth mixtures need explicit overrides."""
    kind = str(account.get("subtype") or account["type"]).lower()
    name = account["name"].lower()
    text = kind + " " + name
    if "roth" in text or account_purpose(account) == "hsa" or kind in {"529", "529 plan"}:
        return "tax_free", "Tax-free assumes qualified withdrawals."
    if kind in {"checking", "savings", "cash", "cd", "money market", "depository"}:
        return "cash", ""
    if any(
        k in text
        for k in (
            "401k",
            "401(k)",
            "403b",
            "403(b)",
            "traditional ira",
            "rollover ira",
            "457",
            "sep ira",
            "simple ira",
        )
    ):
        return (
            "tax_deferred",
            "Assumed traditional/pre-tax; verify any Roth or after-tax component.",
        )
    if any(k in kind for k in ("brokerage", "taxable", "stock plan", "employee stock")):
        return "after_tax", ""
    return "unclassified", "Confirm this account's tax treatment."


def account_settings(account, config, *, include_account=True):
    """Persistent classification metadata matches accounts without storing balances."""
    setting = {}
    for rule in config.get("classification_rules", []):
        match = rule["match"]
        if number(account["balance"]) < 0:
            continue
        if (
            "institution" in match
            and str(account.get("institution", "")).casefold() != match["institution"].casefold()
        ):
            continue
        if "name_pattern" in match and not re.search(
            match["name_pattern"], account["name"], re.IGNORECASE
        ):
            continue
        if "type" in match and account["type"].casefold() != match["type"].casefold():
            continue
        setting["category"] = rule["category"]
    if include_account:
        setting.update(config.get("accounts", {}).get(str(account["id"]), {}))
    return setting


def account_metadata(account):
    notes = account.get("notes") or ""
    if "nestegg.account.v1" not in notes:
        return {}
    extra = json.loads(notes[notes.index("{") :])
    if extra["schema"] != "nestegg.account.v1":
        raise ValueError("Unsupported account metadata")
    return extra


def account_purpose(account):
    description = " ".join(str(account.get(k, "")) for k in ("name", "type", "subtype")).lower()
    if "529" in description:
        return "education"
    if re.search(r"\bhsa\b", description) or "health savings" in description:
        return "hsa"
    return "general"


def normalize_accounts(snapshot, config=None, unresolved_accounts=()):
    """Read balances/classifications without dashboard history or loan projections."""
    config = classification_config(config)
    raw_accounts = unwrap(snapshot["accounts"])
    account_ids = [str(account["id"]) for account in raw_accounts["accounts"]]
    if len(account_ids) != len(set(account_ids)):
        raise ValueError("Account IDs must be unique within a snapshot")
    unresolved = set(unresolved_accounts)
    if unresolved - set(account_ids):
        raise ValueError("Unresolved account selection contains unknown account IDs")
    accounts, notices = [], []
    for raw in raw_accounts["accounts"]:
        if (
            raw.get("closed")
            or raw.get("deactivated_at")
            or raw.get("include_in_net_worth") is False
        ):
            continue
        balance = number(raw["balance"])
        account_id = str(raw["id"])
        category, assumption = classify(raw)
        extra = {} if account_id in unresolved else account_metadata(raw)
        # TODO: Replace manually entered tax splits in Monarch account notes with
        # connected Roth/pre-tax source balances when Monarch exposes them.
        # These fixed statement amounts do not refresh with the account balance.
        allocations = [
            dict(a, amount=number(a["amount"])) for a in extra.get("asset_allocations", [])
        ]
        if allocations:
            for allocation in allocations:
                if allocation["category"] not in CATEGORIES or allocation["amount"] < 0:
                    raise ValueError(f"Invalid tax source for {raw['name']}")
            if abs(sum(a["amount"] for a in allocations) - balance) > 0.005:
                raise ValueError(
                    f"The recorded tax split for {raw['name']} does not match its current balance"
                )
            category, assumption = "mixed", "Manual split from Monarch account notes"
        setting = account_settings(raw, config, include_account=False)
        default_category = setting.get("category", category)
        default_allocations = [] if "category" in setting else allocations
        setting.update(config["accounts"].get(account_id, {}))
        if account_id in unresolved:
            setting["category"] = "unclassified"
        category = setting.get("category", category)
        if category not in CATEGORIES and not (category == "mixed" and allocations):
            raise ValueError(f"Unknown asset category: {category}")
        account = {
            "id": account_id,
            "name": raw["name"],
            "type": raw["type"],
            "institution": raw.get("institution", "Manual account"),
            "balance": balance,
            "category": category,
            "classification_note": "User classification" if "category" in setting else assumption,
        }
        account["allocations"] = [] if "category" in setting else allocations
        account["default_allocations"] = default_allocations
        account["default_category"] = default_category
        account["purpose"] = account_purpose(raw)
        account["repayment"] = extra.get("repayment", {})
        accounts.append(account)
    visible_assets = sum(a["balance"] for a in accounts if a["balance"] > 0)
    visible_liabilities = sum(-a["balance"] for a in accounts if a["balance"] < 0)
    assets = number(raw_accounts["total_asset_balance"])
    total_liabilities = abs(number(raw_accounts["total_liabilities_balance"]))
    net_worth = number(raw_accounts["total_balance"])
    excluded = raw_accounts.get("finicity_excluded", {})
    asset_gap = max(0, round(assets - visible_assets, 2))
    liability_gap = max(0, round(total_liabilities - visible_liabilities, 2))
    if assets < visible_assets - 0.01 or total_liabilities < visible_liabilities - 0.01:
        raise ValueError("Visible balances exceed Monarch's reported totals")
    if abs(net_worth - (assets - total_liabilities)) > 0.01:
        raise ValueError("Monarch's reported totals do not reconcile")
    if excluded:
        notices.append(
            f"{excluded['hidden_account_count']} account details are unavailable through this connection. "
            "Monarch's reported totals are retained; unmatched balances remain unclassified."
        )
    return {
        "accounts": accounts,
        "config": config,
        "totals": {"net_worth": net_worth, "assets": assets, "liabilities": total_liabilities},
        "coverage": {
            "hidden_count": excluded.get("hidden_account_count", 0),
            "institutions": excluded.get("institutions", []),
            "asset_gap": asset_gap,
            "liability_gap": liability_gap,
            "settings_url": excluded.get("conversion_url", ""),
        },
        "notices": notices,
    }
