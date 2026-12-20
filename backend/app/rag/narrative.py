"""P8.6 Narrative extraction: risk factors, litigation, objects of the offer, business strengths.

The AI writes short sentences; code and a judge pass decide what stays. A sentence survives only if
(1) its quote is on the cited page (flagged text never counts), (2) every number in it is in the
quote or in an accepted fact, (3) it has no investment-advice wording, and (4) the judge says the
quote supports it. Anything else is dropped with a reason. The output carries citations for the IC
note builder. The block is an AI draft: a person still reviews it. No number comes from the model.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.llm.contracts import DataLabel, Mode, Role
from app.llm.prompts.catalog import PREAMBLE, build_registry
from app.llm.prompts.registry import PromptRegistry, PromptSpec, render
from app.llm.router import Router
from app.llm.schemas import JudgeVerdict, NarrativeClaim, NarrativeClaims
from app.llm.structured import call_structured
from app.rag.index import HybridIndex
from app.trust.citation import quote_on_page
from app.trust.injection import build_document_block, scan_page
from app.trust.numbers import find_numbers
from app.trust.numeric_guard import Fact as GuardFact
from app.trust.numeric_guard import Periods, check_sentence

FORBIDDEN_WORDS = (
    "recommend",
    "should invest",
    "buy",
    "subscribe",
    "avoid",
    "attractive",
    "undervalued",
    "overvalued",
)
_FORBIDDEN_WHOLE = re.compile(
    r"\b(?:recommend\w*|should\s+invest|buy|subscribe|avoid|attractive|undervalued|overvalued)\b",
    re.IGNORECASE,
)


class Topic(StrEnum):
    RISK = "risk"
    LITIGATION = "litigation"
    OBJECTS = "objects"
    STRENGTHS = "strengths"


PROMPT_BY_TOPIC = {
    Topic.RISK: "narrative.risk",
    Topic.LITIGATION: "narrative.litigation",
    Topic.OBJECTS: "narrative.objects",
    Topic.STRENGTHS: "narrative.strengths",
}
SECTIONS_BY_TOPIC = {
    Topic.RISK: frozenset({"RISK_FACTORS"}),
    Topic.LITIGATION: frozenset({"LITIGATION"}),
    Topic.OBJECTS: frozenset({"OBJECTS_OF_ISSUE"}),
    Topic.STRENGTHS: frozenset({"OUR_BUSINESS"}),
}
QUERY_BY_TOPIC = {
    Topic.RISK: "risk factors that could adversely affect the business",
    Topic.LITIGATION: "outstanding litigation and proceedings against the company",
    Topic.OBJECTS: "objects of the offer utilisation of net proceeds",
    Topic.STRENGTHS: "our competitive strengths",
}
MAX_PAGES = 6


class Dropped(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    reason: str


class Sentence(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    quote: str
    page_index: int
    category: str


class Citation(BaseModel):
    model_config = ConfigDict(frozen=True)

    page_index: int
    quote: str


class NarrativeBlock(BaseModel):
    model_config = ConfigDict(frozen=True)

    block_id: str
    deal_id: str
    topic: str
    actor: str = "AI"
    status: str = "DRAFT_AI"
    template_only: bool = False
    text: str = ""
    sentences: tuple[Sentence, ...] = ()
    citations: tuple[Citation, ...] = ()
    dropped: tuple[Dropped, ...] = ()
    note: str = ""


def narrative_registry() -> PromptRegistry:
    """The Annex J prompts plus the business-strengths prompt."""
    registry = build_registry()
    risk = registry.get("narrative.risk")
    registry.register(
        PromptSpec(
            key="narrative.strengths", version="1", role=Role.EXTRACTION, system=PREAMBLE,
            template=risk.template.replace("Topic: risk", "Topic: business strengths"),
            variables=risk.variables, response_model=NarrativeClaims, golden=(),
        )
    )  # fmt: skip
    return registry


def advice_word(text: str) -> str | None:
    match = _FORBIDDEN_WHOLE.search(text)
    return match.group(0).lower() if match else None


def _numbers(text: str) -> set[Decimal]:
    return {t.canonical for t in find_numbers(text)}


def _fact_numbers(facts: Mapping[str, str]) -> set[Decimal]:
    return {n for value in facts.values() for n in _numbers(str(value))}


_TEMPLATE_TITLES = {
    Topic.RISK: "Risk Factors Summary",
    Topic.LITIGATION: "Outstanding Litigation Summary",
    Topic.OBJECTS: "Objects of the Offer Summary",
    Topic.STRENGTHS: "Business Strengths Summary",
}
_YEAR_IN_TEXT = re.compile(r"\b((?:19|20)\d{2})\b")


def _guard_facts(text: str, facts: Mapping[str, str]) -> tuple[list[GuardFact], Periods]:
    values: list[GuardFact] = []
    years: set[int] = {int(y) for y in _YEAR_IN_TEXT.findall(text)}
    sources = [text, *(str(v) for v in facts.values())]
    for idx, src in enumerate(sources):
        years.update(int(y) for y in _YEAR_IN_TEXT.findall(src))
        for jdx, tok in enumerate(find_numbers(src)):
            scale = tok.scale or Decimal(1)
            values.append(
                GuardFact(
                    id=f"g-{idx}-{jdx}",
                    value=tok.canonical,
                    display_scale=scale,
                    is_ratio=False,
                )
            )
    return values, Periods(years=frozenset(years))


def _check_claim(
    claim: NarrativeClaim,
    clean: Mapping[int, str],
    allowed: set[Decimal],
    accepted_facts: Mapping[str, str],
) -> str | None:
    page_text = clean.get(claim.page_marker)
    if page_text is None:
        return "PAGE_NOT_RETRIEVED"
    if not claim.quote.strip() or not quote_on_page(claim.quote, page_text):
        return "QUOTE_NOT_ON_PAGE"
    if advice_word(claim.text):
        return "ADVICE_WORDING"
    for token in find_numbers(claim.text):
        if token.canonical not in _numbers(claim.quote) | allowed:
            return "NUMBER_NOT_IN_QUOTE_OR_FACTS"
    guard_facts, periods = _guard_facts(claim.quote, accepted_facts)
    quote_words = frozenset(w.lower() for w in re.findall(r"[A-Za-z]+", claim.quote))
    guard = check_sentence(claim.text, guard_facts, periods, allowed_words=quote_words)
    if not guard.ok:
        return "NUMBER_NOT_IN_QUOTE_OR_FACTS"
    return None


def _judge(
    router: Router, registry: PromptRegistry, claim: NarrativeClaim, deal_id: str
) -> str | None:
    spec = registry.get("judge.entail")
    request = render(
        spec, {"sentence": claim.text, "quote": claim.quote},
        label=DataLabel.CONFIDENTIAL, deal_id=deal_id,
    )  # fmt: skip
    outcome = call_structured(router, request, JudgeVerdict)
    if outcome.parsed is None:
        return "JUDGE_UNAVAILABLE"
    return None if outcome.parsed.supported else "JUDGE_NOT_SUPPORTED"


def template_only_block(
    deal_id: str,
    topic: Topic,
    *,
    accepted_facts: Mapping[str, str] | None = None,
    pages: Mapping[int, str] | None = None,
    reason: str = "",
) -> NarrativeBlock:
    """Deterministic template-only fallback block when AI is disabled or unreachable (D11)."""
    block_id = hashlib.sha256(f"{deal_id}|{topic.value}".encode()).hexdigest()[:16]
    facts = accepted_facts or {}
    fact_lines = [f"- {k}: {facts[k]}" for k in sorted(facts)]
    page_note = (
        f"Retrieved source pages: {', '.join(str(p) for p in sorted(pages))}."
        if pages
        else "No retrieved pages attached."
    )
    body = [
        f"{_TEMPLATE_TITLES[topic]} (Template-only offline section; no AI narrative generated).",
        page_note,
        *fact_lines,
    ]
    text = "\n".join(body)
    suffix = f" ({reason})" if reason else ""
    return NarrativeBlock(
        block_id=block_id,
        deal_id=deal_id,
        topic=topic.value,
        actor="SYSTEM",
        status="TEMPLATE_ONLY",
        template_only=True,
        text=text,
        note=f"Template-only offline fallback{suffix}. Verified numbers only; review source pages.",
    )


def build_offline_sections(
    deal_id: str,
    *,
    accepted_facts: Mapping[str, str] | None = None,
    pages_by_topic: Mapping[Topic, Mapping[int, str]] | None = None,
) -> list[NarrativeBlock]:
    """Build deterministic template-only blocks across every narrative topic (D11)."""
    page_map = pages_by_topic or {}
    return [
        template_only_block(
            deal_id, topic, accepted_facts=accepted_facts, pages=page_map.get(topic)
        )
        for topic in Topic
    ]


def build_narrative(
    router: Router,
    *,
    deal_id: str,
    topic: Topic,
    pages: Mapping[int, str],
    accepted_facts: Mapping[str, str] | None = None,
    registry: PromptRegistry | None = None,
) -> NarrativeBlock:
    """One narrative block for a topic from retrieved pages ({page index: text})."""
    registry = registry or narrative_registry()
    block_id = hashlib.sha256(f"{deal_id}|{topic.value}".encode()).hexdigest()[:16]
    facts = accepted_facts or {}
    if router.settings.mode is Mode.OFF:
        return template_only_block(
            deal_id, topic, accepted_facts=facts, pages=pages, reason="offline mode"
        )
    clean = {p: scan_page(p, t).clean_text for p, t in pages.items()}
    document, _ = build_document_block(dict(pages))
    spec = registry.get(PROMPT_BY_TOPIC[topic])
    request = render(spec, {"document": document}, label=DataLabel.CONFIDENTIAL, deal_id=deal_id)
    outcome = call_structured(router, request, NarrativeClaims)
    if outcome.parsed is None:
        return template_only_block(
            deal_id,
            topic,
            accepted_facts=facts,
            pages=pages,
            reason=outcome.result.reason[:80],
        )
    allowed = _fact_numbers(facts)
    kept: list[Sentence] = []
    dropped: list[Dropped] = []
    for claim in outcome.parsed.claims:
        reason = _check_claim(claim, clean, allowed, facts) or _judge(
            router, registry, claim, deal_id
        )
        if reason:
            dropped.append(Dropped(text=claim.text, reason=reason))
            continue
        kept.append(Sentence(text=claim.text, quote=claim.quote,
                             page_index=claim.page_marker, category=claim.category))  # fmt: skip
    citations = tuple(Citation(page_index=s.page_index, quote=s.quote) for s in kept)
    return NarrativeBlock(
        block_id=block_id, deal_id=deal_id, topic=topic.value, sentences=tuple(kept),
        citations=citations, dropped=tuple(dropped),
    )  # fmt: skip


def retrieve_pages(
    index: HybridIndex,
    topic: Topic,
    *,
    document_id: str | None = None,
    max_pages: int = MAX_PAGES,
) -> dict[int, str]:
    """Pages of the topic's section found by hybrid search; chunk text is joined per page."""
    hits = index.search(
        QUERY_BY_TOPIC[topic],
        sections=SECTIONS_BY_TOPIC[topic],
        document_id=document_id,
    )
    pages: dict[int, str] = {}
    for hit in hits:
        page = hit.chunk.pdf_page_index
        if page not in pages and len(pages) >= max_pages:
            continue
        pages[page] = (pages.get(page, "") + "\n" + hit.chunk.text).strip()
    return pages


def topics() -> Sequence[Topic]:
    return tuple(Topic)
