"""P8.3: structured output (Annex J schemas), one repair attempt, validators, candidates only."""

from __future__ import annotations

import json
import sys
import types
from decimal import Decimal
from typing import Any, NoReturn

import pytest
from app.llm.contracts import ProviderError, ResultMode
from app.llm.providers import LiteLLMProvider, cloud_config
from app.llm.schemas import (
    FieldExtraction,
    NarrativeClaims,
    claim_numbers_in_quote,
    to_candidates,
)
from app.llm.structured import call_structured, extract_json_text, make_validator
from app.trust.citation import Candidate
from tests.unit.llm.fakes import make_request, three_tier

GOOD = json.dumps(
    {
        "items": [
            {
                "field_key": "rev_fy26",
                "value_text": "362.65",
                "quote": "Revenue 362.65",
                "page_marker": 41,
                "unit_text": "Rs. in crore",
            }
        ]
    }
)
BAD_SCHEMA = json.dumps({"items": [{"field_key": "x"}]})


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        pytest.param('```json\n{"a": 1}\n```', '{"a": 1}', id="code-fence"),
        pytest.param(
            'Here you go: {"a": {"b": "}"}} thanks',
            '{"a": {"b": "}"}}',
            id="prose-and-brace-in-string",
        ),
        pytest.param('{"a": "quote \\" inside"}', '{"a": "quote \\" inside"}', id="escaped-quote"),
        pytest.param("no json at all", "no json at all", id="no-json"),
    ],
)
def test_json_is_found_inside_fences_and_prose(raw: str, expected: str) -> None:
    assert extract_json_text(raw) == expected


@pytest.mark.unit
def test_valid_response_is_parsed_into_the_schema() -> None:
    h = three_tier()
    h.providers["primary"].default = GOOD

    out = call_structured(h.router, make_request(), FieldExtraction)

    assert out.parsed is not None and out.parsed.items[0].field_key == "rev_fy26"
    assert not out.needs_review


@pytest.mark.unit
def test_schema_failure_is_repaired_once_with_error_text_in_the_prompt() -> None:
    h = three_tier()
    h.providers["primary"].script = [BAD_SCHEMA, GOOD]

    out = call_structured(h.router, make_request(), FieldExtraction)

    assert out.parsed is not None
    repair_prompt = h.providers["primary"].requests[1].user
    assert "rejected" in repair_prompt and "value_text" in repair_prompt


@pytest.mark.unit
def test_failure_after_repair_goes_to_next_model_then_to_review() -> None:
    h = three_tier()
    for p in h.providers.values():
        p.default = BAD_SCHEMA

    out = call_structured(h.router, make_request(), FieldExtraction)

    assert out.parsed is None and out.needs_review
    assert out.result.mode is ResultMode.DETERMINISTIC
    assert all(len(p.real_calls) == 2 for p in h.providers.values())  # one try + one repair each


@pytest.mark.unit
def test_extra_validator_rejects_a_claim_with_a_number_missing_from_its_quote() -> None:
    claim = {
        "claims": [
            {
                "text": "One customer gives 55% of revenue.",
                "quote": "one customer gives 41% of revenue",
                "page_marker": 3,
                "category": "concentration",
            }
        ]
    }
    validate = make_validator(NarrativeClaims, [claim_numbers_in_quote])

    error = validate(json.dumps(claim))

    assert error is not None and "55" in error


@pytest.mark.unit
def test_schema_enforces_length_limits_and_forbids_extra_keys() -> None:
    validate = make_validator(NarrativeClaims)
    long_claim = {"claims": [{"text": "x" * 241, "quote": "q", "page_marker": 1, "category": "c"}]}
    extra_key = {"claims": [], "verdict": "approved"}

    assert validate(json.dumps(long_claim)) is not None
    assert validate(json.dumps(extra_key)) is not None  # a model cannot smuggle in a verdict


@pytest.mark.unit
def test_output_becomes_candidates_never_accepted_values() -> None:
    extraction = FieldExtraction.model_validate_json(GOOD)

    candidates = to_candidates(extraction, "ev-1")

    assert all(isinstance(c, Candidate) for c in candidates)
    assert candidates[0].evidence_id == "ev-1"
    assert not hasattr(candidates[0], "accepted")


@pytest.mark.unit
def test_litellm_adapter_returns_text_tokens_and_cost_without_live_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The adapter is exercised against a stub litellm module: no network, no key."""
    seen: dict[str, Any] = {}

    def completion(**kwargs: Any) -> types.SimpleNamespace:
        seen.update(kwargs)
        message = types.SimpleNamespace(content='{"ok": true}')
        usage = types.SimpleNamespace(prompt_tokens=11, completion_tokens=4)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=message)], usage=usage)

    stub = types.SimpleNamespace(completion=completion, completion_cost=lambda **_: 0.0042)
    monkeypatch.setitem(sys.modules, "litellm", stub)
    monkeypatch.setenv("FAKE_KEY_ENV", "test-value-not-a-key")
    provider = LiteLLMProvider(cloud_config("p", "m"), api_key_env="FAKE_KEY_ENV")

    response = provider.complete(make_request())

    assert response.text == '{"ok": true}'
    assert (response.input_tokens, response.output_tokens) == (11, 4)
    assert response.cost_usd == Decimal("0.0042")
    assert seen["temperature"] == 0.0 and seen["top_p"] == 1.0
    assert seen["response_format"] == {"type": "json_object"}


@pytest.mark.unit
def test_litellm_adapter_maps_exceptions_and_missing_key_is_a_bad_key_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class RateLimitError(Exception):
        status_code = 429

    def completion(**_: Any) -> NoReturn:
        raise RateLimitError("slow down")

    monkeypatch.setitem(sys.modules, "litellm", types.SimpleNamespace(completion=completion))
    monkeypatch.delenv("ABSENT_KEY_ENV", raising=False)

    with pytest.raises(ProviderError) as missing:
        LiteLLMProvider(cloud_config("p", "m"), api_key_env="ABSENT_KEY_ENV").complete(
            make_request()
        )
    with pytest.raises(ProviderError) as limited:
        LiteLLMProvider(cloud_config("p", "m")).complete(make_request())

    assert missing.value.status_code == 401
    assert limited.value.status_code == 429
