"""The active-content scan ignores binary stream bodies (chance bytes) but not PDF dictionaries."""

from __future__ import annotations

import pytest
from app.vault.checks import UploadRejectedError, check_upload

pytestmark = pytest.mark.unit

HEAD = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"


def _stream(body: bytes) -> bytes:
    return (
        b"2 0 obj\n<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(body)
        + body
        + (b"\nendstream\nendobj\n")
    )


def test_chance_bytes_inside_a_compressed_stream_are_not_active_content() -> None:
    for chance in (b"/JS\xfb", b"/Launch\x00", b"/JavaScript\x9c", b"\xba/JS\x01\x02"):
        data = HEAD + _stream(b"\x78\x9c\xba\xdc" + chance + b"\x7e\xa4") + b"%%EOF\n"
        assert check_upload(data, "a.pdf") == "pdf"


@pytest.mark.parametrize(
    "action",
    [
        b"<< /S /JavaScript /JS (app.alert(1)) >>",
        b"<< /S /Launch /F (cmd.exe) >>",
        b"<< /Type /Action /S /JavaScript /JS 9 0 R >>",
    ],
)
def test_an_action_dictionary_outside_a_stream_is_still_rejected(action: bytes) -> None:
    for data in (
        HEAD + b"3 0 obj\n" + action + b"\nendobj\n" + _stream(b"\x78\x9c\x01") + b"%%EOF\n",
        HEAD + _stream(b"\x78\x9c\x01") + b"3 0 obj\n" + action + b"\nendobj\n%%EOF\n",
    ):
        with pytest.raises(UploadRejectedError) as raised:
            check_upload(data, "a.pdf")
        assert raised.value.code == "ACTIVE_CONTENT"
