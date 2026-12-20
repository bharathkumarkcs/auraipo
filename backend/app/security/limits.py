"""Upload byte-size and PDF page-count guards (Spec FR-IN-01, 11.8)."""

from __future__ import annotations

import pypdfium2 as pdfium

from app.errors import AppError


def check_upload_size(size_bytes: int, *, max_mb: int = 50) -> None:
    """Reject empty or oversized uploads."""
    if size_bytes <= 0:
        raise AppError("FILE_REJECTED", "Uploaded file is empty")
    max_bytes = max_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise AppError(
            "FILE_REJECTED",
            f"Uploaded file size {size_bytes} bytes exceeds limit of {max_mb} MB",
        )


def check_pdf_page_count(data: bytes, *, max_pages: int = 800) -> int:
    """Count PDF pages using pypdfium2 and reject corrupt or oversized PDFs."""
    try:
        doc = pdfium.PdfDocument(data)
        try:
            page_count = len(doc)
        finally:
            doc.close()
    except Exception as exc:  # noqa: BLE001
        raise AppError("FILE_REJECTED", "Invalid or unreadable PDF") from exc

    if page_count <= 0 or page_count > max_pages:
        raise AppError(
            "FILE_REJECTED",
            f"PDF page count {page_count} outside allowed range 1..{max_pages}",
        )
    return page_count
