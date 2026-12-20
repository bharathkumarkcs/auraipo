"""Task 1.3: no rule names a sample issuer or carries a literal gold value (decision D7).

Rules were tuned with sight of the development documents, so a rule that only works for one
company would pass the development score and fail on a new one. This guard scans the rule files
(`fields/*.yaml`) and the extraction, reading and retrieval code for:

* the names of the sample issuers, and
* literal values copied from the draft gold files (numbers with five or more significant digits
  that are not round, and long text values).

A match inside a comment line (`#`) is allowed: an authoring note may say what a measurement was
made on. A match anywhere else, including a docstring or a string literal, fails the test.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[4]
SCANNED_CODE = ("backend/app/extract", "backend/app/reading", "backend/app/rag")
SCANNED_RULES = ("fields",)
SUFFIXES = {".py", ".yaml", ".yml"}
GOLD_DIR = ROOT / "eval" / "gold"
SAMPLES_DIR = ROOT / "samples"

# Issuer names of the development, guard and hold-out sets. Folder names under samples/ are
# added at run time, so a new sample cannot be forgotten.
ISSUER_NAMES = ("tonbo", "hdb", "harit", "monomark", "encube")
MIN_FOLDER_WORD = 4
# First words of new sample folders that are also ordinary words in the code ("anchor investor",
# "national stock exchange"); matching them would flag generic rules, not issuer names.
# "capital" (share capital, capital markets, working capital) is a generic word that also opens one
# sample folder name; the issuer token is checked through its other words instead.
COMMON_FOLDER_WORDS = frozenset({"anchor", "national", "german", "rays", "alpine", "capital"})
MIN_SIGNIFICANT_DIGITS = 5
MIN_TEXT_LENGTH = 24
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_COMMENT_TAIL = re.compile(r"\s+#.*$")


def _issuer_words() -> set[str]:
    words = set(ISSUER_NAMES)
    if SAMPLES_DIR.is_dir():
        for folder in SAMPLES_DIR.iterdir():
            first = folder.name.split("_")[0].lower()
            is_name = len(first) >= MIN_FOLDER_WORD and first != "sme"
            if folder.is_dir() and is_name and first not in COMMON_FOLDER_WORDS:
                words.add(first)
    return words


def _significant_digits(raw: str) -> str:
    return raw.replace(",", "").replace(".", "").strip("0")


def _is_distinctive_number(raw: str) -> bool:
    digits = _significant_digits(raw)
    return len(digits) >= MIN_SIGNIFICANT_DIGITS


def _gold_values() -> tuple[set[str], set[str]]:
    """Distinctive numbers (commas removed) and long text values from every draft gold file."""
    numbers: set[str] = set()
    texts: set[str] = set()
    for path in sorted(GOLD_DIR.glob("*_gold_draft.json")):
        labels = json.loads(path.read_text(encoding="utf-8")).get("labels", [])
        for label in labels:
            value = str(label.get("value", "")).strip()
            if _NUMBER.fullmatch(value) and _is_distinctive_number(value):
                numbers.add(value.replace(",", ""))
            elif len(value) >= MIN_TEXT_LENGTH:
                texts.add(value.lower())
    return numbers, texts


def _scanned_files() -> Iterator[Path]:
    for folder in (*SCANNED_CODE, *SCANNED_RULES):
        for path in sorted((ROOT / folder).rglob("*")):
            if path.suffix in SUFFIXES and "__pycache__" not in path.parts:
                yield path


def _code_lines(path: Path) -> Iterator[tuple[int, str]]:
    """Lines with comment lines dropped and trailing comments removed."""
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.lstrip().startswith("#"):
            continue
        yield number, _COMMENT_TAIL.sub("", line)


def _find_issuer_names() -> list[str]:
    pattern = re.compile(r"\b(?:" + "|".join(sorted(_issuer_words())) + r")\b", re.I)
    return [
        f"{path.relative_to(ROOT)}:{number}: issuer name {m.group(0)!r}"
        for path in _scanned_files()
        for number, line in _code_lines(path)
        for m in pattern.finditer(line)
    ]


def _find_gold_values() -> list[str]:
    numbers, texts = _gold_values()
    found: list[str] = []
    for path in _scanned_files():
        for number, line in _code_lines(path):
            literal = {m.group(0).replace(",", "") for m in _NUMBER.finditer(line)}
            found.extend(
                f"{path.relative_to(ROOT)}:{number}: gold number {hit}"
                for hit in sorted(literal & numbers)
            )
            lowered = line.lower()
            found.extend(
                f"{path.relative_to(ROOT)}:{number}: gold text {text[:30]!r}"
                for text in texts
                if text in lowered
            )
    return found


def test_no_rule_or_extractor_names_a_sample_issuer() -> None:
    assert _find_issuer_names() == []


@pytest.mark.skipif(not any(GOLD_DIR.glob("*_gold_draft.json")), reason="gold files absent")
def test_no_rule_or_extractor_carries_a_literal_gold_value() -> None:
    assert _find_gold_values() == []


def test_the_scan_covers_the_rule_files_and_the_three_code_folders() -> None:
    scanned = {p.relative_to(ROOT).parts[:3] for p in _scanned_files()}
    assert ("fields", "label_rules_financials.yaml") in {s[:2] for s in scanned}
    assert {s[2] for s in scanned if s[:2] == ("backend", "app")} == {
        "extract",
        "reading",
        "rag",
    }


def test_a_name_in_a_comment_line_is_allowed_and_one_in_code_is_not(
    tmp_path: Path,
) -> None:
    sample = tmp_path / "rule.py"
    sample.write_text("# measured on Tonbo\nx = 'Tonbo'\ny = 1  # tonbo\n", encoding="utf-8")
    assert [n for n, line in _code_lines(sample) if "tonbo" in line.lower()] == [2]


@pytest.mark.skipif(not any(GOLD_DIR.glob("*_gold_draft.json")), reason="gold files absent")
def test_the_gold_scan_has_values_to_look_for() -> None:
    numbers, texts = _gold_values()
    assert len(numbers) > 100 and texts


def test_the_digit_filter_ignores_round_numbers() -> None:
    assert not _is_distinctive_number("100000")
    assert not _is_distinctive_number("1,000,000")
    assert _is_distinctive_number("3626.48")
    assert _is_distinctive_number("4,690.80")
