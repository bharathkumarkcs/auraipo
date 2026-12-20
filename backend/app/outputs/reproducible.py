"""Byte-reproducible Office files: the same build state gives the same SHA-256 (R9).

openpyxl and python-docx stamp the save time into the ZIP entries and into
``docProps/core.xml``. Both are replaced by a fixed value here. The real build time
is kept in the ``output_builds`` row and in the ``OUTPUT_BUILT`` audit event.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

FIXED_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
FIXED_CORE_TIME = b"1980-01-01T00:00:00Z"
_CORE_PART = "docProps/core.xml"
_CORE_TIME = re.compile(
    rb"(<dcterms:(?:created|modified)\b[^>]*>)[^<]*(</dcterms:(?:created|modified)>)"
)


def _fixed_core(payload: bytes) -> bytes:
    return _CORE_TIME.sub(lambda match: match.group(1) + FIXED_CORE_TIME + match.group(2), payload)


def normalise_ooxml(path: Path) -> None:
    """Rewrite an .xlsx or .docx in place with fixed timestamps; entry order is kept."""
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=path.suffix, delete=False) as handle:
        temp_path = Path(handle.name)
    try:
        with ZipFile(path, "r") as source, ZipFile(temp_path, "w") as output:
            for info in source.infolist():
                payload = source.read(info.filename)
                if info.filename == _CORE_PART:
                    payload = _fixed_core(payload)
                entry = ZipInfo(info.filename, date_time=FIXED_ZIP_TIME)
                entry.compress_type = ZIP_DEFLATED
                entry.external_attr = info.external_attr
                output.writestr(entry, payload)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)
