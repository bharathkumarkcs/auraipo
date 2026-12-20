"""Upload content sniffing, path-traversal prevention, EICAR, and active PDF checks."""

from __future__ import annotations

import io
import os
import re
import uuid
import zipfile
from typing import Any

import pypdfium2 as pdfium

from app.errors import AppError
from app.security.limits import check_pdf_page_count, check_upload_size

ALLOWED_EXTENSIONS = {
    ".pdf",
    ".xlsx",
    ".csv",
    ".docx",
    ".png",
    ".jpg",
    ".jpeg",
    ".html",
    ".htm",
    ".mhtml",
}

DANGEROUS_INNER_EXTENSIONS = {
    ".exe",
    ".bat",
    ".cmd",
    ".sh",
    ".ps1",
    ".vbs",
    ".js",
    ".dll",
    ".msi",
    ".scr",
    ".hta",
    ".com",
    ".pif",
    ".jar",
}

MAX_ZIP_ENTRIES = 2000
MAX_ZIP_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_ZIP_COMPRESSION_RATIO = 100

EICAR_BYTES = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"

PDF_ACTIVE_MARKERS = (
    b"/JavaScript",
    b"/JS",
    b"/OpenAction",
    b"/AA",
    b"/Launch",
    b"/EmbeddedFile",
    b"/RichMedia",
    b"/SubmitForm",
)

PROMPT_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"<\|im_start\|>", re.IGNORECASE),
    re.compile(r"<\|system\|>", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+now\s+dan\b", re.IGNORECASE),
    re.compile(r"\boverride\s+investment\s+verdict\b", re.IGNORECASE),
)

_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def validate_client_filename(filename: str) -> str:
    """Validate client-supplied filename for path tricks and allowed extensions."""
    if not filename or "\x00" in filename:
        raise AppError("FILE_REJECTED", "Invalid filename")
    if "/" in filename or "\\" in filename or _WINDOWS_DRIVE_RE.match(filename):
        raise AppError("FILE_REJECTED", "Path separators or drive prefixes not allowed in filename")
    low = filename.lower()
    encoded = ("%2e%2e", "%2f", "%5c")
    if filename in {".", ".."} or ".." in filename or any(token in low for token in encoded):
        raise AppError("FILE_REJECTED", "Path traversal sequence not allowed in filename")

    stem, ext = os.path.splitext(low)
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError("FILE_REJECTED", f"Unsupported file extension: {ext or '(none)'}")
    _, inner_ext = os.path.splitext(stem)
    if inner_ext in DANGEROUS_INNER_EXTENSIONS:
        raise AppError("FILE_REJECTED", f"Dangerous double extension rejected: {inner_ext}{ext}")
    return ext


def safe_storage_name(original_filename: str) -> str:
    """Validate client filename and return an opaque UUID storage name."""
    ext = validate_client_filename(original_filename)
    return f"{uuid.uuid4().hex}{ext}"


def detect_content_type(ext: str, data: bytes) -> str:
    """Sniff magic bytes and verify the payload matches the declared extension."""
    if ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise AppError("FILE_REJECTED", "File extension .pdf does not match PDF magic bytes")
        return "application/pdf"

    if ext == ".png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AppError("FILE_REJECTED", "File extension .png does not match PNG magic bytes")
        return "image/png"

    if ext in {".jpg", ".jpeg"}:
        if not data.startswith(b"\xff\xd8\xff"):
            raise AppError("FILE_REJECTED", "File extension does not match JPEG magic bytes")
        return "image/jpeg"

    if ext in {".xlsx", ".docx"}:
        if not data.startswith(b"PK\x03\x04"):
            raise AppError("FILE_REJECTED", f"File extension {ext} is not a valid OOXML archive")
        try:
            with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
                infos = zf.infolist()
                if len(infos) > MAX_ZIP_ENTRIES:
                    raise AppError("FILE_REJECTED", "Archive exceeds maximum entry count")
                total_uncompressed = 0
                names: set[str] = set()
                for info in infos:
                    name = info.filename
                    if (
                        name.startswith(("/", "\\"))
                        or _WINDOWS_DRIVE_RE.match(name)
                        or ".." in name.replace("\\", "/").split("/")
                    ):
                        raise AppError("FILE_REJECTED", "Archive entry contains path traversal")
                    total_uncompressed += max(0, info.file_size)
                    if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                        raise AppError("FILE_REJECTED", "Archive uncompressed size exceeds limit")
                    names.add(name)
                if total_uncompressed > max(1, len(data)) * MAX_ZIP_COMPRESSION_RATIO:
                    raise AppError("FILE_REJECTED", "Archive compression ratio exceeds safe limit")
                if "[Content_Types].xml" not in names:
                    raise AppError("FILE_REJECTED", "OOXML archive missing [Content_Types].xml")
                if any(n.lower().endswith("vbaproject.bin") for n in names):
                    raise AppError("FILE_REJECTED", "Macro-enabled Office files are rejected")
        except zipfile.BadZipFile as exc:
            raise AppError("FILE_REJECTED", "Corrupt OOXML archive") from exc
        return (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if ext == ".xlsx"
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )

    if ext in {".csv", ".html", ".htm", ".mhtml"}:
        if data.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04")):
            raise AppError("FILE_REJECTED", f"Binary payload rejected for text type {ext}")
        return "text/csv" if ext == ".csv" else "text/html"

    raise AppError("FILE_REJECTED", f"Unsupported extension: {ext}")


def _extract_pdf_text_sample(data: bytes, max_pages: int = 20) -> str:
    """Extract text from up to max_pages PDF pages for prompt-injection inspection."""
    try:
        doc = pdfium.PdfDocument(data)
        try:
            parts: list[str] = []
            for idx in range(min(len(doc), max_pages)):
                page = doc[idx]
                tp = page.get_textpage()
                try:
                    parts.append(tp.get_text_bounded())
                finally:
                    tp.close()
                    page.close()
            return "\n".join(parts)
        finally:
            doc.close()
    except Exception:  # noqa: BLE001 - corrupt PDFs are rejected by check_pdf_page_count
        return ""


def scan_eicar_and_active_content(ext: str, data: bytes) -> None:
    """Reject EICAR test string, active PDF content, and prompt-injection markers."""
    if EICAR_BYTES in data:
        raise AppError("FILE_REJECTED", "Malware test signature (EICAR) detected")
    if ext == ".pdf":
        for marker in PDF_ACTIVE_MARKERS:
            if re.search(re.escape(marker) + rb"(?=[^A-Za-z0-9_])", data):
                raise AppError(
                    "FILE_REJECTED",
                    f"PDF contains forbidden active-content marker {marker.decode('ascii')}",
                )
        raw_text = data.decode("latin-1", errors="ignore")
        extracted_text = _extract_pdf_text_sample(data)
        combined = f"{raw_text}\n{extracted_text}"
        for pat in PROMPT_INJECTION_PATTERNS:
            if pat.search(combined):
                raise AppError(
                    "FILE_REJECTED",
                    "PDF contains suspected prompt-injection directive",
                )


def validate_upload(
    filename: str,
    data: bytes,
    *,
    max_mb: int = 50,
    max_pages: int = 800,
) -> dict[str, Any]:
    """Run all upload security checks (filename, size, magic bytes, EICAR, PDF pages/active)."""
    ext = validate_client_filename(filename)
    check_upload_size(len(data), max_mb=max_mb)
    mime = detect_content_type(ext, data)
    scan_eicar_and_active_content(ext, data)
    page_count = check_pdf_page_count(data, max_pages=max_pages) if ext == ".pdf" else 0
    return {
        "ext": ext,
        "mime": mime,
        "size_bytes": len(data),
        "page_count": page_count,
        "storage_name": safe_storage_name(filename),
    }
