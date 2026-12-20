"""ACCURACY_PLAN step 0: reader keys join the bank field map; per-document coverage."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from app.extract.bank_fields import (
    BankFieldMapping,
    bank_field_coverage,
    check_mandatory_fields,
    load_bank_field_map,
    load_key_aliases,
    resolve_keys,
)
from app.extract.field_dictionary import load_field_dictionary
from app.extract.prediction_export import load_key_map

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.extract.coverage_by_doc import (  # noqa: E402
    DocumentCoverage,
    coverage_for_keys,
    render_markdown,
)
from eval.extract.splits import load_splits, split_of  # noqa: E402


@pytest.mark.unit
def test_every_alias_targets_a_dictionary_key() -> None:
    dictionary = load_field_dictionary(ROOT / "fields" / "field_dictionary.yaml")
    aliases = load_key_aliases()
    assert aliases, "key_aliases.yaml must not be empty"
    for source, target in aliases.items():
        assert target in dictionary, f"{source} -> unknown dictionary key {target}"
        assert source != target


@pytest.mark.unit
def test_aliases_agree_with_exact_gold_key_map_entries() -> None:
    exact = load_key_map()
    for source, target in load_key_aliases().items():
        if source in exact:
            assert exact[source] == target, f"{source}: alias {target} vs gold map {exact[source]}"


@pytest.mark.unit
def test_resolve_keys_adds_dictionary_key_and_drops_period_suffix() -> None:
    aliases = {"issue.price_floor": "issue.price_band_floor"}
    resolved = resolve_keys(["issue.price_floor", "fin.net_worth[average]"], aliases)
    assert resolved == frozenset({"issue.price_floor", "issue.price_band_floor", "fin.net_worth"})


@pytest.mark.unit
def test_mandatory_warning_is_cleared_by_an_aliased_reader_key() -> None:
    mappings = (
        BankFieldMapping(
            "price band", ("issue.price_band_floor", "issue.price_band_cap"), "CRITICAL"
        ),
    )
    aliases = {
        "issue.price_floor": "issue.price_band_floor",
        "issue.price_cap": "issue.price_band_cap",
    }
    warnings = check_mandatory_fields(
        ["issue.price_floor", "issue.price_cap"], mappings=mappings, aliases=aliases
    )
    assert warnings == []


@pytest.mark.unit
def test_coverage_needs_every_key_unless_the_field_accepts_any() -> None:
    mappings = (
        BankFieldMapping(
            "price band", ("issue.price_band_floor", "issue.price_band_cap"), "CRITICAL"
        ),
        BankFieldMapping(
            "total debt",
            ("fin.borrowings_current", "fin.debt_securities"),
            "NON_CRITICAL",
            "any",
        ),
    )
    rows = bank_field_coverage(
        ["issue.price_band_floor", "fin.debt_securities"], mappings=mappings, aliases={}
    )
    by_name = {r.bank_name: r for r in rows}
    assert by_name["price band"].status == "MISSING"
    assert by_name["price band"].missing_keys == ("issue.price_band_cap",)
    assert by_name["total debt"].status == "FOUND"
    assert by_name["total debt"].found_keys == ("fin.debt_securities",)


@pytest.mark.unit
def test_bank_map_require_values_are_valid() -> None:
    for entry in load_bank_field_map():
        assert entry.require in {"all", "any"}


@pytest.mark.unit
def test_document_coverage_counts_found_fields() -> None:
    mappings = (
        BankFieldMapping("issuer name", ("issuer.legal_name",), "CRITICAL"),
        BankFieldMapping("industry", ("issuer.industry",), "CRITICAL"),
    )
    doc = coverage_for_keys("a.pdf", "train", ["issuer.legal_name"], mappings=mappings, aliases={})
    assert isinstance(doc, DocumentCoverage)
    assert (doc.found, doc.total) == (1, 2)


@pytest.mark.unit
def test_holdout_rows_show_only_the_total() -> None:
    mappings = (BankFieldMapping("issuer name", ("issuer.legal_name",), "CRITICAL"),)
    seen = coverage_for_keys("t.pdf", "train", ["issuer.legal_name"], mappings=mappings, aliases={})
    held = coverage_for_keys("h.pdf", "holdout", [], mappings=mappings, aliases={})
    text = render_markdown([seen, held])
    assert "| issuer name | CRITICAL | Y |" in text
    assert "h.pdf" in text and "0/1" in text
    assert text.count("| issuer name |") == 1  # hold-out per-field cells are not printed


@pytest.mark.unit
def test_splits_keep_holdout_apart_from_train() -> None:
    splits = load_splits()
    hold = {d.sha256 for d in splits if d.split == "holdout"}
    train = {d.sha256 for d in splits if d.split == "train"}
    assert hold and train
    assert not hold & train
    harit = next(d for d in splits if "Harit" in d.path)
    assert split_of(harit.sha256) == "holdout"


_PRICE = BankFieldMapping(
    "price band",
    ("issue.price_band_floor", "issue.price_band_cap"),
    "CRITICAL",
    "all",
    ("DRHP",),
)


@pytest.mark.unit
def test_a_field_a_drhp_cannot_hold_is_not_in_document_type() -> None:
    (row,) = bank_field_coverage([], mappings=(_PRICE,), aliases={}, document_type="DRHP")
    assert row.status == "NOT_IN_DOCUMENT_TYPE"
    (rhp,) = bank_field_coverage([], mappings=(_PRICE,), aliases={}, document_type="RHP")
    assert rhp.status == "MISSING"


@pytest.mark.unit
def test_a_field_printed_as_blank_is_blank_in_document() -> None:
    (row,) = bank_field_coverage(
        [], blank_keys=["issue.price_floor"], mappings=(_PRICE,),
        aliases={"issue.price_floor": "issue.price_band_floor"}, document_type="RHP",
    )  # fmt: skip
    assert row.status == "BLANK_IN_DOCUMENT"


@pytest.mark.unit
def test_found_wins_over_document_type() -> None:
    keys = ["issue.price_band_floor", "issue.price_band_cap"]
    (row,) = bank_field_coverage(keys, mappings=(_PRICE,), aliases={}, document_type="DRHP")
    assert row.status == "FOUND"


@pytest.mark.unit
def test_no_warning_when_every_document_is_of_a_type_without_the_field() -> None:
    assert check_mandatory_fields([], mappings=(_PRICE,), aliases={}, document_types=["DRHP"]) == []
    warned = check_mandatory_fields(
        [], mappings=(_PRICE,), aliases={}, document_types=["DRHP", "PRICE_BAND_AD"]
    )
    assert {w.field_key for w in warned} == {
        "issue.price_band_floor",
        "issue.price_band_cap",
    }


@pytest.mark.unit
def test_a_field_that_accepts_any_key_warns_only_when_none_is_found() -> None:
    objects = BankFieldMapping(
        "objects of issue", ("obj.items", "objects.purpose"), "CRITICAL", "any"
    )
    assert check_mandatory_fields(["objects.purpose"], mappings=(objects,), aliases={}) == []
    assert len(check_mandatory_fields([], mappings=(objects,), aliases={})) == 2


@pytest.mark.unit
def test_bank_map_document_types_are_offer_document_types() -> None:
    for entry in load_bank_field_map():
        assert set(entry.not_in_document_types) <= {"DRHP", "RHP"}
    by_name = {e.bank_name: e for e in load_bank_field_map()}
    assert by_name["price band"].not_in_document_types == ("DRHP",)
    assert by_name["anchor investor fields"].not_in_document_types == ("DRHP", "RHP")
    assert "objects.purpose" in by_name["objects of issue"].dictionary_keys
