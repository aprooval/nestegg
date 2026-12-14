"""Versioned, immutable user inputs; balances belong to the Monarch snapshot."""

import json
from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path


@dataclass(frozen=True)
class Expense:
    age: int
    amount: float
    years: int = 1
    label: str = "Major expense"

    def __post_init__(self):
        if type(self.age) is not int or type(self.years) is not int:
            raise ValueError("Expense age and duration must be integers")
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("An expense description is required")
        if not 60 <= self.age <= 119 or not 1 <= self.years <= 40:
            raise ValueError(
                "Expense age or duration is outside the modeled retirement period"
            )
        if not isfinite(self.amount) or self.amount < 0:
            raise ValueError("Expense amount must be finite and nonnegative")


@dataclass(frozen=True)
class Scenario:
    salary: (
        float  # Match-eligible gross salary, required; never inferred from deposits.
    )
    current_age: int = 32
    retirement_age: int = 65
    horizon: int = 100
    annual_spending: float = 250_000
    monthly_taxable: float = 2_000
    employer_match: float = 0.03
    employer_hsa: float = 0
    hsa_eligible: bool = True
    essential_fraction: float = 0.70
    healthcare: float = 7_000  # Included in spending, not added to it.
    healthcare_real_growth: float = 0.01
    hsa_qualified_fraction: float = 0.5
    social_security: float = 0
    social_security_age: int = 70
    spending_policy: str = "flexible"
    unknown_tax: str = "traditional"
    taxable_basis_fraction: float = 1
    hsa_ca_basis_fraction: float = 1
    unresolved_accounts: tuple[str, ...] = ()
    expenses: tuple[Expense, ...] = ()
    state: str = "CA"
    filing_status: str = "single"
    paths: int = 10_000
    seed: int = 20261213
    block_years: int = 5
    annual_fee: float = 0.001
    equity_dividend_yield: float = 0.02
    bond_income_yield: float = 0.03
    schema: str = "nestegg.retirement.scenario.v1"

    def __post_init__(self):
        if self.schema != "nestegg.retirement.scenario.v1":
            raise ValueError("Unsupported retirement scenario schema")
        for key in (
            "current_age",
            "retirement_age",
            "horizon",
            "social_security_age",
            "block_years",
        ):
            if type(getattr(self, key)) is not int:
                raise ValueError(f"{key} must be an integer")
        if (
            not 18 <= self.current_age < self.retirement_age <= 80
            or self.retirement_age < 60
        ):
            raise ValueError(
                "Use current age 18+ and retirement age 60–80, after current age"
            )
        if not self.retirement_age < self.horizon <= 120:
            raise ValueError("Horizon must follow retirement and be at most 120")
        if self.state != "CA" or self.filing_status != "single":
            raise ValueError("Only California / single is currently supported")
        if self.spending_policy not in {
            "fixed",
            "flexible",
        } or self.unknown_tax not in {"traditional", "roth"}:
            raise ValueError("Unsupported spending policy or unresolved-tax scenario")
        if type(self.paths) is not int or not 1 <= self.paths <= 50_000:
            raise ValueError("Paths must be an integer between 1 and 50,000")
        if (
            type(self.seed) is not int
            or not 0 <= self.seed < 2**64
            or self.block_years not in {1, 5, 10}
        ):
            raise ValueError(
                "Use a nonnegative 64-bit seed and 1, 5, or 10 year blocks"
            )
        for key in (
            "salary",
            "annual_spending",
            "monthly_taxable",
            "employer_hsa",
            "healthcare",
            "social_security",
        ):
            value = getattr(self, key)
            if not isfinite(value) or value < 0:
                raise ValueError(f"{key} must be finite and nonnegative")
        if self.salary <= 0 or self.annual_spending <= 0:
            raise ValueError(
                "Positive gross salary and retirement spending are required"
            )
        for key in (
            "employer_match",
            "essential_fraction",
            "hsa_qualified_fraction",
            "taxable_basis_fraction",
            "hsa_ca_basis_fraction",
            "annual_fee",
            "equity_dividend_yield",
            "bond_income_yield",
        ):
            if not isfinite(getattr(self, key)) or not 0 <= getattr(self, key) <= 1:
                raise ValueError(f"{key} must be a fraction between 0 and 1")
        if self.healthcare > self.annual_spending * self.essential_fraction:
            raise ValueError("Ordinary healthcare must fit inside the essential budget")
        if not 62 <= self.social_security_age <= 70:
            raise ValueError("Social Security claiming age must be 62–70")
        if (
            not isfinite(self.healthcare_real_growth)
            or not 0 <= self.healthcare_real_growth <= 0.10
        ):
            raise ValueError("Real healthcare growth must be between 0 and 10%")
        if not self.hsa_eligible and self.employer_hsa:
            raise ValueError("Employer HSA contributions require HSA eligibility")
        for expense in self.expenses:
            if (
                expense.age < self.retirement_age
                or expense.age + expense.years > self.horizon
            ):
                raise ValueError(
                    "Major expenses must fall within retirement and the horizon"
                )

    def to_dict(self):
        return asdict(self)


def scenario_from_dict(data: dict) -> Scenario:
    data = dict(data)
    data["expenses"] = tuple(Expense(**item) for item in data.get("expenses", []))
    data["unresolved_accounts"] = tuple(data.get("unresolved_accounts", []))
    return Scenario(**data)


def load_scenario(path: str | Path) -> Scenario:
    return scenario_from_dict(json.loads(Path(path).read_text()))
