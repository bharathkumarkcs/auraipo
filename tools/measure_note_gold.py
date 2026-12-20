"""Measure notes from allowed AI-reviewed keys and public policy packs only."""

from __future__ import annotations

import csv
import gc
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml
from app.extract.bank_fields import load_key_aliases
from app.outputs.note import PLACEHOLDER, Claim, build_note, load_template
from app.outputs.note_sections import plan_sections
from app.policy.catalog import load_policy_catalog
from app.policy.derived_inputs import AnnualFact, derive_public_inputs
from app.policy.engine import Input, evaluate_pack
from app.reading.pdf import PdfFile
from app.reading.pipeline import ExtractedCandidate, run_pipeline

ROOT = Path(__file__).resolve().parents[1]
VERIFIED = ROOT / "eval" / "gold" / "verified"
PUBLIC_PACKS = {"MAINBOARD": "AU_IPO_MAINBOARD_PUBLIC", "SME": "AU_IPO_SME_PUBLIC"}


def selected_deals() -> list[tuple[str, dict[str, str]]]:
    """Select only named train, dev and reserve entries; never inspect a sealed split."""
    train = yaml.safe_load(
        (ROOT / "datasets" / "HOLDOUT.yaml").read_text(encoding="utf-8")
    )["train"]
    dev = yaml.safe_load((ROOT / "datasets" / "DEV.yaml").read_text(encoding="utf-8"))
    return [("train", entry) for entry in train] + [
        (split, entry) for split in ("dev", "reserve") for entry in dev[split]
    ]


def _period(candidate: ExtractedCandidate) -> str:
    if "[" in candidate.field_key:
        return candidate.field_key.partition("[")[2].rstrip("]")
    if candidate.kind == "fact":
        return "STATIC"
    return candidate.period_end.isoformat() if candidate.period_end else "OTHER"


def _same(candidate: ExtractedCandidate, value: str) -> bool:
    if candidate.value_decimal is not None:
        try:
            return candidate.value_decimal == Decimal(value.replace(",", ""))
        except InvalidOperation:
            return False
    return (
        bool(candidate.value_text)
        and candidate.value_text.strip().casefold() == value.strip().casefold()
    )


def _accepted_candidates(
    key_path: Path, candidates: tuple[ExtractedCandidate, ...]
) -> tuple[ExtractedCandidate, ...]:
    aliases = load_key_aliases()
    by_slot: dict[tuple[str, str], list[ExtractedCandidate]] = {}
    for candidate in candidates:
        if candidate.status != "FOUND":
            continue
        key = aliases.get(
            candidate.field_key.split("[", 1)[0], candidate.field_key.split("[", 1)[0]
        )
        by_slot.setdefault((key, _period(candidate)), []).append(candidate)
    accepted: list[ExtractedCandidate] = []
    with key_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if "AI review" not in row["verified_by"]:
                continue
            pages = {int(token) for token in row["pages"].split("|") if token}
            slot = (aliases.get(row["key"], row["key"]), row["period"])
            matches = [
                candidate
                for candidate in by_slot.get(slot, ())
                if candidate.page_index0 + 1 in pages and _same(candidate, row["value"])
            ]
            if matches:
                accepted.append(
                    max(matches, key=lambda candidate: candidate.confidence)
                )
    return tuple(accepted)


def _policy_inputs(candidates: tuple[ExtractedCandidate, ...]) -> dict[str, Input]:
    inputs: dict[str, Input] = {}
    annual: list[AnnualFact] = []
    for candidate in candidates:
        key = candidate.field_key.split("[", 1)[0]
        value: Decimal | str | None = (
            candidate.value_decimal
            if candidate.value_decimal is not None
            else candidate.value_text
        )
        if value is None:
            continue
        evidence = f"AI-reviewed-key:{key}:p{candidate.page_index0}"
        inputs.setdefault(key, Input(value, evidence))
        if (
            candidate.value_decimal is not None
            and key.startswith("fin.")
            and candidate.period_end
        ):
            annual.append(
                AnnualFact(
                    key,
                    candidate.period_key,
                    candidate.value_decimal * Decimal(candidate.unit_scale or 1),
                    evidence,
                    "ACCEPTED",
                )
            )
    inputs.update(derive_public_inputs(inputs, annual))
    return inputs


def _waiting_sections(template, note, claims, unavailable) -> list[str]:
    waiting: list[str] = []
    for section, (_, status) in zip(template.sections, note.section_status):
        if status != "EMPTY":
            continue
        if section.title in {"Recommendation Fields", "Proposed By and Checked By"}:
            waiting.append(section.title)
            continue
        keys = set(PLACEHOLDER.findall(" ".join(section.blocks))) | {
            key for _, key in section.table
        }
        if (
            keys
            and not any(key in claims for key in keys)
            and any(
                key in unavailable and unavailable[key].kind == "REVIEWER_INPUT"
                for key in keys
            )
        ):
            waiting.append(section.title)
    return waiting


def _synthetic_sme() -> tuple[int, int]:
    template = load_template(ROOT / "templates" / "ic_note_sme.yaml")
    claims: dict[str, Claim] = {}
    for index, section in enumerate(template.sections):
        if index % 3:
            continue
        keys = PLACEHOLDER.findall(" ".join(section.blocks)) + [
            key for _, key in section.table
        ]
        if keys:
            key = keys[0]
            claims[key] = Claim(
                key, "SYNTHETIC cited fact.", "FACT", "SYNTHETIC.pdf", 0, "1", key
            )
    note = build_note(
        template, claims, draft_watermark="draft for review, not investment advice"
    )
    return sum(status == "POPULATED" for _, status in note.section_status), len(
        note.section_status
    )


def main() -> None:
    catalog = load_policy_catalog(overlay=ROOT / "policy" / "packs" / "does-not-exist")
    lines = [
        "# Note fill from permitted AI-reviewed keys",
        "",
        "Answer key: AI review, not a bank person. These are train, dev and reserve documents only; no SEALED_W5 file or key was opened. Public policy packs are not bank-approved.",
        "Only a candidate whose value, period and cited page match an AI-reviewed key is used as an accepted input for this measurement. This is evaluation acceptance, not human approval. The public policy engine calculates rule results; every result is not bank-approved.",
        "Recommendation values remain blank. Empty sections waiting only on a person are listed separately below.",
        "",
        "| Split | Deal | Filled sections / all sections | Fill | Key status | Pack |",
        "|---|---|---:|---:|---|---|",
    ]
    details: list[str] = []
    met = 0
    measured = 0
    no_key = 0
    for split, entry in selected_deals():
        relative = Path(entry["path"])
        pdf_path = (ROOT / relative).resolve()
        assert pdf_path.is_relative_to((ROOT / "samples").resolve())
        assert "SEALED_W5" not in str(pdf_path).upper()
        key_path = VERIFIED / f"{pdf_path.stem}.csv"
        board = "SME" if entry.get("board") == "SME" else "MAINBOARD"
        template = load_template(ROOT / "templates" / f"ic_note_{board.lower()}.yaml")
        if not key_path.exists():
            no_key += 1
            lines.append(
                f"| {split} | {pdf_path.name} | Not available / {len(template.sections)} | Not measured | AI-reviewed key absent | pack: not approved by bank |"
            )
            details.append(
                f"- {split} / {pdf_path.name}: no accepted key; note fill not measured."
            )
            continue
        with PdfFile(pdf_path) as pdf:
            pages = pdf.all_text()
        outcome = run_pipeline(pdf_path)
        accepted = _accepted_candidates(key_path, outcome.candidates)
        pack = catalog[PUBLIC_PACKS[board]].pack
        verdicts = evaluate_pack(pack, _policy_inputs(accepted), board=board)
        plan = plan_sections(accepted, pages, verdicts, file_name=pdf_path.name)
        note = build_note(
            template,
            plan.claims,
            unavailable=plan.unavailable,
            draft_watermark="draft for review, not investment advice",
        )
        filled = sum(status == "POPULATED" for _, status in note.section_status)
        total = len(note.section_status)
        percent = Decimal(filled) * 100 / Decimal(total)
        met += percent >= Decimal(90)
        measured += 1
        lines.append(
            f"| {split} | {pdf_path.name} | {filled} / {total} | {percent:.1f}% | AI review, not a bank person ({len(accepted)} matched candidates) | pack: not approved by bank |"
        )
        waiting = _waiting_sections(template, note, plan.claims, plan.unavailable)
        details.append(
            f"- {split} / {pdf_path.name}: empty only because a person has not approved or entered something: {', '.join(waiting) if waiting else 'none'}. Other empty sections: {', '.join(title for title, status in note.section_status if status == 'EMPTY' and title not in waiting) or 'none'}."
        )
        print(lines[-1], flush=True)
        del pages, outcome, accepted, verdicts, plan, note
        gc.collect()
    sme_filled, sme_total = _synthetic_sme()
    lines.extend(
        (
            "",
            f"Measured real deals meeting 90%: {met}/{measured}. Deals without an AI-reviewed key: {no_key}.",
            f"Synthetic SME-shaped stress case: {sme_filled}/{sme_total} ({Decimal(sme_filled) * 100 / Decimal(sme_total):.1f}%). SYNTHETIC; excluded from the real-deal count.",
            "",
            "## Empty-section reasons",
            "",
            *details,
        )
    )
    report = ROOT / "reports" / "note_fill_samples.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{report}: {measured} measured, {no_key} without a key, {met} at 90%")


if __name__ == "__main__":
    main()
