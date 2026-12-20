"""Enforce docs/POLICY_PACK_CHECKLIST.md on every committed public policy pack rule."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.api.routes_policy import _pack_approval_label
from app.policy.clause_check import (
    AMBIGUOUS,
    LOCATED,
    NOT_FOUND,
    TEXT_NOT_LOADED,
    load_report_statuses,
    reported_quote_fields,
)
from app.policy.engine import (
    Pack,
    Rule,
    evaluate_pack,
    parse_pack,
)

MANUAL_REVIEW = "MANUAL_REVIEW"
NOT_YET_TESTABLE = "NOT_YET_TESTABLE"

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[4]
PACKS_DIR = ROOT / "policy" / "packs"
COVERAGE_REPORT = ROOT / "reports" / "policy_limit_coverage.md"
QUOTE_REPORT = ROOT / "reports" / "policy_quote_check.md"
PUBLIC_PACKS = ("public_regulatory.yaml", "public_regulatory_sme.yaml")
KNOWN_QUOTE_STATUSES = {LOCATED, AMBIGUOUS, NOT_FOUND, TEXT_NOT_LOADED}


def _missing_checklist_items(
    pack_filename: str,
    pack: Pack,
    statuses: dict[str, str],
    coverage_text: str,
) -> list[str]:
    failures: list[str] = []
    verdicts = {v.rule_key: v for v in evaluate_pack(pack, {}, board=pack.board)}
    for rule in pack.rules:
        if not rule.clause_ref or not rule.clause_ref.strip():
            failures.append(f"{rule.rule_key}: missing clause_ref")
        elif rule.clause_ref != "TO_BE_MAPPED":
            status = statuses.get(rule.clause_ref)
            if status not in KNOWN_QUOTE_STATUSES:
                failures.append(
                    f"{rule.rule_key}: unknown quote status for {rule.clause_ref!r} ({status!r})"
                )
        if f"| {pack_filename} | {rule.rule_key} |" not in coverage_text:
            failures.append(
                f"{rule.rule_key}: missing unit/boundary coverage row in policy_limit_coverage.md"
            )
        verdict = verdicts.get(rule.rule_key)
        if verdict is None or verdict.verdict not in {NOT_YET_TESTABLE, MANUAL_REVIEW}:
            got = verdict.verdict if verdict is not None else None
            failures.append(
                f"{rule.rule_key}: empty-input verdict must be "
                f"NOT_YET_TESTABLE or MANUAL_REVIEW, got {got!r}"
            )
    return failures


@pytest.mark.parametrize("pack_filename", PUBLIC_PACKS)
def test_every_public_pack_rule_satisfies_checklist(pack_filename: str) -> None:
    pack = parse_pack((PACKS_DIR / pack_filename).read_bytes())
    statuses = load_report_statuses(QUOTE_REPORT)
    coverage_text = COVERAGE_REPORT.read_text(encoding="utf-8")
    failures = _missing_checklist_items(pack_filename, pack, statuses, coverage_text)
    assert not failures, f"Checklist violations in {pack_filename}: " + "; ".join(failures)


def test_public_pack_quote_needs_person_flags_non_located_clauses() -> None:
    statuses = load_report_statuses(QUOTE_REPORT)
    for pack_filename in PUBLIC_PACKS:
        pack = parse_pack((PACKS_DIR / pack_filename).read_bytes())
        refs = [r.clause_ref for r in pack.rules if r.clause_ref and r.clause_ref != "TO_BE_MAPPED"]
        qfields = reported_quote_fields(refs, QUOTE_REPORT)
        for rule in pack.rules:
            if not rule.clause_ref or rule.clause_ref == "TO_BE_MAPPED":
                continue
            status = statuses[rule.clause_ref]
            if status in {AMBIGUOUS, NOT_FOUND, TEXT_NOT_LOADED}:
                assert qfields[rule.clause_ref]["quote_needs_person"] is True, rule.rule_key
                assert (
                    qfields[rule.clause_ref]["quote_review_message"]
                    == "quote needs a person to check"
                ), rule.rule_key


def test_checklist_fails_with_rule_id_when_clause_or_coverage_is_missing() -> None:
    synthetic_pack = Pack(
        pack="SYNTHETIC_PACK",
        version="1",
        status="PUBLIC_REFERENCE",
        board="MAINBOARD",
        rules=(
            Rule(
                rule_key="SYNTHETIC.MISSING_CLAUSE.001",
                clause_ref="",
                input="fin.pat",
                operator="GTE",
                threshold="1",
            ),
        ),
    )
    failures = _missing_checklist_items("public_regulatory.yaml", synthetic_pack, {}, "")
    assert any("SYNTHETIC.MISSING_CLAUSE.001" in msg for msg in failures)


def test_pack_approval_label_requires_bank_approval() -> None:
    assert _pack_approval_label("PUBLIC_REFERENCE", None) == "pack: not approved by bank"
    assert _pack_approval_label("DRAFT", "bank-checker") == "pack: not approved by bank"
    assert _pack_approval_label("APPROVED", None) == "pack: not approved by bank"
    assert _pack_approval_label("APPROVED", "bank-approver") == "pack: approved by bank"
