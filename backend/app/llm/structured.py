"""Structured output with one repair attempt (Annex J; Spec 10.3 VALIDATION_FAIL).

The router owns the repair loop and the chain: this module supplies the validator that turns a
pydantic schema plus extra rules into the router's `Validator`, and parses the final text.
A response that cannot be repaired comes back as `parsed=None` with the router's reason, and the
caller routes the item to review.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence

from pydantic import BaseModel, ValidationError

from app.llm.contracts import LLMRequest, LLMResult
from app.llm.router import Router, Validator

type ExtraCheck[T] = Callable[[T], str | None]
MAX_ERROR_CHARS = 500


def extract_json_text(text: str) -> str:
    """Strip code fences and surrounding prose; return the first balanced JSON object."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[1] if "\n" in stripped else ""
        stripped = stripped.rsplit("```", 1)[0]
    start = stripped.find("{")
    if start < 0:
        return stripped
    depth, in_string, escaped = 0, False, False
    for index in range(start, len(stripped)):
        char = stripped[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return stripped[start : index + 1]
    return stripped[start:]


def parse_model[T: BaseModel](text: str, model: type[T]) -> T:
    return model.model_validate_json(extract_json_text(text))


def _summarise(error: ValidationError) -> str:
    parts = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in error.errors()[:5]]
    return "; ".join(parts)[:MAX_ERROR_CHARS]


def make_validator[T: BaseModel](model: type[T], extra: Sequence[ExtraCheck[T]] = ()) -> Validator:
    """Router validator: schema first, then the extra validators. Returns error text or None."""

    def validate(text: str) -> str | None:
        try:
            parsed = parse_model(text, model)
        except ValidationError as error:
            return _summarise(error)
        except json.JSONDecodeError as error:  # pragma: no cover - pydantic wraps most cases
            return f"not valid JSON: {error.msg}"
        for check in extra:
            problem = check(parsed)
            if problem:
                return problem[:MAX_ERROR_CHARS]
        return None

    return validate


class StructuredResult[T: BaseModel](BaseModel):
    model_config = {"arbitrary_types_allowed": True, "frozen": True}

    parsed: T | None
    result: LLMResult

    @property
    def needs_review(self) -> bool:
        """True when the model path produced nothing usable: the field goes to a person."""
        return self.parsed is None


def call_structured[T: BaseModel](
    router: Router,
    request: LLMRequest,
    model: type[T],
    extra: Sequence[ExtraCheck[T]] = (),
) -> StructuredResult[T]:
    result = router.call(request, validate=make_validator(model, extra))
    if result.text is None:
        return StructuredResult[T](parsed=None, result=result)
    try:
        parsed = parse_model(result.text, model)
    except ValidationError:
        return StructuredResult[T](parsed=None, result=result)  # replay/cache of stale schema
    return StructuredResult[T](parsed=parsed, result=result)
