"""Deterministic IC note sections from extracted candidates, page text and policy verdicts.

Every sentence is one fact with a document, a 0-based PDF page and a quote found on that page.
A candidate whose quote is not on its page, or whose value is not inside its quote, is dropped and
listed; it never reaches the note. A placeholder with no cited fact gets a stated reason instead
(`Unavailable`), so the note says why it is empty. No model is called and nothing is computed here.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from app.outputs.note import Claim, Unavailable
from app.outputs.note_extractive import (
    DEFAULT_YEAR_ENDS,
    aligned_year_ends,
    extractive_claims,
    extractive_unavailable,
)
from app.trust.citation import normalise, quote_on_page, value_in_quote

BLANK_MARK = "[●]"
MAX_HEADING_LINES = 6
MAX_HEADING_CHARS = 600
LISTED_HEADINGS = 5


class CandidateLike(Protocol):
    @property
    def field_key(self) -> str: ...
    @property
    def value_text(self) -> str | None: ...
    @property
    def value_decimal(self) -> Decimal | None: ...
    @property
    def period_key(self) -> str: ...
    @property
    def scope(self) -> str | None: ...
    @property
    def page_index0(self) -> int: ...
    @property
    def excerpt(self) -> str: ...


class VerdictLike(Protocol):
    @property
    def rule_key(self) -> str: ...
    @property
    def verdict(self) -> str: ...
    @property
    def reason(self) -> str | None: ...
    @property
    def threshold(self) -> object: ...
    @property
    def clause_ref(self) -> str: ...
    @property
    def pack_name(self) -> str: ...
    @property
    def pack_status(self) -> str: ...


@dataclass(frozen=True)
class FactSpec:
    field_key: str
    label: str
    unit: str = ""
    period: str = ""
    scope: str = ""
    allow_blank: bool = False
    quote: bool = False


@dataclass(frozen=True)
class SectionPlan:
    claims: Mapping[str, Claim]
    unavailable: Mapping[str, Unavailable]
    dropped: tuple[tuple[str, str], ...]


def _spec(key: str, label: str, **kwargs: str | bool) -> FactSpec:
    return FactSpec(key, label, **kwargs)  # type: ignore[arg-type]


_FY26 = "FULL_YEAR:2026-03-31"
_FY25 = "FULL_YEAR:2025-03-31"
_FY24 = "FULL_YEAR:2024-03-31"
_CONSOL = "restated_consolidated"
_MN = "INR million"

FACTS: dict[str, tuple[FactSpec, ...]] = {
    "issuer_name": (_spec("issuer.legal_name", "Issuer"),),
    "subject": (_spec("issuer.legal_name", "Draft IC note, issuer"),),
    "company_profile": (
        _spec("issuer.legal_name", "Issuer"),
        _spec("issuer.cin", "Corporate identity number"),
        _spec("issuer.registered_office", "Registered office as printed", quote=True),
        _spec("issuer.listing_exchanges", "Listing exchanges as printed", quote=True),
    ),
    "issue_details": (
        _spec("issue.type", "Offer type"),
        _spec("issue.ofs_shares", "Offer for sale, equity shares up to"),
        _spec("issue.face_value", "Face value per equity share", unit="INR"),
        _spec(
            "issue.employee_reservation_shares",
            "Employee reservation, equity shares up to",
        ),
        _spec("issue.price_floor", "Price band floor", allow_blank=True),
        _spec("issue.price_cap", "Price band cap", allow_blank=True),
        _spec("issue.total_size_gross", "Total offer size", allow_blank=True),
    ),
    "promoter_background": (
        _spec("issuer.promoters", "Promoters as printed on the cover", quote=True),
        _spec(
            "cap.promoter_pre_pct",
            "Promoters and promoter group pre-offer holding",
            unit="%",
        ),
    ),
    "anchor_assessment": (
        _spec(
            "issue.anchor_max_share_of_qib",
            "Anchor allocation ceiling of the QIB portion",
            unit="%",
        ),
        _spec("lockin.anchor_50pct_period", "Lock-in for half of anchor allotment"),
        _spec(
            "lockin.anchor_other_50pct_period",
            "Lock-in for the other half of anchor allotment",
        ),
        _spec(
            "issue.anchor_portion_shares",
            "Anchor portion, equity shares",
            allow_blank=True,
        ),
    ),
    "peer_comparison": (
        _spec(
            "valuation.peer_pe_highest",
            "Highest peer P/E stated in the document",
            unit="times",
        ),
        _spec(
            "valuation.peer_pe_lowest",
            "Lowest peer P/E stated in the document",
            unit="times",
        ),
        _spec(
            "valuation.peer_pe_average",
            "Average peer P/E stated in the document",
            unit="times",
        ),
    ),
    "key_financials": (
        _spec(
            "fin.revenue_from_operations",
            "Revenue from operations, FY26",
            unit=_MN,
            period=_FY26,
            scope=_CONSOL,
        ),
        _spec(
            "fin.revenue_from_operations",
            "Revenue from operations, FY25",
            unit=_MN,
            period=_FY25,
            scope=_CONSOL,
        ),
        _spec(
            "fin.revenue_from_operations",
            "Revenue from operations, FY24",
            unit=_MN,
            period=_FY24,
            scope=_CONSOL,
        ),
        _spec("fin.pbt", "Profit before tax, FY26", unit=_MN, period=_FY26, scope=_CONSOL),
        _spec("fin.pat", "Profit after tax, FY26", unit=_MN, period=_FY26, scope=_CONSOL),
        _spec("fin.pat", "Profit after tax, FY25", unit=_MN, period=_FY25, scope=_CONSOL),
        _spec("fin.pat", "Profit after tax, FY24", unit=_MN, period=_FY24, scope=_CONSOL),
        _spec("fin.net_worth[2026-03-31]", "Net worth at FY26 year end", unit=_MN),
    ),
    "shareholding": (
        _spec("cap.pre_issue_shares", "Pre-issue equity shares"),
        _spec(
            "holding.pre_offer_pct[Promoters and Promoter Group (A)]",
            "Promoters and promoter group",
            unit="%",
        ),
        _spec("holding.pre_offer_pct[Public (B)]", "Public holding", unit="%"),
    ),
}
BLANK_REASON_KEYS = {
    "market_cap": (
        "issue.price_cap",
        "Post-issue market capitalisation needs the offer price",
    ),
    "post_issue_pe": (
        "valuation.pe_at_cap_price",
        "Post-issue P/E needs the offer price",
    ),
}
REVIEWER_REASONS = {
    "to": "Addressee is chosen by the reviewer",
    "from": "Author is the reviewing officer",
    "current_exposure": (
        "The bank's own exposure figures are not in any public document and are never defaulted"
    ),
    "proposal": "The proposed amount and terms are set by the reviewer and are never defaulted",
}
_LIMIT_PREFIXES = (
    "IPO.LIMIT.",
    "IPO.INTERNAL_LIMIT.",
    "IPO.MARKET_CAP",
    "IPO.FREE_FLOAT",
    "IPO.BANK_HOLDING",
    "IPO.GROUP_CONCENTRATION",
    "IPO.STOP_LOSS",
)
_REGULATORY_PREFIXES = ("IPO.REGULATORY.", "PUB.")


def is_regulatory_rule(rule_key: str) -> bool:
    """A statutory or regulatory test: IPO.REGULATORY.*, public regulation (PUB.*: ICDR, SCRR,
    banking regulation), or a limit rule whose name marks it regulatory (e.g. LIMIT.REG_*)."""
    if rule_key.startswith(_REGULATORY_PREFIXES):
        return True
    words = [w for part in rule_key.split(".")[1:] for w in part.split("_") if w]
    return "LIMIT" in words and "REG" in words


def _fmt(value: Decimal) -> str:
    return format(value, ",f")


def _printed(page_text: str) -> str:
    first = page_text.strip().split("\n", 1)[0].strip()
    return first if first.isdigit() else "not printed"


def _find(rows: Sequence[CandidateLike], spec: FactSpec) -> CandidateLike | None:
    for row in rows:
        if row.field_key != spec.field_key:
            continue
        if spec.period and row.period_key != spec.period:
            continue
        if spec.scope and (row.scope or "") != spec.scope:
            continue
        return row
    return None


def _page_ok(row: CandidateLike, pages: Sequence[str]) -> bool:
    if not 0 <= row.page_index0 < len(pages):
        return False
    return bool(row.excerpt) and quote_on_page(row.excerpt, pages[row.page_index0])


def _sentence(spec: FactSpec, row: CandidateLike, pages: Sequence[str]) -> tuple[str, str | None]:
    """Return a sentence and an empty reason, or an empty sentence and why it was dropped."""
    if not _page_ok(row, pages):
        return "", "QUOTE_NOT_ON_PAGE"
    page = pages[row.page_index0]
    if row.value_decimal is not None:
        if not value_in_quote(
            str(row.value_decimal), _MN if spec.unit == _MN else None, row.excerpt
        ):
            return "", "VALUE_NOT_IN_QUOTE"
        unit = f" {spec.unit}" if spec.unit and spec.unit != "%" else ""
        pct = "%" if spec.unit == "%" else ""
        return f"{spec.label}: {_fmt(row.value_decimal)}{pct}{unit}.", None
    if row.value_text and spec.quote:
        return f"{spec.label}: {' '.join(row.excerpt.split())}", None
    if row.value_text:
        if normalise(row.value_text) in normalise(row.excerpt) or quote_on_page(
            row.value_text, page
        ):
            return f"{spec.label}: {row.value_text}.", None
        return "", "VALUE_NOT_IN_QUOTE"
    if spec.allow_blank and BLANK_MARK in row.excerpt:
        return f"{spec.label}: blank in the document ({BLANK_MARK}).", None
    return "", "NO_VALUE"


def _claim_from(
    key: str,
    sentences: Sequence[tuple[str, int, str, str]],
    file_name: str,
    badge: str = "AI DRAFT",
) -> Claim | None:
    """Build one claim; the first sentence leads, the rest are carried as extras."""
    parts = [
        Claim(key, text, badge, file_name, page, printed, evidence)
        for text, page, printed, evidence in sentences
    ]
    if not parts:
        return None
    lead, rest = parts[0], tuple(parts[1:])
    return Claim(
        lead.key, lead.text, lead.badge, lead.file_name, lead.pdf_page_index, lead.printed_page,
        lead.evidence_id, extra=rest,
    )  # fmt: skip


def _aligned_specs(key: str, ends: tuple[str, str, str]) -> tuple[FactSpec, ...]:
    """FACTS[key] with FY26/FY25/FY24 moved to the document's own latest three year ends."""
    if ends == DEFAULT_YEAR_ENDS:
        return FACTS[key]
    moved = dict(zip(DEFAULT_YEAR_ENDS, ends, strict=True))
    out: list[FactSpec] = []
    for spec in FACTS[key]:
        label, field_key, period = spec.label, spec.field_key, spec.period
        for old, new in moved.items():
            old_fy, new_fy = f"FY{old[2:4]}", f"FY{new[2:4]}"
            label = label.replace(old_fy, new_fy)
            field_key = field_key.replace(f"[{old}]", f"[{new}]")
            period = period.replace(old, new)
        out.append(
            FactSpec(field_key, label, spec.unit, period, spec.scope, spec.allow_blank, spec.quote)
        )
    return tuple(out)


def _fact_claim(
    key: str,
    rows: Sequence[CandidateLike],
    pages: Sequence[str],
    file_name: str,
    dropped: list[tuple[str, str]],
    ends: tuple[str, str, str] = DEFAULT_YEAR_ENDS,
) -> Claim | None:
    found: list[tuple[str, int, str, str]] = []
    for spec in _aligned_specs(key, ends):
        row = _find(rows, spec)
        if row is None:
            continue
        text, reason = _sentence(spec, row, pages)
        if reason is not None:
            dropped.append((f"{key}:{spec.field_key}", reason))
            continue
        found.append(
            (
                text,
                row.page_index0,
                _printed(pages[row.page_index0]),
                f"{row.field_key}@p{row.page_index0}",
            )
        )
    return _claim_from(key, found, file_name)


def _blank_reason(
    key: str, rows: Sequence[CandidateLike], pages: Sequence[str]
) -> Unavailable | None:
    field_key, why = BLANK_REASON_KEYS[key]
    row = next((r for r in rows if r.field_key == field_key), None)
    if row is None or not _page_ok(row, pages) or BLANK_MARK not in row.excerpt:
        return None
    return Unavailable(
        key,
        "NOT_IN_PUBLIC_DOCUMENTS",
        f"{why}; the price band is blank ({BLANK_MARK}) on PDF page {row.page_index0}",
    )


def _verdict_text(verdict: VerdictLike, with_threshold: bool) -> str:
    base = f"{verdict.rule_key} {verdict.verdict}"
    if verdict.reason:
        base += f" ({verdict.reason})"
    threshold = verdict.threshold
    if with_threshold and isinstance(threshold, Decimal):
        base += f", threshold {_fmt(threshold)}"
    return base


def _policy_claim(
    key: str, verdicts: Sequence[VerdictLike], head: str, *, thresholds: bool = False
) -> Claim | None:
    if not verdicts:
        return None
    first = verdicts[0]
    pack = f"{first.pack_name} ({first.pack_status})"
    body = "; ".join(_verdict_text(v, thresholds) for v in verdicts)
    return Claim(
        key,
        f"{head} {pack}: {body}.",
        "CALC",
        f"Policy pack {first.pack_name}",
        0,
        "not applicable",
        f"policy:{first.pack_name}:{first.pack_status}",
    )


def _system_claim(key: str, text: str, head: VerdictLike) -> Claim:
    return Claim(
        key,
        text,
        "CALC",
        f"Policy pack {head.pack_name}",
        0,
        "not applicable",
        f"policy:{head.pack_name}:{head.pack_status}",
    )


def _policy_claims(verdicts: Sequence[VerdictLike]) -> dict[str, Claim]:
    regulatory = [v for v in verdicts if is_regulatory_rule(v.rule_key)]
    limits = [v for v in verdicts if v.rule_key.startswith(_LIMIT_PREFIXES) and v not in regulatory]
    other = [v for v in verdicts if v not in limits and v not in regulatory]
    failed = [v for v in verdicts if v.verdict == "FAIL"]
    counts: dict[str, int] = {}
    for v in verdicts:
        counts[v.verdict] = counts.get(v.verdict, 0) + 1
    tally = ", ".join(f"{n} {name}" for name, n in sorted(counts.items()))
    out: dict[str, Claim | None] = {
        "limits_summary": _policy_claim(
            "limits_summary",
            limits,
            "Limit rules and their thresholds, pack",
            thresholds=True,
        ),
        "policy_guidelines": _policy_claim(
            "policy_guidelines", other, "Policy rule verdicts, pack"
        ),
        "regulatory_limits": _policy_claim(
            "regulatory_limits", regulatory, "Regulatory rule verdicts, pack"
        ),
    }
    if verdicts:
        head = verdicts[0]
        pack = f"{head.pack_name} ({head.pack_status})"
        listed = "; ".join(_verdict_text(v, False) for v in failed) or "no rule returned FAIL"
        out["policy_deviation"] = _system_claim(
            "policy_deviation",
            f"Deviation check, pack {pack}: {listed}; verdict counts {tally}.",
            head,
        )
        out["compliance_status"] = _system_claim(
            "compliance_status",
            f"Compliance status from pack {pack}: verdict counts {tally}.",
            head,
        )
    return {k: v for k, v in out.items() if v is not None}


_RISK_START = re.compile(r"^(\d{1,3})\.\s+(?=[A-Z])")


def _risk_headings(pages: Sequence[str]) -> list[tuple[int, int, str]]:
    """Numbered headings in order, as (number, page, text). Only an unbroken 1, 2, 3 run counts."""
    found: list[tuple[int, int, str]] = []
    for index, text in enumerate(pages):
        lines = text.split("\n")
        for at, line in enumerate(lines):
            match = _RISK_START.match(line)
            if not match or int(match.group(1)) != len(found) + 1:
                continue
            taken: list[str] = []
            for follow in lines[at : at + MAX_HEADING_LINES]:
                taken.append(follow.strip())
                if follow.strip().endswith("."):
                    break
            heading = " ".join(taken)[:MAX_HEADING_CHARS]
            found.append((len(found) + 1, index, heading))
    return found


def _risk_claim(pages: Sequence[str], file_name: str) -> Claim | None:
    headings = _risk_headings(pages)
    if not headings:
        return None
    last = headings[-1]
    sentences = [
        (
            f"The document numbers {last[0]} risk factors; the first {LISTED_HEADINGS} headings "
            "follow in document order and are not ranked by severity.",
            last[1],
            _printed(pages[last[1]]),
            f"risk_factor_{last[0]}@p{last[1]}",
        )
    ]
    for number, page, heading in headings[:LISTED_HEADINGS]:
        if quote_on_page(heading, pages[page]):
            body = _RISK_START.sub("", heading)
            sentences.append(
                (
                    f"Risk factor {number} heading: {body}",
                    page,
                    _printed(pages[page]),
                    f"risk_factor_{number}@p{page}",
                )
            )
    return _claim_from("risks", sentences, file_name)


def _strength_headings(pages: Sequence[str]) -> list[tuple[int, str]]:
    start = end = None
    flat: list[tuple[int, str]] = []
    for index, text in enumerate(pages):
        for line in text.split("\n"):
            flat.append((index, line))
    for at, (_, line) in enumerate(flat):
        if line.strip() == "OUR STRENGTHS" and start is None:
            start = at
        elif start is not None and line.strip() == "OUR STRATEGIES":
            end = at
            break
    if start is None or end is None:
        return []
    out: list[tuple[int, str]] = []
    for at in range(start + 1, end):
        page, line = flat[at]
        before, after = flat[at - 1][1].strip(), (flat[at + 1][1] if at + 1 < len(flat) else "")
        if (
            line == line.rstrip()
            and 25 <= len(line) <= 160
            and line[0].isupper()
            and not any(c.isdigit() for c in line)
            and ":" not in line
            and not line.endswith((".", ",", ";", "”"))
            and (before.endswith((".", "”")) or before.isdigit() or before == "OUR STRENGTHS")
            and after[:1].isupper()
        ):
            out.append((page, line.strip()))
    return out


def _strengths_claim(pages: Sequence[str], file_name: str) -> Claim | None:
    headings = _strength_headings(pages)
    sentences = [
        (
            f"Business strength heading found by layout rule: {text}.",
            page,
            _printed(pages[page]),
            f"strength@p{page}",
        )
        for page, text in headings
        if quote_on_page(text, pages[page])
    ]
    return _claim_from("strengths", sentences, file_name)


_DIN = re.compile(r"(?<![\d,.])0\d{7}(?![\d,.])")


def _directors_claim(pages: Sequence[str], file_name: str) -> Claim | None:
    marker = "Our Board comprises the following Directors"
    start = next((i for i, t in enumerate(pages) if marker in normalise(t)), None)
    if start is None:
        return None
    sentences: list[tuple[str, int, str, str]] = []
    for index in (start, start + 1):
        if index >= len(pages):
            break
        dins = _DIN.findall(pages[index])
        if dins:
            sentences.append(
                (
                    f"Directors listed in the table on this page, by DIN: {', '.join(dins)}.",
                    index,
                    _printed(pages[index]),
                    f"directors_table@p{index}",
                )
            )
    return _claim_from("other_directors", sentences, file_name)


def plan_sections(
    candidates: Sequence[CandidateLike],
    pages: Sequence[str],
    verdicts: Sequence[VerdictLike],
    *,
    file_name: str,
) -> SectionPlan:
    claims: dict[str, Claim] = {}
    dropped: list[tuple[str, str]] = []
    ends = aligned_year_ends(candidates)
    for key in FACTS:
        claim = _fact_claim(key, candidates, pages, file_name, dropped, ends)
        if claim is not None:
            claims[key] = claim
    for key, claim in {
        "risks": _risk_claim(pages, file_name),
        "strengths": _strengths_claim(pages, file_name),
        "other_directors": _directors_claim(pages, file_name),
    }.items():
        if claim is not None:
            claims[key] = claim
    claims.update(_policy_claims(verdicts))
    # extractive AI-draft quotes only where no fact or layout claim exists already
    claims.update(extractive_claims(pages, file_name=file_name, skip=claims))
    reasons: dict[str, Unavailable] = {
        key: Unavailable(key, "REVIEWER_INPUT", why)
        for key, why in REVIEWER_REASONS.items()
        if key not in claims
    }
    reasons.update(extractive_unavailable(claims))
    for key in BLANK_REASON_KEYS:
        reason = _blank_reason(key, candidates, pages)
        if reason is not None and key not in claims:
            reasons[key] = reason
    return SectionPlan(claims, reasons, tuple(dropped))
