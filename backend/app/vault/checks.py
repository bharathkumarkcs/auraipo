"""Upload safety checks (FR-IN-01, AC-IN-3): name, size, type, content sniffing, ZIP, active PDF."""

from __future__ import annotations

import io
import re
import zipfile

MAX_BYTES_DEFAULT = 200 * 1024 * 1024
ALLOWED = {"pdf", "xlsx", "csv", "docx", "png", "jpg", "jpeg", "html", "htm", "mhtml"}
OOXML = {"xlsx", "docx"}
EICAR = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"
_ACTIVE = re.compile(rb"/(?:JavaScript|JS|Launch)\b")
# A stream body follows its dictionary: `>> stream` ... `endstream`. Bytes inside it are data (often
# compressed), so "/JS" there is chance, not an action. Action dictionaries sit outside streams.
_STREAM_BODY = re.compile(rb">>\s*stream\r?\n.*?endstream", re.DOTALL)
_MAGIC = {"png": b"\x89PNG", "jpg": b"\xff\xd8\xff", "jpeg": b"\xff\xd8\xff"}


PROTECTED_LEVELS = frozenset({"CONFIDENTIAL", "RESTRICTED"})
CLOUD_ONLY_MODE = "cloud"


class UploadRejectedError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


def check_provider_rule(level: str, llm_mode: str) -> None:
    """Refuse a CONFIDENTIAL or RESTRICTED document when the only active provider is cloud.

    `llm_mode` is the AI router mode. In "cloud" mode the only provider is a cloud one; every
    other mode has a local provider or none. The router refuses protected data to a cloud
    provider as well; this check stops such a document at the door.
    """
    if level.upper() in PROTECTED_LEVELS and llm_mode.lower() == CLOUD_ONLY_MODE:
        raise UploadRejectedError(
            "CLOUD_PROVIDER_ONLY",
            "a protected document needs a local provider; only a cloud provider is active",
        )


def check_name(filename: str) -> str:
    """Return the file name when it is a plain name; reject any path trick."""
    if (
        not filename
        or "\x00" in filename
        or "/" in filename
        or "\\" in filename
        or ".." in filename
        or re.match(r"^[A-Za-z]:", filename)
    ):
        raise UploadRejectedError("PATH_TRICK", "file name must be a plain name")
    return filename


def _check_zip(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
    except zipfile.BadZipFile as exc:
        raise UploadRejectedError("CONTENT_MISMATCH", "not a valid OOXML container") from exc
    if any(
        n.startswith(("/", "\\")) or ".." in n.split("/") or ".." in n.split("\\") for n in names
    ):
        raise UploadRejectedError("ZIP_SLIP", "archive entry escapes the folder")
    if "[Content_Types].xml" not in names:
        raise UploadRejectedError("CONTENT_MISMATCH", "not an OOXML container")


def check_upload(data: bytes, filename: str, max_bytes: int = MAX_BYTES_DEFAULT) -> str:
    """Validate an upload; returns the lower-case extension. Raises UploadRejectedError."""
    check_name(filename)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if not data:
        raise UploadRejectedError("EMPTY")
    if len(data) > max_bytes:
        raise UploadRejectedError("TOO_LARGE", f"{len(data)} bytes")
    if ext not in ALLOWED:
        raise UploadRejectedError("TYPE_NOT_ALLOWED", ext or "no extension")
    if EICAR in data:
        raise UploadRejectedError("MALWARE_TEST_STRING")
    if ext == "pdf":
        if not data.startswith(b"%PDF-"):
            raise UploadRejectedError("CONTENT_MISMATCH", "missing %PDF- header")
        if _ACTIVE.search(_STREAM_BODY.sub(b">>", data)):
            raise UploadRejectedError("ACTIVE_CONTENT", "PDF has JavaScript or Launch actions")
    elif ext in OOXML:
        _check_zip(data)
    elif ext in _MAGIC and not data.startswith(_MAGIC[ext]):
        raise UploadRejectedError("CONTENT_MISMATCH", f"not a {ext} image")
    return ext
