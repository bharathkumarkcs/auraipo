"""P2.6: pages routed to OCR are read by the engine when one is given, and flagged for review.

SYNTHETIC: one text page and one image-only page made with reportlab; the engine is a fake that
returns fixed words, so no OCR model runs here.
"""

from __future__ import annotations

import io
import random
from decimal import Decimal
from pathlib import Path

import pytest
from app.reading.ocr import OcrWord
from app.reading.ocr_engine import ocr_factory_for
from app.reading.pipeline import OCR_FLAG, run_ocr_pass, run_pipeline
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

pytestmark = pytest.mark.unit

SENTENCE = "The Offer is being made in accordance with Regulation 6(1) of the SEBI ICDR Regulations"


def _scan_pdf() -> bytes:
    rng = random.Random(7)
    image = Image.new("L", (600, 800), 255)
    pixels = image.load()
    assert pixels is not None
    for _ in range(40000):
        pixels[rng.randrange(600), rng.randrange(800)] = rng.randrange(0, 120)
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(600, 800))
    pdf.drawString(72, 760, "RED HERRING PROSPECTUS")
    pdf.drawString(
        72,
        740,
        "This page has a normal text layer with enough characters to be digital.",
    )
    pdf.drawString(72, 720, "Registration Number: 123456")
    pdf.showPage()
    pdf.drawImage(ImageReader(image), 0, 0, width=600, height=800)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


class _FakeOcr:
    def __init__(self, words: list[OcrWord] | None = None, fail: bool = False) -> None:
        self.calls: list[int] = []
        self._words = words if words is not None else _sentence_words()
        self._fail = fail

    def recognise(self, png: bytes, dpi: int) -> list[OcrWord]:
        self.calls.append(dpi)
        if self._fail:
            raise RuntimeError("engine broke")
        return self._words


def _sentence_words() -> list[OcrWord]:
    return [OcrWord(text=SENTENCE, x0=40, top=60, x1=560, bottom=80, conf=Decimal("0.95"))]


@pytest.fixture
def scan(tmp_path: Path) -> Path:
    path = tmp_path / "scan.pdf"
    path.write_bytes(_scan_pdf())
    return path


def test_the_image_page_is_routed_to_ocr(scan: Path) -> None:
    assert run_pipeline(scan).routing == {"DIGITAL": 1, "OCR": 1}


def test_without_an_engine_nothing_is_read_from_the_image_page(scan: Path) -> None:
    result = run_pipeline(scan)
    assert result.ocr_pages_read == 0 and result.ocr_pages_unreadable == 0
    assert not [c for c in result.candidates if c.page_index0 == 1 and c.status == "FOUND"]


def test_ocr_text_feeds_the_fact_rules_and_every_such_candidate_is_flagged(
    scan: Path,
) -> None:
    engine = _FakeOcr()
    result = run_pipeline(scan, ocr_factory=lambda: engine)
    assert result.ocr_pages_read == 1 and result.ocr_pages_unreadable == 0
    found = [c for c in result.candidates if c.field_key == "issue.icdr_eligibility_regulation"]
    assert [c.value_text for c in found] == ["Regulation 6(1)"]
    assert found[0].page_index0 == 1 and OCR_FLAG in found[0].flags
    assert all(OCR_FLAG in c.flags for c in result.candidates if c.page_index0 == 1)
    assert all(OCR_FLAG not in c.flags for c in result.candidates if c.page_index0 != 1)


def test_an_engine_that_finds_nothing_leaves_the_page_unreadable(scan: Path) -> None:
    result = run_pipeline(scan, ocr_factory=lambda: _FakeOcr(words=[]))
    assert result.ocr_pages_read == 0 and result.ocr_pages_unreadable == 1


def test_low_confidence_ocr_is_unreadable_not_guessed(scan: Path) -> None:
    weak = [OcrWord(text=SENTENCE, x0=40, top=60, x1=560, bottom=80, conf=Decimal("0.20"))]
    result = run_pipeline(scan, ocr_factory=lambda: _FakeOcr(words=weak))
    assert result.ocr_pages_unreadable == 1
    assert not [c for c in result.candidates if c.field_key == "issue.icdr_eligibility_regulation"]


def test_a_failing_engine_is_a_recorded_crash_and_the_other_stages_still_run(
    scan: Path,
) -> None:
    result = run_pipeline(scan, ocr_factory=lambda: _FakeOcr(fail=True))
    assert [c.stage for c in result.crashes] == ["ocr_p1"]
    assert result.ocr_pages_read == 0 and "facts" in result.seconds


def test_the_engine_is_not_built_when_no_page_needs_ocr(tmp_path: Path) -> None:
    from tests.module.p2_helpers import make_pdf

    path = tmp_path / "digital.pdf"
    path.write_bytes(make_pdf("RED HERRING PROSPECTUS", pages=2))
    built: list[bool] = []

    def factory() -> _FakeOcr:
        built.append(True)
        return _FakeOcr()

    run_pipeline(path, ocr_factory=factory)
    assert built == []


@pytest.mark.parametrize("setting", ["off", "tesseract"])
def test_settings_that_name_no_usable_engine_give_no_factory(setting: str) -> None:
    assert ocr_factory_for(setting) is None


def test_auto_and_rapidocr_give_a_factory_when_the_engine_is_installed() -> None:
    pytest.importorskip("rapidocr_onnxruntime")
    assert ocr_factory_for("auto") is not None
    assert ocr_factory_for("rapidocr") is not None


class _Settings:
    def __init__(self, values: dict[str, object]) -> None:
        self._values = values

    def get(self, key: str) -> object:
        return self._values[key]


def test_the_job_marks_ocr_rows_and_reports_read_unreadable_and_pending(
    scan: Path,
) -> None:
    from app.reading.job import summarise, to_row

    result = run_pipeline(scan, ocr_factory=lambda: _FakeOcr())
    rows = [to_row(c, "deal", "doc") for c in result.candidates]
    readers = {(r.field_key, r.reader) for r in rows if r.pdf_page_index == 2}
    assert ("issue.icdr_eligibility_regulation", "OCR") in readers
    assert all(r.reader == "A" for r in rows if r.pdf_page_index != 2)
    summary = summarise(result)
    assert (summary["ocr_pages_read"], summary["ocr_pages_unreadable"]) == (1, 0)
    assert summary["ocr_pages_pending"] == 0
    assert summarise(run_pipeline(scan))["ocr_pages_pending"] == 1


def test_the_job_takes_engine_and_dpi_from_the_settings() -> None:
    from app.reading.job import ocr_options

    assert ocr_options(_Settings({"OCR_ENGINE": "off", "OCR_DPI": 200})) == (None, 200)
    factory, dpi = ocr_options(_Settings({"OCR_ENGINE": "tesseract", "OCR_DPI": 300}))
    assert factory is None and dpi == 300


def test_the_text_layer_pass_lists_ocr_pages_without_reading_them(scan: Path) -> None:
    from app.reading.pipeline import read_text_layer

    result = read_text_layer(scan)
    assert result.ocr_pages == (1,) and result.ocr_pages_read == 0
    assert all(OCR_FLAG not in c.flags for c in result.candidates)


def test_the_ocr_pass_keeps_only_facts_it_found_on_ocr_pages(scan: Path) -> None:
    from app.reading.pipeline import run_ocr_pass

    ocr = run_ocr_pass(scan, (1,), lambda: _FakeOcr())
    keys = {c.field_key for c in ocr.candidates}
    assert "issue.icdr_eligibility_regulation" in keys and "issuer.registration_number" not in keys
    assert {(c.status, c.page_index0) for c in ocr.candidates} == {("FOUND", 1)}
    assert all(OCR_FLAG in c.flags for c in ocr.candidates)
    assert ocr.pages_read == 1 and ocr.crashes == ()


def test_the_job_stores_text_layer_fields_before_ocr_starts(
    scan: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.models.base import Base
    from app.models.fields import FieldCandidate
    from app.reading import job as job_module
    from sqlalchemy import create_engine, func, select
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(f"sqlite:///{tmp_path / 'job.sqlite'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine)

    def count() -> int:
        with factory() as session:
            return int(session.scalar(select(func.count()).select_from(FieldCandidate)) or 0)

    seen: list[int] = []
    real = run_ocr_pass

    def spy(*args: object, **kwargs: object) -> object:
        seen.append(count())
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(job_module, "run_ocr_pass", spy)
    monkeypatch.setattr(job_module, "ocr_options", lambda _settings: (lambda: _FakeOcr(), 200))
    summary = job_module._run_offer(factory, "deal-1", "doc-1", scan)

    assert seen and seen[0] > 0
    assert count() > seen[0]
    assert summary["ocr_pages_read"] == 1 and summary["ocr_pages_pending"] == 0
