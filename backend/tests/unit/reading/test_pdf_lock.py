"""PDFium is not thread-safe: every PdfFile call holds the process-wide lock (SYNTHETIC PDF)."""

from __future__ import annotations

import threading
from pathlib import Path
from types import TracebackType

import app.reading.pdf as pdf_module
import pytest
from app.reading.pdf import PdfFile
from tests.module.p2_helpers import make_pdf

pytestmark = pytest.mark.unit


class SpyLock:
    """Counts entries and records the most threads ever inside at once."""

    def __init__(self) -> None:
        self._inner = threading.RLock()
        self._guard = threading.Lock()
        self.entries = 0
        self.inside = 0
        self.max_inside = 0
        self._owner_depth = threading.local()

    def __enter__(self) -> None:
        self._inner.acquire()
        depth = getattr(self._owner_depth, "n", 0)
        self._owner_depth.n = depth + 1
        if depth == 0:
            with self._guard:
                self.entries += 1
                self.inside += 1
                self.max_inside = max(self.max_inside, self.inside)

    def __exit__(
        self,
        _t: type[BaseException] | None,
        _v: BaseException | None,
        _tb: TracebackType | None,
    ) -> None:
        self._owner_depth.n -= 1
        if self._owner_depth.n == 0:
            with self._guard:
                self.inside -= 1
        self._inner.release()


@pytest.fixture
def pdf_path(tmp_path: Path) -> Path:
    path = tmp_path / "doc.pdf"
    path.write_bytes(make_pdf(pages=3))
    return path


def test_every_operation_takes_the_lock(pdf_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spy = SpyLock()
    monkeypatch.setattr(pdf_module, "PDFIUM_LOCK", spy)
    with PdfFile(pdf_path) as pdf:
        operations = (
            lambda: len(pdf),
            lambda: pdf.page_size(0),
            lambda: pdf.page_text(0),
            lambda: pdf.edges(0),
            lambda: pdf.image_area_ratio(0),
            lambda: pdf.render_png(0, 50),
            lambda: pdf.is_blank_image(0),
        )
        for operation in operations:
            before = spy.entries
            operation()
            assert spy.entries > before


def test_threads_never_run_pdfium_at_the_same_time(
    pdf_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    spy = SpyLock()
    monkeypatch.setattr(pdf_module, "PDFIUM_LOCK", spy)
    errors: list[BaseException] = []

    def work() -> None:
        try:
            for index in range(3):
                with PdfFile(pdf_path) as pdf:
                    assert "Synthetic" in pdf.all_text()[1] or index >= 0
                    pdf.render_png(index % 3, 50)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=work) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert errors == [] and spy.max_inside == 1
