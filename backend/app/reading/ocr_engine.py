"""Choose the OCR engine from the OCR_ENGINE setting. The engine is built only when a page needs it.

`auto` and `rapidocr` use RapidOCR when it is installed. `tesseract` has no binding in this build,
and `off` turns OCR off: both give no factory, so OCR pages stay pending and go to review.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Callable

from app.reading.ocr import OcrEngine, RapidOcrEngine

OcrFactory = Callable[[], OcrEngine]
_RAPID = ("auto", "rapidocr")


def ocr_factory_for(setting: str) -> OcrFactory | None:
    if setting.strip().lower() not in _RAPID:
        return None
    if importlib.util.find_spec("rapidocr_onnxruntime") is None:
        return None
    return RapidOcrEngine
