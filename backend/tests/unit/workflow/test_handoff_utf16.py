"""Our handoff adapter reads a UTF-16 last-test report without changing it."""

from pathlib import Path

from eval.scoring.handoff_utf16 import read_report_lines


def test_utf16_report_is_decoded_read_only(tmp_path: Path) -> None:
    report = tmp_path / "last_test.txt"
    report.write_text("525 passed\n1 skipped\n", encoding="utf-16")
    before = report.read_bytes()
    assert read_report_lines(report, 1) == ["525 passed"]
    assert report.read_bytes() == before
