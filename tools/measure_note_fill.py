"""Measure section fill on three labelled SYNTHETIC note scenarios."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from app.outputs.note import PLACEHOLDER, Claim, build_note, load_template


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    scenarios = (
        ("SYNTHETIC mainboard complete", "mainboard", None),
        ("SYNTHETIC mainboard sparse", "mainboard", 2),
        ("SYNTHETIC SME sparse", "sme", 3),
    )
    lines = [
        "# Word note section fill",
        "",
        "Three SYNTHETIC scenarios. The answer key is AI review, not a bank person. This is not a representative deal trial.",
        "Filled means a section has a cited Fact, Calculated, or AI-draft field. Blank Reviewer rows and unavailable reasons do not count as filled.",
        "Every rendered field carries one of Fact, Calculated, Reviewer, or AI-draft. Recommendation values remain blank.",
        "",
        "| Scenario | Filled sections | All sections | Fill |",
        "|---|---:|---:|---:|",
    ]
    for name, board, keep_every in scenarios:
        template = load_template(root / "templates" / f"ic_note_{board}.yaml")
        claims: dict[str, Claim] = {}
        for index, section in enumerate(template.sections):
            if section.title == "Recommendation Fields":
                continue
            if keep_every is not None and index % keep_every:
                continue
            keys = PLACEHOLDER.findall(" ".join(section.blocks))
            keys += [key for _, key in section.table]
            if keys:
                key = keys[0]
                claims[key] = Claim(
                    key, "SYNTHETIC cited fact.", "FACT", "SYNTHETIC.pdf", 0, "1", key
                )
        built = build_note(
            template, claims, draft_watermark="draft for review, not investment advice"
        )
        markers = ("[Fact]", "[Calculated]", "[AI-draft]")
        filled = sum(
            any(
                marker in text
                for text in (*blocks, *(value for _, value in rows))
                for marker in markers
            )
            for _, blocks, rows in built.rendered_sections
        )
        total = len(built.rendered_sections)
        assert filled == sum(state == "POPULATED" for _, state in built.section_status)
        assert all(
            value == ""
            for title, _, rows in built.rendered_sections
            if title == "Recommendation Fields"
            for _, value in rows
        )
        percent = Decimal(filled) * 100 / Decimal(total) if total else Decimal(0)
        lines.append(f"| {name} | {filled} | {total} | {percent:.1f}% |")
    report = root / "reports" / "note_fill.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
