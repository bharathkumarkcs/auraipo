"""Evaluate A19 mandatory bank fields against the Tonbo draft gold rows (A21).

These are hit rates against an unverified draft (DRAFT_UNVERIFIED on every row), not an accuracy
number. Never edits gold files.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.extract.bank_fields import load_bank_field_map  # noqa: E402
from app.extract.facts import extract_facts  # noqa: E402
from app.extract.financials import extract_financials  # noqa: E402
from app.reading.pdf import PdfFile  # noqa: E402
from app.reading.plumber_words import PlumberWords  # noqa: E402
from app.reading.table_reader import read_tables  # noqa: E402
from app.extract.scoring import score  # noqa: E402
from eval.extract.score_facts import (
    _is_hit,
    _load_key_map,
    _norm_key,
    _resolve_lookup_key,
)  # noqa: E402
from eval.extract.score_financials import GOLD as FIN_GOLD, load_gold  # noqa: E402
from app.extract.facts import RULES  # noqa: E402
from app.extract.facts_offer import OFFER_KEYS  # noqa: E402
from app.extract.facts_structural import STRUCTURAL_KEYS  # noqa: E402
from app.extract.facts_tables import TABLE_KEYS  # noqa: E402
from app.extract.facts_text import TEXT_RULES  # noqa: E402

PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"


def main() -> None:
    mappings = load_bank_field_map()
    mandatory_dict_keys = {k for m in mappings for k in m.dictionary_keys}
    key_map = _load_key_map()
    rev_map: dict[str, set[str]] = {}
    for ext_k, dict_k in key_map.items():
        rev_map.setdefault(dict_k, set()).add(ext_k)

    # Financials (matching either direct dict key or mapped extractor key in gold)
    fin_gold = [
        g
        for g in load_gold(FIN_GOLD)
        if g.key in mandatory_dict_keys or key_map.get(g.key) in mandatory_dict_keys
    ]
    pages = sorted({g.page_index for g in fin_gold})
    with PdfFile(PDF) as pf, PlumberWords(PDF) as pw:
        tables = []
        for p in pages:
            w, h = pw.page_size(p)
            tables += read_tables(
                pw.words(p), page_index=p, page_width=w, page_height=h
            )
        fin_ext = extract_financials(tables)
        all_texts = pf.all_text()
        facts = extract_facts(all_texts, pw.words)

    fin_report = score(fin_gold, fin_ext.candidates)
    fin_hits = fin_report.hits

    # Facts matching A19 dictionary keys
    with FIN_GOLD.open(encoding="utf-8-sig", newline="") as handle:
        raw_rows = [
            r
            for r in csv.DictReader(handle)
            if not r["key"].startswith(("fin.", "bs.", "cf."))
            and (
                r["key"].split("[", 1)[0] in mandatory_dict_keys
                or key_map.get(r["key"].split("[", 1)[0]) in mandatory_dict_keys
            )
        ]

    rule_keys = (
        {r[0] for r in [*RULES, *TEXT_RULES]}
        | set(TABLE_KEYS)
        | set(STRUCTURAL_KEYS)
        | set(OFFER_KEYS)
    )
    by_norm = {_norm_key(f.key): f for f in facts}
    fact_hits = 0
    misses: list[tuple[str, str, str, str]] = []
    for r in raw_rows:
        lookup, has_rule = _resolve_lookup_key(
            r["key"], r["period"], rule_keys, key_map
        )
        f = by_norm.get(_norm_key(lookup))
        if f is not None and _is_hit(f.status, f.value, r["value"]):
            fact_hits += 1
        else:
            misses.append(
                (
                    r["id"],
                    r["key"],
                    r["value"],
                    "" if f is None else f"{f.status}:{f.value}",
                )
            )

    total = len(fin_gold) + len(raw_rows)
    hits = fin_hits + fact_hits
    print(
        f"Mandatory-field hit rate against draft (Tonbo dev): {hits}/{total} (financials {fin_hits}/{len(fin_gold)}, facts {fact_hits}/{len(raw_rows)})"
    )
    for m in misses:
        print("  miss:", m)


if __name__ == "__main__":
    main()
