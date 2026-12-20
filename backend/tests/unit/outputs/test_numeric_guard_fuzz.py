"""Deterministic adversarial claims cannot borrow unrelated sourced blocks."""

import random
from datetime import date
from decimal import Decimal

import pytest
from app.outputs.numeric_guard import (
    EvidenceBlock,
    NumericUnsupported,
    validate_sentence,
)


def test_invented_numeric_date_unit_and_indian_comma_claims() -> None:
    rng = random.Random(1604)
    blocks = {
        "amount": EvidenceBlock("amount", "FACT", Decimal("52.90"), "crore", "SYNTHETIC.RHP.p7"),
        "date": EvidenceBlock("date", "FACT", date(2026, 10, 14), "date", "SYNTHETIC.anchor.p1"),
    }
    attached = ("amount", "date")
    claims = []
    for _ in range(40):
        claims.append(f"Revenue was {rng.randrange(100, 999)} crore.")
        claims.append(f"Allotted on 2026-10-{rng.choice([1, 2, 3, 15, 16, 17, 28]):02}.")
        claims.append(f"Revenue was 52.90 {rng.choice(['lakh', 'million'])}.")
        indian_number = f"{rng.randrange(1, 9)},{rng.randrange(10, 99)},{rng.randrange(100, 999)}"
        claims.append(f"Issue size was {indian_number} shares.")
    claims.append("Issue size was 1,23,456 shares.")
    for claim in claims:
        with pytest.raises(NumericUnsupported):
            validate_sentence(claim, blocks, attached)
