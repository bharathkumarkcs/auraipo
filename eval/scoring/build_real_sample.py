"""Build a draft Tonbo working from the local public PDF without accepting candidates."""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

from app.calc.engine import Fact, evaluate
from app.extract.companion_documents import CompanionCandidate, read_companion_document
from app.outputs.excel import MetricSpec, SourceInput, build_workbook, save_workbook
from app.outputs.factory import (
    AuditRecord,
    build_audit_pack,
    build_exception_report,
    save_audit_pack,
)
from app.outputs.note import Claim, build_note, load_template, save_docx
from app.policy.catalog import load_policy_catalog
from app.policy.engine import Input, Verdict, aggregate_status, evaluate_pack
from app.rag.narrative import build_offline_sections
from app.readiness.gates import ExceptionRecord
from app.reading.pdf import PdfFile
from app.reading.pipeline import ExtractedCandidate, run_pipeline
from app.vault.registry import DocType
from eval.scoring.real_sample_claims import (
    FILE_NAME,
    Coverage,
    PolicyClaimInput,
    build_claims,
    measure_coverage,
)

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/sample_outputs"
STAMP = (
    "UNVERIFIED CANDIDATES; AU_IPO_MAINBOARD BRIEF_STATED; exposure missing; draft only"
)


def _candidate(
    rows: tuple[ExtractedCandidate, ...], key: str, period: str = ""
) -> ExtractedCandidate | None:
    return next(
        (
            row
            for row in rows
            if row.field_key == key
            and row.value_decimal is not None
            and (not period or row.period_key.startswith(period))
            and row.page_index0 in range(80, 150)
        ),
        None,
    )


def _source(key: str, row: ExtractedCandidate) -> SourceInput:
    assert row.value_decimal is not None
    return SourceInput(
        key,
        row.value_decimal,
        "Tonbo public RHP",
        row.page_index0,
        "Not available",
        "Not available",
    )


def _claim(key: str, text: str, row: ExtractedCandidate) -> Claim:
    assert row.value_decimal is not None
    return Claim(
        key,
        text,
        "AI DRAFT",
        "Tonbo public RHP",
        row.page_index0,
        "Not available",
        row.field_key,
        numeric_value=row.value_decimal,
    )


def _policy_claim_input(
    verdicts: tuple[Verdict, ...], status: str
) -> PolicyClaimInput | None:
    if not verdicts:
        return None
    counts = Counter(v.verdict for v in verdicts)
    guidelines = "; ".join(f"{name}: {counts[name]}" for name in sorted(counts))
    others = [f"{v.rule_key} {v.verdict}" for v in verdicts if v.verdict != "PASS"]
    deviation = (
        ("Not PASS: " + "; ".join(others)) if others else "No check is outside PASS"
    )
    return PolicyClaimInput(
        f"{len(verdicts)} brief-stated checks ({guidelines}); brief-stated pack, not the bank's",
        deviation,
        status,
        93,
    )


def _coverage_line(coverage: Coverage) -> str:
    return (
        "[SYSTEM CALCULATION] Strict section coverage: "
        f"{len(coverage.populated)} of {coverage.total} "
        f"({coverage.strict_percent.quantize(Decimal('0.1'))}%); with stated reasons: "
        f"{coverage.with_reasons} of {coverage.total} "
        f"({coverage.with_reasons_percent.quantize(Decimal('0.1'))}%). The line above counts a "
        "section when any input is filled and counts the blank reviewer section."
    )


PRICE_BAND_AD = ROOT / "samples/tonbo_imaging/Tonbo_Price_Band_Ad_JM.pdf"


def _price_band_ad() -> tuple[CompanionCandidate, ...]:
    """The public price band advertisement, read as a companion document when present."""
    if not PRICE_BAND_AD.is_file():
        return ()
    with PdfFile(PRICE_BAND_AD) as pdf:
        pages = pdf.all_text()
    return tuple(read_companion_document(DocType.PRICE_BAND_AD, pages))


def _verdict_line(verdicts: tuple[Verdict, ...]) -> str:
    counts = Counter(v.verdict for v in verdicts)
    return ", ".join(f"{name} {counts[name]}" for name in sorted(counts))


def _limit_claims(
    brief: tuple[Verdict, ...], regulatory: tuple[Verdict, ...]
) -> dict[str, Claim]:
    """Limits and regulatory checks as run by the policy engine: counts and each numeric limit."""
    out: dict[str, Claim] = {}
    numeric = [
        v for v in brief if v.threshold is not None and not isinstance(v.threshold, str)
    ]
    if numeric:
        rows = "; ".join(
            f"{v.rule_key} limit {v.threshold}: {v.verdict}" for v in numeric
        )
        out["limits_summary"] = Claim(
            "limits_summary",
            f"Brief-stated limits (not the bank's confidential limits): {rows}.",
            "CALC", FILE_NAME, 93, "Not available", "policy.AU_IPO_MAINBOARD",
        )  # fmt: skip
    if regulatory:
        out["regulatory_limits"] = Claim(
            "regulatory_limits",
            f"{len(regulatory)} public regulatory checks run ({_verdict_line(regulatory)}); "
            "a check without an accepted input stays MANUAL REVIEW.",
            "CALC", FILE_NAME, 93, "Not available", "policy.AU_IPO_MAINBOARD_PUBLIC",
        )  # fmt: skip
    return out


def build_real_sample() -> tuple[Path, ...]:
    files = sorted((ROOT / "samples/tonbo_imaging").glob("Tonbo_RHP_*_BSE.pdf"))
    if not files:
        print("public Tonbo PDF absent; real sample skipped")
        return ()
    pipeline = run_pipeline(files[0])
    if pipeline.crashes:
        raise RuntimeError("Public document reading failed")
    rows = pipeline.candidates
    revenue = _candidate(rows, "fin.revenue_from_operations", "FULL_YEAR")
    previous = next(
        (
            row
            for row in rows
            if row.field_key == "fin.revenue_from_operations"
            and row.value_decimal is not None
            and row.page_index0 == 93
            and row.period_key.startswith("FULL_YEAR")
            and row.period_key != (revenue.period_key if revenue else "")
        ),
        None,
    )
    if revenue is None or previous is None:
        raise RuntimeError("Cited full-year revenue candidates are unavailable")
    assert revenue.value_decimal is not None and previous.value_decimal is not None
    growth = evaluate(
        "FM-01",
        {
            "rev": Fact(revenue.value_decimal, revenue.field_key),
            "rev_prior": Fact(previous.value_decimal, previous.field_key),
        },
    )
    if growth.status != "OK":
        raise RuntimeError("Revenue growth calculation blocked")
    pack = load_policy_catalog()["AU_IPO_MAINBOARD"].pack
    pat = tuple(
        row.value_decimal
        for row in rows
        if row.field_key == "fin.pat"
        and row.value_decimal is not None
        and row.page_index0 == 93
        and row.period_key.startswith("FULL_YEAR")
    )[:3]
    policy_inputs = (
        {"calc.profit_metric": Input(pat, "Tonbo public RHP, PDF page 93")}
        if len(pat) == 3
        else {}
    )
    verdicts = evaluate_pack(
        pack, policy_inputs, board="MAINBOARD", has_allotment=False
    )
    policy_status = aggregate_status(verdicts)
    OUT.mkdir(parents=True, exist_ok=True)
    stem = "tonbo_real_candidate_draft"
    working = build_workbook(
        (_source("rev", revenue), _source("rev_prior", previous)),
        (
            MetricSpec(
                "revenue_growth",
                "FM-01",
                {"rev": "rev", "rev_prior": "rev_prior"},
                "Summary",
            ),
        ),
    )
    working.workbook["Summary"]["A1"] = STAMP
    working_path = OUT / f"{stem}_ipo_working.xlsx"
    save_workbook(working, working_path)
    template = load_template(ROOT / "templates/ic_note_mainboard.yaml")
    public_pack = load_policy_catalog()["AU_IPO_MAINBOARD_PUBLIC"].pack
    regulatory = evaluate_pack(
        public_pack, policy_inputs, board="MAINBOARD", has_allotment=False
    )
    claims = {
        **build_claims(
            rows,
            _policy_claim_input(verdicts, policy_status),
            companions=_price_band_ad(),
            extra=_limit_claims(verdicts, regulatory),
        ),
        "executive_summary": _claim(
            "executive_summary",
            "Unverified revenue candidate: {value} INR million; reviewer verification required.",
            revenue,
        ),
        "financial_analysis": _claim(
            "financial_analysis",
            "Unverified full-year revenue candidate: {value} INR million; reviewer verification required.",
            revenue,
        ),
    }
    coverage = measure_coverage(template, claims)
    note = build_note(template, claims, draft_watermark=STAMP)
    note.document.add_paragraph(_coverage_line(coverage))
    for block in build_offline_sections("tonbo-real-sample", accepted_facts={}):
        note.document.add_paragraph(block.text)
    note_path = OUT / f"{stem}_ic_note.docx"
    save_docx(note, note_path)
    exceptions = (
        ExceptionRecord(
            "LOW_CONFIDENCE",
            "Tonbo public RHP",
            "CANDIDATE_UNVERIFIED",
            revenue.field_key,
            revenue.page_index0,
            "Verify candidate against page image",
            "reviewer",
            "HIGH",
        ),
        ExceptionRecord(
            "MISSING",
            "reviewer",
            "REVIEWER_ASSUMPTION_REQUIRED",
            "proposal_amount",
            None,
            "Enter proposed amount and exposure inputs",
            "reviewer",
            "HIGH",
        ),
    )
    report = build_exception_report(exceptions, "unverified-candidate-state")
    report.workbook["Exceptions"]["B1"] = STAMP
    exception_path = OUT / f"{stem}_exception_report.xlsx"
    report.workbook.save(exception_path)
    audit = build_audit_pack(
        (
            AuditRecord(
                "Extracted Field Record",
                revenue.field_key,
                {
                    "source_file": "Tonbo public RHP",
                    "page_or_section": revenue.page_index0,
                    "value": str(revenue.value_decimal),
                    "quote": revenue.excerpt,
                    "status": "UNVERIFIED_CANDIDATE",
                    "policy_pack": pack.pack,
                    "policy_status": pack.status,
                },
            ),
        ),
        "unverified-candidate-state",
    )
    audit.workbook["Audit Export"]["J1"] = STAMP
    audit_path = OUT / f"{stem}_audit_trail.xlsx"
    audit_json = OUT / f"{stem}_audit_trail.json"
    save_audit_pack(audit, audit_path, audit_json)
    audit_data = json.loads(audit_json.read_text(encoding="utf-8"))
    audit_data["stamp"] = STAMP
    audit_json.write_text(json.dumps(audit_data, sort_keys=True), encoding="utf-8")
    summary = {
        "stamp": STAMP,
        "candidate_count": len(rows),
        "calculation": {
            "formula": "FM-01",
            "value": str(growth.value),
            "status": growth.status,
        },
        "policy_pack": pack.pack,
        "policy_status": pack.status,
        "aggregate_status": policy_status,
        "exposure_inputs": "Not available; reviewer assumption",
        "section_coverage": str(coverage.strict_percent.quantize(Decimal("0.01"))),
        "sections_populated": len(coverage.populated),
        "sections_total": coverage.total,
        "populated_sections": list(coverage.populated),
        "partly_populated_sections": list(coverage.partial),
        "sections_with_stated_reasons": coverage.with_reasons,
        "section_coverage_with_stated_reasons": str(
            coverage.with_reasons_percent.quantize(Decimal("0.01"))
        ),
        "reviewer_owned_sections": list(coverage.reviewer_owned),
        "unpopulated_sections": coverage.unpopulated,
        "note": "Strict: every input of a section is a cited candidate. With stated reasons "
        "adds the sections only a person may fill. Candidates are unverified.",
    }
    (OUT / f"{stem}_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    return working_path, note_path, exception_path, audit_path


if __name__ == "__main__":
    for output in build_real_sample():
        print(output.relative_to(ROOT))
