"""Spend caps (Spec 10.3 budget trigger; FR-PUB-03). Decimal only."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

WARN_RATIO = Decimal("0.8")


@dataclass
class BudgetTracker:
    monthly_cap_usd: Decimal | None = None
    daily_cap_usd: Decimal | None = None
    monthly_spent: Decimal = Decimal("0")
    daily_spent: Decimal = Decimal("0")
    warned: bool = False
    warnings: list[str] = field(default_factory=list)

    def can_spend(self) -> bool:
        """False once a configured cap is reached."""
        if self.monthly_cap_usd is not None and self.monthly_spent >= self.monthly_cap_usd:
            return False
        return not (self.daily_cap_usd is not None and self.daily_spent >= self.daily_cap_usd)

    def record(self, cost_usd: Decimal) -> None:
        if cost_usd < 0:
            raise ValueError("cost cannot be negative")
        self.monthly_spent += cost_usd
        self.daily_spent += cost_usd
        if not self.warned and self._ratio() >= WARN_RATIO:
            self.warned = True
            self.warnings.append("AI spend has reached 80% of its cap")

    def _ratio(self) -> Decimal:
        ratios = [Decimal("0")]
        if self.monthly_cap_usd:
            ratios.append(self.monthly_spent / self.monthly_cap_usd)
        if self.daily_cap_usd:
            ratios.append(self.daily_spent / self.daily_cap_usd)
        return max(ratios)

    def reset_day(self) -> None:
        self.daily_spent = Decimal("0")

    def reset_month(self) -> None:
        self.monthly_spent = Decimal("0")
        self.daily_spent = Decimal("0")
        self.warned = False
