"""Eval-only disk cache of raw page reads (page text, positioned words, image ratios).

Rule code changes never change what the PDF libraries return, so a scoring run can reuse the raw
reads of an earlier run and rerun only the rules. Not used by the application. Keyed by the PDF's
SHA-256 and the call; stored with pickle under a folder the caller names (scratch space only).
"""

from __future__ import annotations

import functools
import hashlib
import pickle
from collections.abc import Callable
from pathlib import Path
from typing import Any

_HASHES: dict[str, str] = {}


def _sha(path: str) -> str:
    if path not in _HASHES:
        _HASHES[path] = hashlib.sha256(Path(path).read_bytes()).hexdigest()[:24]
    return _HASHES[path]


def _wrap(folder: Path, name: str, fn: Callable[..., Any], path_of: Callable[[Any], str]) -> Callable[..., Any]:
    @functools.wraps(fn)
    def cached(self: Any, *args: Any) -> Any:
        key = folder / _sha(path_of(self)) / f"{name}_{'_'.join(map(str, args)) or 'all'}.pkl"
        if key.exists():
            return pickle.loads(key.read_bytes())
        value = fn(self, *args)
        key.parent.mkdir(parents=True, exist_ok=True)
        key.write_bytes(pickle.dumps(value))
        return value

    return cached


def install(folder: Path) -> None:
    """Patch PdfFile and PlumberWords read methods with the disk cache (this process only)."""
    from app.reading.pdf import PdfFile
    from app.reading.plumber_words import PlumberWords

    def pdf_path(obj: Any) -> str:
        return str(obj._aura_path)

    init_pdf = PdfFile.__init__

    def pdf_init(self: Any, path: Path) -> None:
        self._aura_path = path
        init_pdf(self, path)

    PdfFile.__init__ = pdf_init  # type: ignore[method-assign]
    init_words = PlumberWords.__init__

    def words_init(self: Any, path: Path) -> None:
        self._aura_path = path
        init_words(self, path)

    PlumberWords.__init__ = words_init  # type: ignore[method-assign]
    for name in ("all_text", "image_area_ratio", "is_blank_image"):
        setattr(PdfFile, name, _wrap(folder, f"pdf_{name}", getattr(PdfFile, name), pdf_path))
    for name in ("words", "page_size"):
        setattr(PlumberWords, name, _wrap(folder, f"pw_{name}", getattr(PlumberWords, name), pdf_path))
