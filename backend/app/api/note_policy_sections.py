"""IC note rows built from the latest policy run and the bank figures.

Each row is its own claim, so it cites its own policy clause. Figures in the text are backed by
evidence blocks the numeric guard checks. Amounts are shown in crore. The text states results and
figures only; it never gives a view, and a conflict between two readings goes to a person.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

from app.outputs.note import Claim, NoteTemplate, Section
from app.outputs.note_sections import is_regulatory_rule
from app.outputs.numeric_guard import EvidenceBlock

CRORE = Decimal(10_000_000)
TWO_DP = Decimal("0.01")
ACRONYMS = frozenset({"IPO", "CME", "SME"})
ORDINALS = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth")
LIMIT_WORD = "LIMIT"

PROPOSAL_LABELS = {"bank.proposed_application_rs": "Proposed application"}
EXPOSURE_LABELS = {
    "bank.net_worth_rs": "Net worth",
    "bank.capital_reserves_rs": "Paid-up capital and reserves",
    "bank.existing_equity_exposure_rs": "Existing equity exposure",
    "bank.existing_ipo_exposure_rs": "Existing main board IPO exposure",
    "bank.existing_sme_ipo_exposure_rs": "Existing SME IPO exposure",
    "bank.cme_outstanding_rs": "Capital market exposure outstanding",
    "bank.existing_holding_in_issuer_rs": "Existing holding in the issuer",
}
_LIMIT_LINES = (
    ("limit_amount", "Limit"),
    ("used", "Used"),
    ("headroom_before", "Headroom before the proposal"),
    ("proposed", "Proposed"),
    ("headroom_after", "Headroom after the proposal"),
)


@dataclass(frozen=True)
class PolicyRow:
    rule_key: str
    clause_ref: str
    verdict: str
    reason: str
    detail: Mapping[str, Any]


@dataclass
class PolicyNoteRows:
    claims: dict[str, Claim] = field(default_factory=dict)
    blocks: dict[str, EvidenceBlock] = field(default_factory=dict)
    guidelines: list[tuple[str, str]] = field(default_factory=list)
    limits: list[tuple[str, str]] = field(default_factory=list)
    regulatory: list[tuple[str, str]] = field(default_factory=list)
    proposal: list[tuple[str, str]] = field(default_factory=list)
    exposure: list[tuple[str, str]] = field(default_factory=list)
    rows: list[PolicyRow] = field(default_factory=list)
    figures: dict[str, str] = field(default_factory=dict)


def rule_words(rule_key: str) -> list[str]:
    parts = rule_key.split(".")[1:]
    if parts and parts[-1].isdigit():
        parts = parts[:-1]
    return [w for part in parts for w in part.split("_") if w]


def rule_label(rule_key: str) -> str:
    return " ".join(w if w in ACRONYMS else w.capitalize() for w in rule_words(rule_key))


class _Writer:
    """Collects figure blocks for one claim and formats each figure with its block."""

    def __init__(self, out: PolicyNoteRows, claim_key: str, source_id: str) -> None:
        self.out, self.claim_key, self.source_id = out, claim_key, source_id
        self.ids: list[str] = []

    def _add(self, value: Decimal, unit: str) -> str:
        block_id = f"{self.claim_key}_{len(self.ids)}"
        self.ids.append(block_id)
        self.out.blocks[block_id] = EvidenceBlock(block_id, "CALC", value, unit, self.source_id)
        return str(value)

    def crore(self, rupees: object) -> str:
        value = (Decimal(str(rupees)) / CRORE).quantize(TWO_DP)
        return f"INR {self._add(value, 'crore')} crore"

    def percent(self, raw: object) -> str:
        return f"{self._add(Decimal(str(raw)).quantize(TWO_DP), 'percent')}%"

    def rupees(self, raw: object) -> str:
        return f"INR {self._add(Decimal(str(raw)).quantize(TWO_DP), 'inr')}"

    def times(self, raw: object) -> str:
        return f"{self._add(Decimal(str(raw)).quantize(TWO_DP), 'ratio')} times"


def _result_text(row: PolicyRow) -> str:
    reason = row.reason if row.reason not in ("", "OK") else ""
    detail = f" ({reason.replace('_', ' ').lower()})" if reason else ""
    return f"Result: {row.verdict.replace('_', ' ')}{detail}."


def _limit_text(w: _Writer, limit: Mapping[str, Any]) -> list[str]:
    out = []
    for key, label in _LIMIT_LINES:
        if limit.get(key) is not None:
            out.append(f"{label} {w.crore(limit[key])}.")
    if limit.get("utilisation_pct_after") is not None:
        out.append(f"Utilisation after the proposal {w.percent(limit['utilisation_pct_after'])}.")
    return out


def _detail_text(w: _Writer, detail: Mapping[str, Any]) -> list[str]:
    out = []
    if detail.get("holding_pct_if_fully_allotted") is not None:
        out.append(
            f"Holding if fully allotted {w.percent(detail['holding_pct_if_fully_allotted'])}, "
            f"policy limit {w.percent(detail['limit_pct'])}, "
            f"subscription needed {w.times(detail['subscription_times_needed'])}."
        )
    if detail.get("stop_loss_amount") is not None:
        out.append(
            f"Reference price {w.rupees(detail['reference_price'])}, "
            f"stop loss {w.rupees(detail['stop_loss_amount'])}, "
            f"trigger price {w.rupees(detail['trigger_price'])}."
        )
    return out


def _alternative_text(row: PolicyRow, w: _Writer) -> tuple[list[str], list[str]]:
    sentences: list[str] = []
    labels: list[str] = []
    alts = list(row.detail.get("alternatives") or [])
    for index, alt in enumerate(alts):
        ordinal = ORDINALS[index] if index < len(ORDINALS) else "Another"
        labels.append(str(alt.get("label", "")))
        sentences.append(
            f"{ordinal} reading gives {str(alt.get('verdict', '')).replace('_', ' ')}."
        )
        if alt.get("limit"):
            sentences += [f"{ordinal} reading: {s}" for s in _limit_text(w, alt["limit"])]
    if alts:
        sentences.append("The readings use different inputs, so the check goes to manual review.")
    return sentences, labels


def _row_claim(out: PolicyNoteRows, index: int, row: PolicyRow, run_id: str) -> str:
    claim_key = f"policy_row_{index}"
    source_id = f"compliance:{run_id}:{row.rule_key}"
    w = _Writer(out, claim_key, source_id)
    alt_sentences, labels = _alternative_text(row, w)
    sentences = [_result_text(row)]
    if row.detail.get("limit"):
        sentences += _limit_text(w, row.detail["limit"])
    sentences += _detail_text(w, row.detail) + alt_sentences
    cite = " | ".join([row.clause_ref, *labels])
    out.claims[claim_key] = Claim(
        key=claim_key,
        text=" ".join(sentences),
        badge="CALC",
        file_name=cite,
        pdf_page_index=0,
        printed_page="policy pack",
        evidence_id=source_id,
        block_ids=tuple(w.ids),
    )
    return claim_key


def _figure_rows(
    out: PolicyNoteRows,
    labels: Mapping[str, str],
    figures: Mapping[str, str],
    run_id: str,
    prefix: str,
) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for key, label in labels.items():
        if key not in figures:
            continue
        claim_key = f"{prefix}_{len(rows)}"
        source_id = f"compliance:{run_id}:bank-figure:{key}"
        w = _Writer(out, claim_key, source_id)
        out.claims[claim_key] = Claim(
            key=claim_key,
            text=f"{label} {w.crore(figures[key])}.",
            badge="FACT",
            file_name="Bank figures entered by a person",
            pdf_page_index=0,
            printed_page="exposure snapshot",
            evidence_id=source_id,
            block_ids=tuple(w.ids),
        )
        rows.append((label, claim_key))
    return rows


def policy_note_rows(
    rows: Sequence[PolicyRow], run_id: str, figures: Mapping[str, str]
) -> PolicyNoteRows:
    out = PolicyNoteRows(rows=list(rows), figures=dict(figures))
    for index, row in enumerate(rows):
        words = rule_words(row.rule_key)
        label = rule_label(row.rule_key)
        claim_key = _row_claim(out, index, row, run_id)
        if is_regulatory_rule(row.rule_key):
            target = out.regulatory
        elif LIMIT_WORD in words:
            target = out.limits
        else:
            target = out.guidelines
        target.append((label, claim_key))
    _add_deviation(out, rows, run_id)
    out.proposal = _figure_rows(out, PROPOSAL_LABELS, figures, run_id, "proposal_row")
    out.exposure = _figure_rows(out, EXPOSURE_LABELS, figures, run_id, "exposure_row")
    return out


_DEVIATION_VERDICTS = frozenset({"FAIL"})


def _add_deviation(out: PolicyNoteRows, rows: Sequence[PolicyRow], run_id: str) -> None:
    """One sentence on failed checks; open checks stay in their own rows for a person."""
    if not rows:
        return
    failed = [rule_label(r.rule_key) for r in rows if r.verdict in _DEVIATION_VERDICTS]
    text = (
        "Failed checks: " + ", ".join(failed) + "."
        if failed
        else "No check failed. Checks that wait for a person are shown in their rows."
    )
    out.claims["policy_deviation"] = Claim(
        key="policy_deviation",
        text=text,
        badge="CALC",
        file_name="Policy pack run",
        pdf_page_index=0,
        printed_page="policy pack",
        evidence_id=f"compliance:{run_id}:deviation",
    )


_TABLE_TITLES = {
    "Policy Guidelines": "guidelines",
    "Limits Table": "limits",
    "Regulatory Limits": "regulatory",
    "Proposal": "proposal",
    "Current Exposure Summary": "exposure",
}


def with_policy_rows(template: NoteTemplate, rows: PolicyNoteRows) -> NoteTemplate:
    """Template whose policy tables list one row per rule or figure; other sections unchanged."""
    sections: list[Section] = []
    for section in template.sections:
        attr = _TABLE_TITLES.get(section.title)
        new_rows = tuple(getattr(rows, attr)) if attr else ()
        if not new_rows:
            sections.append(section)
            continue
        kept = tuple(row for row in section.table if row[1] == "policy_deviation")
        sections.append(replace(section, blocks=(), table=(*new_rows, *kept)))
    return NoteTemplate(template.version, template.board, tuple(sections))
