"""T-TRU-43..: redaction (Spec 11.8) and the AI write permission (AC-AI-6, BR-02)."""

from __future__ import annotations

import pytest
from app.trust.permissions import (
    AI_ALLOWED,
    Action,
    ActorKind,
    PermissionDeniedError,
    authorize,
)
from app.trust.redaction import mask_secrets, redact, verhoeff_valid


def make_aadhaar(first11: str) -> str:
    for check in "0123456789":
        if verhoeff_valid(first11 + check):
            return first11 + check
    raise AssertionError("unreachable")


AADHAAR = make_aadhaar("23456789012")


@pytest.mark.unit
def test_t_tru_43_pan_is_redacted() -> None:
    result = redact("Promoter PAN ABCDE1234F holds shares.")

    assert "ABCDE1234F" not in result.text
    assert result.counts == {"PAN": 1}


@pytest.mark.unit
@pytest.mark.parametrize(
    "fmt", ["{0}", "{1} {2} {3}", "{1}-{2}-{3}"], ids=["plain", "spaced", "dashed"]
)
def test_t_tru_44_valid_aadhaar_is_redacted_in_any_grouping(fmt: str) -> None:
    text = fmt.format(AADHAAR, AADHAAR[:4], AADHAAR[4:8], AADHAAR[8:])

    result = redact(f"Aadhaar: {text}.")

    assert AADHAAR[:4] not in result.text
    assert result.counts == {"AADHAAR": 1}


@pytest.mark.unit
def test_t_tru_45_twelve_digit_figure_failing_checksum_is_not_redacted() -> None:
    figure = "234567890123"
    assert not verhoeff_valid(figure)

    assert redact(f"Paid-up value {figure}").text.endswith(figure)


@pytest.mark.unit
def test_t_tru_46_grouped_money_is_not_mistaken_for_aadhaar() -> None:
    text = "Total 2,34,567,890,123 and 1234.5678"

    assert redact(text).text == text


@pytest.mark.unit
def test_t_tru_47_email_and_indian_phone_are_redacted() -> None:
    result = redact("Contact a.b@example.com or +91 98765 43210.")

    assert "example.com" not in result.text and "98765" not in result.text
    assert result.counts == {"EMAIL": 1, "PHONE": 1}


@pytest.mark.unit
def test_t_tru_48_company_text_is_untouched() -> None:
    text = "Revenue from operations 362.65 crore; CIN U12345MH2010PTC123456."

    assert redact(text).text == text


@pytest.mark.unit
def test_t_tru_49_api_keys_are_masked_for_logs() -> None:
    fake = "sk-" + "a1b2c3d4e5f6g7h8i9j0"  # shaped like a key, not a real one

    assert fake not in mask_secrets(f"calling with {fake} now")


@pytest.mark.unit
@pytest.mark.parametrize(
    "action",
    [a for a in Action if a not in AI_ALLOWED],
    ids=lambda a: f"AC-AI-6-ai-denied-{a.value}",
)
def test_t_tru_50_ai_actor_cannot_write_accepted_values_verdicts_or_approvals(
    action: Action,
) -> None:
    with pytest.raises(PermissionDeniedError):
        authorize(ActorKind.AI, action)


@pytest.mark.unit
def test_t_tru_51_ai_actor_may_read_propose_draft_and_flag_only() -> None:
    for action in AI_ALLOWED:
        authorize(ActorKind.AI, action)
    assert {a.value for a in AI_ALLOWED} == {
        "read_evidence",
        "propose_candidate",
        "draft_text",
        "flag_for_review",
    }


@pytest.mark.unit
def test_t_tru_52_human_may_accept_and_approve() -> None:
    authorize(ActorKind.HUMAN, Action.ACCEPT_VALUE)
    authorize(ActorKind.HUMAN, Action.APPROVE)
