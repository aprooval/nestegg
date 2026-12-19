"""Normalize Monarch data without inventing hidden accounts or repayment terms."""

import calendar
import json
from datetime import date, timedelta
from math import isfinite

from nestegg.accounts import CATEGORIES, account_settings, normalize_accounts, number, unwrap


def liability_kind(account):
    """Keep revolving cards and other liabilities separate from installment loans."""
    kind = str(account.get("subtype") or account["type"]).lower().replace("_", " ")
    if "credit" in kind and "card" in kind:
        return "credit_card"
    if any(label in kind for label in ("loan", "student", "auto", "mortgage", "heloc")):
        return "loan"
    return "other"


def month_date(start, months):
    value = start.year * 12 + start.month - 1 + months
    year, month = divmod(value, 12)
    month += 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def project(groups, payment, start, max_months=1200, frequency="monthly"):
    """Monthly simple interest on principal; interest-first group payments.

    Total payment allocated by original principal share. Freed group allocations
    target the highest remaining APR. First payment is one month after start.
    """
    if not groups:
        raise ValueError("At least one loan group is required")
    if frequency not in {"monthly", "biweekly"}:
        raise ValueError(f"Unsupported payment frequency: {frequency}")
    if payment is not None and (not isfinite(payment) or payment <= 0):
        raise ValueError("Payment must be finite and positive")
    for g in groups:
        for field in ("principal", "interest", "apr"):
            if field == "apr" and g[field] is None:
                continue
            if not isfinite(g[field]) or g[field] < 0:
                raise ValueError("Loan principal, interest, and APR must be finite and nonnegative")
    if payment is None:
        return {"status": "missing", "reason": "Payment needed", "points": []}
    if any(g["apr"] is None for g in groups):
        return {"status": "missing", "reason": "Interest rate needed", "points": []}
    principal = [g["principal"] for g in groups]
    interest = [g["interest"] for g in groups]
    total = sum(principal)
    weights = [p / total if total else 1 / len(groups) for p in principal]
    order = sorted(range(len(groups)), key=lambda i: -groups[i]["apr"])
    paid = interest_paid = new_interest = 0.0
    points = [{"month": 0, "date": str(start), "balance": round(sum(principal) + sum(interest), 2)}]

    def pay(i, amount):
        nonlocal interest_paid
        amount = min(amount, principal[i] + interest[i])
        accrued = min(interest[i], amount)
        interest[i] -= accrued
        interest_paid += accrued
        principal[i] = max(0, principal[i] - (amount - accrued))
        return amount

    if points[0]["balance"] <= 0:
        return {
            "status": "paid",
            "months": 0,
            "payoff_date": str(start),
            "interest_paid": 0,
            "new_interest": 0,
            "total_paid": 0,
            "points": points,
        }
    limit = max_months if frequency == "monthly" else int(max_months * 26 / 12)
    for period in range(1, limit + 1):
        when = (
            month_date(start, period)
            if frequency == "monthly"
            else start + timedelta(days=period * 14)
        )
        for i, g in enumerate(groups):
            addition = principal[i] * g["apr"] * (1 / 12 if frequency == "monthly" else 14 / 365)
            interest[i] += addition
            new_interest += addition
        used = sum(pay(i, payment * weight) for i, weight in enumerate(weights))
        available = max(0, payment - used)
        for i in order:
            extra = pay(i, available)
            available -= extra
            used += extra
        paid += used
        remaining = sum(principal) + sum(interest)
        elapsed = period if frequency == "monthly" else (when - start).days / 365.2425 * 12
        points.append({"month": elapsed, "date": str(when), "balance": round(remaining, 2)})
        if remaining < 1e-8:
            return {
                "status": "projected",
                "months": round(elapsed, 1),
                "periods": period,
                "frequency": frequency,
                "payoff_date": points[-1]["date"],
                "interest_paid": round(interest_paid, 2),
                "new_interest": round(new_interest, 2),
                "total_paid": round(paid, 2),
                "points": points,
            }
    return {
        "status": "not_amortizing",
        "reason": "Not repaid within the 100-year model limit",
        "points": [],
    }


def loan_metadata(account):
    notes = account.get("notes") or ""
    if "nestegg.student_loans.v1" not in notes:
        return None
    raw = json.loads(notes[notes.index("{") :])
    if raw["schema"] != "nestegg.student_loans.v1":
        raise ValueError("Unsupported loan metadata")
    groups = [
        {
            "name": g["name"],
            "principal": number(g["principal"]),
            "interest": number(g["accrued_interest"]),
            "apr": number(g["apr_percent"]) / 100,
        }
        for g in raw["loans"]
    ]
    expected = sum(g["principal"] + g["interest"] for g in groups)
    if abs(expected - abs(number(account["balance"]))) > 0.005:
        raise ValueError("Monarch account balance and group breakdown do not reconcile")
    return dict(raw, groups=groups)


def recorded_loan_history(snapshot, account_id, current_balance, as_of, metadata=None):
    """Join recorded predecessor history to the replacement without a false payoff.

    A closed predecessor reads zero from closure onward; those later observations
    are omitted. The replacement's current observation is the forecast boundary.
    Past balances are never reconstructed from today's rate or payment.
    """
    histories = snapshot.get("account_history", {})
    current_id = str(account_id)
    sources = [(current_id, None)]
    if metadata and metadata.get("replaces_account_id"):
        sources.insert(
            0,
            (
                str(metadata["replaces_account_id"]),
                date.fromisoformat(metadata["replacement_date"]),
            ),
        )
    points = {}
    for source_id, before in sources:
        raw = unwrap(histories.get(source_id, {"snapshots": []}))
        for row in raw["snapshots"]:
            when = date.fromisoformat(row["date"])
            value = number(row["balance"])
            if when > as_of or (before and when >= before):
                continue
            points[str(when)] = {"date": str(when), "balance": abs(value), "account_id": source_id}
    # Also accept per-account observations in an unfiltered household history.
    for row in unwrap(snapshot["history"])["snapshots"]:
        when = date.fromisoformat(row["date"])
        if when > as_of:
            continue
        for source_id, before in sources:
            if before and when >= before:
                continue
            account = next(
                (a for a in row.get("account_balances", []) if str(a["account_id"]) == source_id),
                None,
            )
            if account is not None and str(when) not in points:
                value = number(account["balance"])
                points[str(when)] = {
                    "date": str(when),
                    "balance": abs(value),
                    "account_id": source_id,
                }
    points[str(as_of)] = {"date": str(as_of), "balance": current_balance, "account_id": current_id}
    return sorted(points.values(), key=lambda row: row["date"])


def build_dashboard(snapshot, config=None):
    config = {} if config is None else config
    as_of = date.fromisoformat(snapshot["as_of"])
    normalized = normalize_accounts(snapshot, config)
    raw_history = unwrap(snapshot["history"])
    raw_by_id = {str(a["id"]): a for a in unwrap(snapshot["accounts"])["accounts"]}
    accounts = normalized["accounts"]
    loans, liabilities = [], []
    for account in accounts:
        raw = raw_by_id[account["id"]]
        balance = account["balance"]
        account_id = account["id"]
        if balance >= 0:
            continue
        liability = {
            "id": account_id,
            "name": raw["name"],
            "type": raw["type"],
            "kind": liability_kind(raw),
            "balance": abs(balance),
            "groups": [],
        }
        liabilities.append(liability)
        if liability["kind"] != "loan":
            continue
        metadata = loan_metadata(raw)
        setting = account_settings(raw, config)
        repayment = account["repayment"]
        apr_percent = setting.get(
            "apr_percent", repayment.get("apr_percent", raw.get("interest_rate", raw.get("apr")))
        )
        if apr_percent is not None:
            apr_percent = number(apr_percent)
        frequency = repayment.get("payment_frequency", "monthly")
        payment = setting.get(
            "monthly_payment", repayment.get("payment_amount", raw.get("minimum_payment"))
        )
        if payment is not None:
            payment = number(payment)
        if "monthly_payment" in setting:
            frequency = "monthly"
        payment_source = "Monarch account details" if payment is not None else "Not available"
        groups = [
            {
                "name": raw["name"],
                "principal": abs(balance),
                "interest": 0,
                "apr": apr_percent / 100 if apr_percent is not None else None,
            }
        ]
        if metadata:
            groups = metadata["groups"]
            principal = sum(g["principal"] for g in groups)
            apr_percent = (
                (sum(g["principal"] * g["apr"] for g in groups) / principal * 100)
                if principal
                else 0
            )
            if payment is None:
                standard = next(
                    (
                        o
                        for o in metadata.get("repayment_options", [])
                        if o.get("payment_type") == "fixed"
                    ),
                    None,
                )
                if standard:
                    payment = number(standard["initial_monthly_payment"])
                    payment_source = f"{standard['name']} quote · planning assumption"
        if "monthly_payment" in setting:
            payment_source = "User planning assumption"
        projection = project(groups, payment, as_of, frequency=frequency)
        loan = {
            "id": account_id,
            "name": raw["name"],
            "type": raw["type"],
            "balance": abs(balance),
            "apr_percent": apr_percent,
            "monthly_payment": payment if frequency == "monthly" else None,
            "payment_amount": payment,
            "payment_frequency": frequency,
            "monthly_equivalent": payment * 26 / 12
            if payment is not None and frequency == "biweekly"
            else payment,
            "payment_source": "User planning assumption"
            if any(k in setting for k in ("monthly_payment", "apr_percent"))
            else "User-reported account notes"
            if repayment
            else payment_source,
            "groups": groups,
            "projection": projection,
            "history": recorded_loan_history(snapshot, account_id, abs(balance), as_of, metadata),
            "includes_predecessor_history": bool(metadata and metadata.get("replaces_account_id")),
        }
        liability["groups"] = groups
        loans.append(loan)
    history = []
    for row in raw_history["snapshots"]:
        when = date.fromisoformat(row["date"])
        if when <= as_of:
            history.append(
                {
                    "date": str(when),
                    "net_worth": number(row["net_worth"]),
                    "assets": number(row["assets_balance"]),
                    "liabilities": number(row["liabilities_balance"]),
                }
            )
    # The current headline and chart endpoint use the same account snapshot.
    history = [r for r in history if r["date"] != str(as_of)]
    history.append(
        {
            "date": str(as_of),
            "net_worth": normalized["totals"]["net_worth"],
            "assets": normalized["totals"]["assets"],
            "liabilities": -normalized["totals"]["liabilities"],
        }
    )
    history = sorted({r["date"]: r for r in history}.values(), key=lambda r: r["date"])
    return dict(
        normalized,
        as_of=str(as_of),
        source=snapshot.get("source", "Monarch Money"),
        loans=loans,
        liabilities=liabilities,
        history=history,
        categories=CATEGORIES,
    )
