"""AI fallback reader (ADR-0055): AI proposes, code verifies, a person decides.

Runs only for mandatory fields the rules left empty, or where the blind second reader disagreed
with the rules. It sends only the 2 to 5 candidate pages (text) of a PUBLIC offer document to the
EXTRACTION role through the existing router (mode, kill switch, privacy gate, budget), temperature
0, JSON out. Every proposed row goes through `ai_verify.verify_proposal`:

- pass: a new candidate flagged `AI_ASSISTED_VERIFIED`, confidence below a rule reading, shown to
  the reviewer as AI-assisted, never auto-approved;
- fail: dropped; the field stays "Not available" and the rejection is an exception.

In a slot where the readers disagree the AI never adds a second value: it adds a second-opinion
flag to the rule value. Responses are cached by (document sha256, pages, field, prompt version),
so a rerun costs nothing. A per-document cap and the daily budget stop calls; what is left stays
deterministic. The API key is read only by the provider, from the environment; this module never
reads, logs, stores or echoes it.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.extract.bank_fields import confidence_for_basis, load_key_aliases
from app.llm.contracts import DataLabel, LLMRequest, Mode, ResultMode, Role
from app.llm.router import Router
from app.reading.ai_verify import (
    FIELD_SPECS,
    UNIT_SCALE,
    Proposal,
    Verdict,
    rank_pages,
    verify_proposal,
)
from app.reading.pipeline import FOUND, ExtractedCandidate, apply_cross_check

__all__ = [
    "AI_FLAG",
    "AI_SECOND_OPINION_FLAG",
    "FallbackCache",
    "FallbackOutcome",
    "FallbackSettings",
    "Proposal",
    "SpendLedger",
    "candidate_pages",
    "run_ai_fallback",
    "verify_proposal",
]

log = logging.getLogger(__name__)

PROMPT_KEY = "reading.ai_fallback"
PROMPT_VERSION = "ai_fallback.v1"
AI_FLAG = "AI_ASSISTED_VERIFIED"
AI_SECOND_OPINION_FLAG = "AI_SECOND_OPINION"
AI_AGREES_FLAG = "AI_AGREES_WITH_RULE"
AI_DIFFERS_FLAG = "AI_DIFFERS_FROM_RULE"
DISAGREE = "SECOND_READER_DISAGREE"
MAX_PAGES = 5
MAX_ROWS = 12
MIN_PERIOD_KEYS = 3
DEFAULT_FIELDS: tuple[str, ...] = tuple(FIELD_SPECS)
DEFAULT_PER_DOC_CAP = Decimal("0.25")
DEFAULT_DAILY_CAP = Decimal("10")
ZERO = Decimal("0")

SYSTEM_PROMPT = (
    "You read pages of a public Indian IPO offer document. Find the requested field on these pages "
    "only. Return JSON only, exactly: "
    '{"rows":[{"field":"<field>","period_end":"YYYY-MM-DD or empty for a cover figure",'
    '"value_as_printed":"<number exactly as printed, brackets and commas kept>",'
    '"unit":"INR_MILLION|INR_LAKH|INR_CRORE|INR_THOUSAND|INR|SHARES","page":<number in the '
    'PAGE marker>,"label_as_printed":"<row label exactly as printed>"}]}. '
    "Copy, never calculate, convert, round or guess. Take the unit from the table heading. "
    "When consolidated and standalone statements both appear, use consolidated. "
    'If the field is not printed on these pages return {"rows":[]}.'
)


@dataclass(frozen=True)
class FallbackSettings:
    enabled: bool = True
    per_doc_cap_usd: Decimal = DEFAULT_PER_DOC_CAP
    daily_cap_usd: Decimal = DEFAULT_DAILY_CAP
    fields: tuple[str, ...] = DEFAULT_FIELDS
    prompt_version: str = PROMPT_VERSION

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> FallbackSettings:
        source = os.environ if env is None else env
        killed = str(source.get("AI_KILL_SWITCH", "")).strip().lower() in {"1", "true", "yes"}
        mode = str(source.get("LLM_MODE", "off")).strip().lower()
        return cls(
            enabled=not killed and mode not in {"off", ""},
            per_doc_cap_usd=_decimal(source.get("LLM_PER_DOC_BUDGET_USD"), DEFAULT_PER_DOC_CAP),
            daily_cap_usd=_decimal(source.get("LLM_DAILY_BUDGET_USD"), DEFAULT_DAILY_CAP),
        )


def _decimal(raw: str | None, default: Decimal) -> Decimal:
    try:
        return Decimal(str(raw).split("#", 1)[0].strip()) if raw else default
    except InvalidOperation:
        return default


class FallbackCache:
    """Raw AI answers on disk, keyed by (doc sha256, pages, field, prompt version). No key, no
    page text: only the model's JSON answer is stored."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def _path(self, doc: str, pages: Sequence[int], key: str, version: str) -> Path:
        name = hashlib.sha256(
            f"{doc}|{','.join(map(str, pages))}|{key}|{version}".encode()
        ).hexdigest()[:32]
        return self.folder / doc[:16] / f"{key}__{name}.json"

    def get(self, doc: str, pages: Sequence[int], key: str, version: str) -> str | None:
        path = self._path(doc, pages, key, version)
        if not path.is_file():
            return None
        return str(json.loads(path.read_text(encoding="utf-8"))["text"])

    def put(self, doc: str, pages: Sequence[int], key: str, version: str, text: str) -> None:
        path = self._path(doc, pages, key, version)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"text": text}), encoding="utf-8")


class SpendLedger:
    """Cloud AI spend per UTC day, kept on disk so the daily budget holds across runs."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _load(self) -> dict[str, str]:
        if not self.path.is_file():
            return {}
        return dict(json.loads(self.path.read_text(encoding="utf-8")))

    def today(self) -> Decimal:
        return Decimal(self._load().get(_today(), "0"))

    def add(self, cost: Decimal) -> None:
        data = self._load()
        data[_today()] = str(Decimal(data.get(_today(), "0")) + cost)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=1), encoding="utf-8")


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


@dataclass(frozen=True)
class FallbackException:
    """A dropped AI proposal or a skipped field, for the exception report. No document text."""

    field: str
    period: str
    page: int
    reason: str


@dataclass(frozen=True)
class FallbackOutcome:
    candidates: tuple[ExtractedCandidate, ...]
    exceptions: tuple[FallbackException, ...] = ()
    calls: int = 0
    cache_hits: int = 0
    cost_usd: Decimal = ZERO
    stopped: str | None = None
    accepted: int = 0
    rejected: int = 0


@dataclass
class _State:
    exceptions: list[FallbackException] = field(default_factory=list)
    calls: int = 0
    cache_hits: int = 0
    cost: Decimal = ZERO
    stopped: str | None = None
    accepted: int = 0
    rejected: int = 0


def _base(key: str, aliases: Mapping[str, str]) -> str:
    base = key.split("[", 1)[0]
    return aliases.get(base, base)


def _slot(c: ExtractedCandidate, aliases: Mapping[str, str]) -> tuple[str, date | None]:
    return _base(c.field_key, aliases), c.period_end


def reporting_periods(candidates: Sequence[ExtractedCandidate]) -> tuple[date, ...]:
    """Period ends the rules read for at least three different financial keys (the columns)."""
    keys: dict[date, set[str]] = {}
    for c in candidates:
        if c.kind == "financial" and c.status == FOUND and c.period_end is not None:
            keys.setdefault(c.period_end, set()).add(c.field_key.split("[", 1)[0])
    return tuple(sorted((d for d, k in keys.items() if len(k) >= MIN_PERIOD_KEYS), reverse=True))


def candidate_pages(
    field_key: str, texts: Sequence[str], candidates: Sequence[ExtractedCandidate] = ()
) -> list[int]:
    """The 0-based pages sent for a field: at most MAX_PAGES, best first."""
    aliases = load_key_aliases()
    known = sorted({c.page_index0 for c in candidates if _base(c.field_key, aliases) == field_key})
    return rank_pages(field_key, texts, known, MAX_PAGES)


def _needs(
    key: str,
    candidates: Sequence[ExtractedCandidate],
    periods: Sequence[date],
    aliases: Mapping[str, str],
) -> bool:
    found = [c for c in candidates if c.status == FOUND and _base(c.field_key, aliases) == key]
    if any(DISAGREE in c.flags for c in found):
        return True
    if FIELD_SPECS[key].static or not periods:
        return not found
    have = {c.period_end for c in found}
    return any(p not in have for p in periods)


def _user_prompt(
    key: str, periods: Sequence[date], pages: Sequence[int], texts: Sequence[str]
) -> str:
    head = {
        "field": key,
        "meaning": FIELD_SPECS[key].meaning,
        "periods_wanted": [p.isoformat() for p in periods],
    }
    body = "\n".join(f"=== PAGE {i + 1} ===\n{texts[i]}" for i in pages)
    return json.dumps(head) + "\n" + body


def _validate(text: str) -> str | None:
    try:
        data = json.loads(text)
    except ValueError:
        return "not valid JSON"
    if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
        return 'expected an object with a "rows" list'
    return None


def _proposals(text: str, key: str) -> list[Proposal]:
    if _validate(text) is not None:
        return []
    out: list[Proposal] = []
    for row in json.loads(text)["rows"][:MAX_ROWS]:
        if not isinstance(row, dict):
            continue
        try:
            out.append(
                Proposal(
                    field=str(row.get("field") or key),
                    period_end=str(row.get("period_end") or ""),
                    value_as_printed=str(row.get("value_as_printed") or ""),
                    unit=str(row.get("unit") or "").upper(),
                    page=int(row.get("page") or 0),
                    label_as_printed=str(row.get("label_as_printed") or ""),
                )
            )
        except (TypeError, ValueError):
            continue
    return out


def _ask(
    key: str,
    pages: Sequence[int],
    prompt: str,
    *,
    doc: str,
    router: Router,
    cache: FallbackCache,
    settings: FallbackSettings,
    state: _State,
) -> str | None:
    cached = cache.get(doc, pages, key, settings.prompt_version)
    if cached is not None:
        state.cache_hits += 1
        return cached
    request = LLMRequest(
        role=Role.EXTRACTION,
        prompt_key=PROMPT_KEY,
        prompt_version=settings.prompt_version,
        system=SYSTEM_PROMPT,
        user=prompt,
        label=DataLabel.PUBLIC,
        temperature=0.0,
        json_mode=True,
    )
    before = router.budget.daily_spent
    result = router.call(request, validate=_validate)
    state.calls += 1
    state.cost += router.budget.daily_spent - before
    if result.mode is not ResultMode.MODEL or result.text is None:
        state.exceptions.append(FallbackException(key, "", 0, "AI_UNAVAILABLE"))
        log.info("ai_fallback field=%s outcome=deterministic", key)
        return None
    cache.put(doc, pages, key, settings.prompt_version, result.text)
    return result.text


def _ai_candidate(verdict: Verdict, proposal: Proposal) -> ExtractedCandidate:
    static = verdict.period is None
    return ExtractedCandidate(
        field_key=proposal.field,
        kind="fact" if static else "financial",
        status=FOUND,
        value_decimal=verdict.value,
        value_text=proposal.value_as_printed,
        period_key="STATIC" if static else f"ai:{verdict.period.isoformat()}",  # type: ignore[union-attr]
        period_end=verdict.period,
        scope=None,
        unit_scale=UNIT_SCALE.get(proposal.unit),
        page_index0=verdict.page_index0,
        box=None,
        excerpt=f"AI-assisted, verified on page {proposal.page}: {verdict.line}"[:128],
        confidence=confidence_for_basis("ai_assisted_verified"),
        flags=(AI_FLAG,),
    )


def _merge(
    verdict: Verdict,
    proposal: Proposal,
    out: list[ExtractedCandidate],
    periods: Sequence[date],
    aliases: Mapping[str, str],
) -> bool:
    """Add or flag; True when the proposal changed the list."""
    slot = (proposal.field, verdict.period)
    if periods and verdict.period is not None and verdict.period not in periods:
        return False
    same = [i for i, c in enumerate(out) if c.status == FOUND and _slot(c, aliases) == slot]
    if not same:
        out.append(_ai_candidate(verdict, proposal))
        return True
    disputed = [i for i in same if DISAGREE in out[i].flags]
    for i in disputed:
        c = out[i]
        tag = AI_AGREES_FLAG if c.value_decimal == verdict.value else AI_DIFFERS_FLAG
        out[i] = c.model_copy(update={"flags": (*c.flags, AI_SECOND_OPINION_FLAG, tag)})
    return bool(disputed)


def run_ai_fallback(
    candidates: Sequence[ExtractedCandidate],
    texts: Sequence[str],
    *,
    doc_sha256: str,
    router: Router,
    cache: FallbackCache,
    settings: FallbackSettings,
    public_document: bool = True,
    ledger: SpendLedger | None = None,
) -> FallbackOutcome:
    """Fill empty mandatory fields with verified AI readings (see module docstring)."""
    base = tuple(candidates)
    if not settings.enabled or router.mode is Mode.OFF:
        return FallbackOutcome(base, stopped="DETERMINISTIC")
    if not public_document:
        return FallbackOutcome(base, stopped="NOT_PUBLIC")
    aliases = load_key_aliases()
    periods = reporting_periods(base)
    out = list(base)
    state = _State()
    for key in settings.fields:
        if key not in FIELD_SPECS or not _needs(key, out, periods, aliases):
            continue
        if state.cost >= settings.per_doc_cap_usd:
            state.stopped = "PER_DOC_CAP"
            break
        if ledger is not None and ledger.today() >= settings.daily_cap_usd:
            state.stopped = "DAILY_CAP"
            break
        _one_field(
            key, texts, out, periods, aliases, doc_sha256, router, cache, settings, state, ledger
        )
    changed = out != list(base)
    final = apply_cross_check(out)[0] if changed else out
    return FallbackOutcome(
        candidates=tuple(final),
        exceptions=tuple(state.exceptions),
        calls=state.calls,
        cache_hits=state.cache_hits,
        cost_usd=state.cost,
        stopped=state.stopped,
        accepted=state.accepted,
        rejected=state.rejected,
    )


def _one_field(
    key: str,
    texts: Sequence[str],
    out: list[ExtractedCandidate],
    periods: Sequence[date],
    aliases: Mapping[str, str],
    doc: str,
    router: Router,
    cache: FallbackCache,
    settings: FallbackSettings,
    state: _State,
    ledger: SpendLedger | None,
) -> None:
    pages = candidate_pages(key, texts, out)
    if not pages:
        state.exceptions.append(FallbackException(key, "", 0, "NO_CANDIDATE_PAGE"))
        return
    spent = state.cost
    text = _ask(
        key,
        pages,
        _user_prompt(key, periods, pages, texts),
        doc=doc,
        router=router,
        cache=cache,
        settings=settings,
        state=state,
    )
    if ledger is not None and state.cost > spent:
        ledger.add(state.cost - spent)
    if text is None:
        return
    for proposal in _proposals(text, key):
        if proposal.field != key:
            continue
        verdict = verify_proposal(proposal, texts, pages)
        if not verdict.accepted:
            state.rejected += 1
            state.exceptions.append(
                FallbackException(key, proposal.period_end, proposal.page, verdict.reason)
            )
            log.info("ai_fallback rejected field=%s reason=%s", key, verdict.reason)
            continue
        if _merge(verdict, proposal, out, periods, aliases):
            state.accepted += 1
