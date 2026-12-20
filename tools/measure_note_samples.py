"""Measure Word note section fill using accepted facts from train/dev answer keys
(eval/gold/verified/, labelled "AI review, not a bank person") plus one SYNTHETIC SME stress case.

Never reads SEALED_W5, eval/gold/verified_holdout_w5/, reserve documents, or bank_package/.
Run from repository root:
    PYTHONPATH=backend python tools/measure_note_samples.py
"""

from __future__ import annotations

import csv
import gc
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
from app.outputs.note import build_note, load_template
from app.outputs.note_sections import plan_sections
from app.policy.derived_inputs import AnnualFact, derive_public_inputs
from app.policy.engine import Input, evaluate_pack, parse_pack
from app.reading.pdf import PdfFile
from app.trust.citation import quote_on_page

ROOT = Path(__file__).resolve().parents[1]
VERIFIED_DIR = ROOT / "eval" / "gold" / "verified"
DEV_YAML = ROOT / "datasets" / "DEV.yaml"
PACKS_DIR = ROOT / "policy" / "packs"

TRAIN_SAMPLES: tuple[tuple[str, str, str], ...] = (
    ("Tonbo RHP (train)", "samples/tonbo_imaging/Tonbo_RHP_2026-10_BSE.pdf", "MAIN"),
    (
        "HDB DRHP (train)",
        "samples/hdb_financial_services/HDB_DRHP_2024-10_SEBI.pdf",
        "MAIN",
    ),
    (
        "Encube DRHP (train)",
        "samples/encube_ethicals/Encube_Ethicals_DRHP_2026-08_SEBI.pdf",
        "MAIN",
    ),
)

HUMAN_ONLY_SECTION_TITLES = frozenset(
    {
        "Current Exposure Summary",
        "Proposal",
        "Proposed By and Checked By",
        "Recommendation Fields",
    }
)


@dataclass(frozen=True)
class AcceptedCandidate:
    field_key: str
    value_text: str | None
    value_decimal: Decimal | None
    period_key: str
    scope: str | None
    page_index0: int
    excerpt: str


def _parse_decimal(raw: str) -> Decimal | None:
    cleaned = raw.strip().replace(",", "")
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _pick_page_index0(pages_str: str, excerpt: str, pages: list[str]) -> int:
    candidates = [int(p) - 1 for p in pages_str.split("|") if p.strip().isdigit()]
    for idx in candidates:
        if 0 <= idx < len(pages) and excerpt and quote_on_page(excerpt, pages[idx]):
            return idx
    return candidates[0] if candidates else 0


def _extract_excerpt(page_text: str, val_str: str) -> str:
    first_val = val_str.split("|", 1)[0].strip()
    candidates = [first_val]
    dec = _parse_decimal(first_val)
    if dec is not None:
        s = format(dec, "f")
        if "." in s:
            int_p, frac_p = s.lstrip("-").split(".", 1)
            grouped = f"{int(int_p):,}.{frac_p}"
            if dec < 0:
                candidates.extend([f"-{grouped}", f"({grouped})"])
            else:
                candidates.append(grouped)
        else:
            grouped = f"{abs(int(s)):,}"
            candidates.extend([f"-{grouped}", f"({grouped})"] if dec < 0 else [grouped])
    for line in page_text.splitlines():
        if any(c in line for c in candidates if c):
            return line.strip()
    return first_val


def _load_verified_csv(
    csv_path: Path, pages: list[str]
) -> tuple[list[AcceptedCandidate], dict[str, Input]]:
    lines = [
        ln
        for ln in csv_path.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.lstrip().startswith("#")
    ]
    reader = csv.DictReader(lines)
    candidates: list[AcceptedCandidate] = []
    inputs: dict[str, Input] = {}
    annual: list[AnnualFact] = []
    for row in reader:
        key = row["key"].strip()
        period = row["period"].strip()
        val_str = row["value"].strip()
        if "|" in val_str:
            val_str = val_str.split("|", 1)[0].strip()
        dec = _parse_decimal(val_str)
        period_key = "STATIC" if period == "STATIC" else f"FULL_YEAR:{period}"
        raw_quote = (row.get("quote") or "").strip()
        idx0 = _pick_page_index0(row["pages"], raw_quote, pages)
        quote = raw_quote or (
            _extract_excerpt(pages[idx0], val_str)
            if 0 <= idx0 < len(pages)
            else val_str
        )
        candidates.append(
            AcceptedCandidate(
                field_key=key,
                value_text=val_str,
                value_decimal=dec,
                period_key=period_key,
                scope="restated_consolidated",
                page_index0=idx0,
                excerpt=quote,
            )
        )
        ev_id = f"verified:{csv_path.stem}:{key}:{period}"
        if dec is not None:
            inputs[key] = Input(value=dec, evidence_id=ev_id, state="ACCEPTED")
            if period != "STATIC":
                annual.append(AnnualFact(key, period_key, dec, ev_id, "ACCEPTED"))
        elif val_str:
            inputs[key] = Input(value=val_str, evidence_id=ev_id, state="ACCEPTED")
    for dkey, dval in derive_public_inputs(inputs, annual).items():
        inputs.setdefault(dkey, dval)
    return candidates, inputs


def _deal_list() -> list[tuple[str, str, str]]:
    deals = list(TRAIN_SAMPLES)
    dev_data = yaml.safe_load(DEV_YAML.read_text(encoding="utf-8"))
    for item in dev_data.get("dev", []):
        rel = item["path"]
        board = str(item.get("board", "MAIN")).upper()
        deals.append((f"{Path(rel).stem} (dev)", rel, board))
    return deals


def _synthetic_sme_stress_case() -> tuple[str, int, int, Decimal, list[str], list[str]]:
    template = load_template(ROOT / "templates" / "ic_note_sme.yaml")
    pack = parse_pack((PACKS_DIR / "public_regulatory_sme.yaml").read_bytes())
    synthetic_pages = [
        (
            "SYNTHETIC SME ISSUER LIMITED\n100% Book Built Issue\n"
            "Fresh Issue of 25,00,000 Equity Shares\n"
            "Revenue from operations 1,850.00\nRestated Profit for the year 145.00\n"
            "EBITDA 260.00\nNet worth 620.00\nNet cash from operating activities 110.00"
        )
    ]
    candidates = [
        AcceptedCandidate(
            "issuer.legal_name",
            "SYNTHETIC SME ISSUER LIMITED",
            None,
            "STATIC",
            "restated_consolidated",
            0,
            "SYNTHETIC SME ISSUER LIMITED",
        ),
        AcceptedCandidate(
            "issue.type",
            "100% Book Built Issue",
            None,
            "STATIC",
            "restated_consolidated",
            0,
            "100% Book Built Issue",
        ),
        AcceptedCandidate(
            "issue.fresh_shares",
            "2500000",
            Decimal(2500000),
            "STATIC",
            "restated_consolidated",
            0,
            "25,00,000 Equity Shares",
        ),
        AcceptedCandidate(
            "fin.revenue_from_operations",
            "1850.00",
            Decimal("1850.00"),
            "FULL_YEAR:2026-03-31",
            "restated_consolidated",
            0,
            "Revenue from operations 1,850.00",
        ),
        AcceptedCandidate(
            "fin.pat",
            "145.00",
            Decimal("145.00"),
            "FULL_YEAR:2026-03-31",
            "restated_consolidated",
            0,
            "Restated Profit for the year 145.00",
        ),
        AcceptedCandidate(
            "fin.cfo",
            "110.00",
            Decimal("110.00"),
            "FULL_YEAR:2026-03-31",
            "restated_consolidated",
            0,
            "Net cash from operating activities 110.00",
        ),
    ]
    inputs = {
        "fin.ebitda": Input(Decimal("260.00"), "syn:ebitda", "ACCEPTED"),
        "derived.ebitda_last3": Input(
            (Decimal("260.00"), Decimal("210.00"), Decimal("180.00")),
            "syn:ebitda3",
            "ACCEPTED",
        ),
        "derived.price_band_cap_pct_of_floor": Input(
            Decimal("105.00"), "syn:band", "ACCEPTED"
        ),
        "derived.lot_value_at_floor": Input(Decimal(220000), "syn:lot", "ACCEPTED"),
        "derived.anchor_bid_weekdays_before_open": Input(
            Decimal(1), "syn:anchor", "ACCEPTED"
        ),
    }
    verdicts = evaluate_pack(pack, inputs, board=pack.board)
    plan = plan_sections(
        candidates, synthetic_pages, verdicts, file_name="SYNTHETIC_SME.pdf"
    )
    note = build_note(
        template,
        plan.claims,
        unavailable=plan.unavailable,
        draft_watermark="draft for review, not investment advice",
    )
    filled = sum(status == "POPULATED" for _, status in note.section_status)
    total = len(note.section_status)
    pct = Decimal(filled) * 100 / Decimal(total) if total else Decimal(0)
    human_empty = [
        t
        for t, s in note.section_status
        if s != "POPULATED" and t in HUMAN_ONLY_SECTION_TITLES
    ]
    other_empty = [
        t
        for t, s in note.section_status
        if s != "POPULATED" and t not in HUMAN_ONLY_SECTION_TITLES
    ]
    return "SYNTHETIC SME stress case", filled, total, pct, human_empty, other_empty


def main() -> None:
    deals = _deal_list()
    rows: list[tuple[str, int, int, Decimal, list[str], list[str]]] = []
    for name, relative, board in deals:
        pdf_path = ROOT / relative
        csv_path = VERIFIED_DIR / f"{pdf_path.stem}.csv"
        if not csv_path.is_file():
            continue
        with PdfFile(pdf_path) as pdf:
            pages = pdf.all_text()
        candidates, inputs = _load_verified_csv(csv_path, pages)
        pack_file = (
            "public_regulatory_sme.yaml" if board == "SME" else "public_regulatory.yaml"
        )
        pack = parse_pack((PACKS_DIR / pack_file).read_bytes())
        verdicts = evaluate_pack(pack, inputs, board=pack.board)
        plan = plan_sections(candidates, pages, verdicts, file_name=pdf_path.name)
        tpl_file = "ic_note_sme.yaml" if board == "SME" else "ic_note_mainboard.yaml"
        template = load_template(ROOT / "templates" / tpl_file)
        note = build_note(
            template,
            plan.claims,
            unavailable=plan.unavailable,
            draft_watermark="draft for review, not investment advice",
        )
        filled = sum(status == "POPULATED" for _, status in note.section_status)
        total = len(note.section_status)
        pct = Decimal(filled) * 100 / Decimal(total) if total else Decimal(0)
        human_empty = [
            t
            for t, s in note.section_status
            if s != "POPULATED" and t in HUMAN_ONLY_SECTION_TITLES
        ]
        other_empty = [
            t
            for t, s in note.section_status
            if s != "POPULATED" and t not in HUMAN_ONLY_SECTION_TITLES
        ]
        rows.append((name, filled, total, pct, human_empty, other_empty))
        print(f"{name}: {filled}/{total} ({pct:.1f}%)", flush=True)
        del pages, candidates, inputs, verdicts, plan, note
        gc.collect()

    rows.append(_synthetic_sme_stress_case())
    real_rows = [r for r in rows if not r[0].startswith("SYNTHETIC")]
    reached_90 = sum(1 for r in real_rows if r[3] >= Decimal(90))

    def _without_human(row: tuple) -> Decimal:
        _name, filled_, total_, _pct, human_, _other = row
        base = total_ - len(human_)
        return Decimal(filled_) * 100 / Decimal(base) if base else Decimal(0)

    reached_90_wo = sum(1 for r in real_rows if _without_human(r) >= Decimal(90))

    lines = [
        "# Public sample note fill (accepted facts, full output path)",
        "",
        "Measured on **train and dev deals ONLY** using accepted facts from `eval/gold/verified/` (answer key: **AI review, not a bank person**) plus public regulatory policy verdicts (`public_regulatory.yaml` / `public_regulatory_sme.yaml`). Never uses `SEALED_W5`, `eval/gold/verified_holdout_w5/`, reserve documents, or `bank_package/`.",
        "One **SYNTHETIC** SME-shaped deal is included at the bottom as a stress case.",
        "Blank reviewer/recommendation sections (`Proposed By and Checked By`, `Recommendation Fields`, `Current Exposure Summary`, `Proposal`) do not count as filled.",
        "",
        f"**Deals reaching >= 90%, all sections counted:** {reached_90} / {len(real_rows)} train/dev deals.",
        f"**Deals reaching >= 90%, human-only sections left out of the denominator:** {reached_90_wo} / {len(real_rows)}.",
        "",
        "| Deal | Filled | All sections | Fill | Fill without human-only | Empty (human-only) | Empty (missing source/template data) |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for row in rows:
        name, filled, total, pct, human_empty, other_empty = row
        h_str = ", ".join(human_empty) if human_empty else "none"
        o_str = ", ".join(other_empty) if other_empty else "none"
        wo = _without_human(row)
        lines.append(
            f"| {name} | {filled} | {total} | {pct:.1f}% | {wo:.1f}% | {h_str} | {o_str} |"
        )

    if reached_90 < len(real_rows):
        lines.extend(
            [
                "",
                "## Why the result is below 90%",
                "",
                "Target 5 (>= 90% of note sections filled) is **not met** on the train/dev deals using the 25-field answer key + public regulatory pack. What blocks it:",
                "1. **Human-only sections (4 of 24 mainboard / 4 of 21 SME sections = ~16.7%–19.0% ceiling):** `Current Exposure Summary`, `Proposal`, `Proposed By and Checked By`, and `Recommendation Fields` require a human reviewer/bank input and stay empty by design (capped at 20/24 = 83.3% mainboard and 17/21 = 81.0% SME even if every data section is filled).",
                '2. **Narrative sections are extractive only:** Business Overview, Key Business Strategies, Strengths, Promoter Background, Credit Rating, Anchor Assessment, Valuation and Peer Comparison, Shareholding, Financial Analysis and Other Directors are filled only with the document\'s own sentences, quoted verbatim with the page and labelled AI-draft. When no matching section is found they show "Not available"; nothing is generated.',
                "3. **Issue Details** is empty where the cover prints only [●] amounts.",
                "Regulatory Limits now fills from the public regulation rules (PUB.*), and Key Financial Numbers no longer goes empty when a stub-period date is present (both fixed in wave 7).",
                "Year columns follow the document's latest full year (for example FY24/FY23/FY22 on an older filing), not a fixed FY26/FY25/FY24.",
            ]
        )

    report = ROOT / "reports" / "note_fill_samples.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {report} ({reached_90}/{len(real_rows)} >= 90%)")


if __name__ == "__main__":
    main()
