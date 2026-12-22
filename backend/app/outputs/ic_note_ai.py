"""Optional AI wording for the IC note: a short business overview, strengths and risks.

It runs only when AURA_NOTE_AI is on and a reasoning model and its key are configured. The model
gets the figures already in the note and the offer document's own strengths and risk text. Its
answer is checked before use: any sentence with a number that is not in that material, or with
recommendation words, is dropped. On any failure the note is built without AI text.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Mapping, Sequence

from app.llm.contracts import LLMRequest, Role
from app.llm.factory import router_from_env
from app.outputs.ic_note import AiDraft, IcNote, numbers_in_note

_LOG = logging.getLogger(__name__)
PROMPT_KEY = "ic_note_narrative"
PROMPT_VERSION = "3"
_SKIP_IN_DIGEST = frozenset({"Recommendation Fields", "Proposed By and Checked By"})
MAX_EXCERPT_CHARS = 7000
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_DECISION_WORDS = re.compile(
    r"\b(recommend\w*|subscribe|subscription advised|buy|sell|avoid|attractive(ly)? priced|"
    r"undervalued|overvalued|should invest|invest in|"
    # Valuation judgements: comparing the price with peers is the reviewer's call, not the AI's.
    r"peers?|expensive|cheap(ly)?|richly|premium|discount to|higher end|lower end|"
    r"fully priced|fair(ly)? valued|stretched)\b",
    re.IGNORECASE,
)
SYSTEM = (
    "You draft wording for a bank's internal IPO appraisal note. Write plain, neutral, "
    "professional English for a credit committee. Use only the material given. Do not add any "
    "number, date or name that is not in the material. Never give an investment view, rating "
    "or recommendation, and never say whether to subscribe. Do not describe the price or valuation "
    "(for example against peers). Answer only with JSON."
)
INSTRUCTIONS = (
    "Return JSON with keys: overview (string, 60 to 90 words: what the company does, its "
    "industry and the offer in one paragraph), strengths (list of 4 or 5 short sentences, "
    "each summarising one strength stated in the offer document's strengths text; do not add "
    "any strength that text does not state), strategies (list of 3 or 4 short sentences, each "
    "summarising one strategy stated in the offer document's strategies text), risks (list "
    "of 5 or 6 short sentences taken from the offer document's risk factors and from the "
    "figures, such as a loss in the latest "
    "period or high valuation multiples stated as facts)."
)


def note_ai_enabled(env: Mapping[str, str] | None = None) -> bool:
    source = os.environ if env is None else env
    return str(source.get("AURA_NOTE_AI", "")).strip().lower() in {"1", "on", "true", "yes"}


def _note_digest(note: IcNote) -> str:
    lines: list[str] = []
    for section in note.sections:
        if section.ai_draft or section.title in _SKIP_IN_DIGEST:
            continue
        lines.append(f"## {section.title}")
        for block in section.blocks:
            if block.text:
                lines.append(block.text)
            if block.header:
                lines.append(" | ".join(block.header))
            lines.extend(" | ".join(row) for row in block.rows)
    return "\n".join(lines)


def _allowed_numbers(note: IcNote, excerpts: Sequence[str]) -> frozenset[str]:
    found = set(numbers_in_note(note))
    for text in excerpts:
        found.update(m.replace(",", "") for m in _NUMBER.findall(text))
    return frozenset(found)


def _clean(text: object, allowed: frozenset[str]) -> str:
    sentence = " ".join(str(text or "").split())
    if not sentence or _DECISION_WORDS.search(sentence):
        return ""
    for token in _NUMBER.findall(sentence):
        if token.replace(",", "").rstrip(".") not in allowed:
            return ""
    return sentence


def _clean_paragraph(text: object, allowed: frozenset[str]) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", " ".join(str(text or "").split()))
    return " ".join(s for s in (_clean(x, allowed) for x in sentences) if s)


def parse_draft(raw: str, note: IcNote, excerpts: Sequence[str], model: str = "") -> AiDraft | None:
    """Check the model's JSON and keep only safe sentences."""
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    allowed = _allowed_numbers(note, excerpts)
    strengths = tuple(s for s in (_clean(x, allowed) for x in data.get("strengths") or []) if s)
    risks = tuple(s for s in (_clean(x, allowed) for x in data.get("risks") or []) if s)
    strategies = tuple(s for s in (_clean(x, allowed) for x in data.get("strategies") or []) if s)
    overview = _clean_paragraph(data.get("overview"), allowed)
    if not (overview or strengths or risks or strategies):
        return None
    return AiDraft(
        overview=overview,
        strengths=strengths[:5],
        strategies=strategies[:4],
        risks=risks[:6],
        model=model,
    )


def draft_narrative(
    note: IcNote,
    excerpts: Mapping[str, str],
    *,
    deal_id: str = "",
) -> AiDraft | None:
    """AI wording for `note`, or None when AI is off, unavailable or its answer fails checks."""
    if not note_ai_enabled():
        return None
    texts = [excerpts.get(key, "") for key in ("strengths", "risks", "strategies")]
    env = {**os.environ, "LLM_MODE": "cloud"}
    user = (
        f"{INSTRUCTIONS}\n\n# Figures in the note\n{_note_digest(note)}\n\n"
        f"# Offer document: strengths\n{texts[0][:MAX_EXCERPT_CHARS]}\n\n"
        f"# Offer document: risk factors\n{texts[1][:MAX_EXCERPT_CHARS]}\n\n"
        f"# Offer document: strategies\n{texts[2][:MAX_EXCERPT_CHARS]}"
    )
    try:
        result = router_from_env(Role.REASONING, env).call(
            LLMRequest(
                role=Role.REASONING,
                prompt_key=PROMPT_KEY,
                prompt_version=PROMPT_VERSION,
                system=SYSTEM,
                user=user,
                json_mode=True,
                deal_id=deal_id,
            )
        )
    except Exception:  # noqa: BLE001 - the note must build even if the AI call fails
        _LOG.warning("AI note wording failed; building the note without it", exc_info=True)
        return None
    if result.is_deterministic or not result.text:
        _LOG.info("AI note wording not used: %s", result.reason or "no answer")
        return None
    return parse_draft(result.text, note, texts, model=result.model or "")
