"""The demo preload reads bank figures from a local JSON file (values here are SYNTHETIC)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

TOOL = Path(__file__).resolve().parents[4] / "tools" / "demo_preload.py"


def _tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("demo_preload_under_test", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_bank_figures_file_is_read_as_plain_strings(tmp_path: Path) -> None:
    path = tmp_path / "figures.json"
    path.write_text(
        json.dumps(
            {
                "as_on_date": "2000-01-31",
                "note": "SYNTHETIC",
                "figures": {
                    "bank.net_worth_rs": "1000.50",
                    "bank.proposed_application_rs": 30,
                },
            }
        ),
        encoding="utf-8",
    )
    body = _tool().load_bank_figures(path)
    assert body == {
        "as_on_date": "2000-01-31",
        "note": "SYNTHETIC",
        "figures": {
            "bank.net_worth_rs": "1000.50",
            "bank.proposed_application_rs": "30",
        },
    }


@pytest.mark.parametrize(
    "content",
    [
        {"figures": {"bank.net_worth_rs": "1"}},
        {"as_on_date": "2000-01-31", "figures": {}},
        {"as_on_date": "2000-01-31", "figures": {"net_worth": "1"}},
        {"as_on_date": "2000-01-31", "figures": {"bank.net_worth_rs": 1.5}},
    ],
)
def test_bad_bank_figures_file_is_refused(tmp_path: Path, content: dict[str, object]) -> None:
    path = tmp_path / "figures.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    module = _tool()
    with pytest.raises(module.PreloadError):
        module.load_bank_figures(path)


def test_companion_argument_names_a_file_and_a_document_type(tmp_path: Path) -> None:
    pdf = tmp_path / "rating.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    module = _tool()
    assert module.parse_companion(f"{pdf}=RATING_RATIONALE") == (
        pdf,
        "RATING_RATIONALE",
    )
    with pytest.raises(module.PreloadError):
        module.parse_companion(str(pdf))
    with pytest.raises(module.PreloadError):
        module.parse_companion(f"{tmp_path / 'missing.pdf'}=RATING_RATIONALE")
    with pytest.raises(module.PreloadError):
        module.parse_companion(f"{pdf}=rating rationale")


class _FakeApi:
    def __init__(self, candidates: list[dict[str, str]]) -> None:
        self._candidates = candidates

    def result(self, _method: str, _path: str) -> dict[str, object]:
        return {"candidates": self._candidates}


def test_the_same_number_written_two_ways_is_one_reading() -> None:
    api = _FakeApi(
        [
            {"value": "700.00", "candidate_id": "a"},
            {"value": "700", "candidate_id": "b"},
        ]
    )
    picked = _tool()._first_candidate(api, "d", "issue.price_band_cap", "STATIC")
    assert picked is not None and picked["candidate_id"] == "a"


def test_two_different_numbers_are_left_for_a_person() -> None:
    api = _FakeApi([{"value": "700", "candidate_id": "a"}, {"value": "701", "candidate_id": "b"}])
    assert _tool()._first_candidate(api, "d", "issue.price_band_cap", "STATIC") is None
