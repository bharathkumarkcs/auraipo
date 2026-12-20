"""Robustness run: upload and extract one PDF through the HTTP routes. COUNTS ONLY, no scoring.

Prints and writes: HTTP statuses, pages, routing counts, statement pages found, candidate counts by
kind and status, stage crashes (stage and error class), seconds per stage, total seconds and the
peak working set of this process. No document text, no field values, no gold file is read.
Run one file per process (so the peak is per file):
  python eval/reading/robustness_run.py <pdf> <out.json>   (env TEMP/TMP on D:)
"""

from __future__ import annotations

import ctypes
import json
import os
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

TIME_LIMIT_SECONDS = 290
USER = {"X-Acting-User": "u-maker"}


class _Counters(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
    ]  # fmt: skip


def peak_mb() -> float | None:
    if os.name != "nt":
        return None
    counters = _Counters()
    counters.cb = ctypes.sizeof(_Counters)
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    ok = ctypes.windll.psapi.GetProcessMemoryInfo(
        ctypes.c_void_p(handle), ctypes.byref(counters), counters.cb
    )
    return round(counters.PeakWorkingSetSize / 1048576, 1) if ok else None


def run(pdf: Path) -> dict[str, object]:
    work = Path(tempfile.mkdtemp(prefix="robust-"))
    os.environ["DATABASE_URL"] = f"sqlite:///{work / 'r.sqlite'}"
    os.environ["ARTIFACT_DIR"] = str(work / "artifacts")
    from app.main import create_app
    from app.reading.job import get_worker
    from fastapi.testclient import TestClient

    out: dict[str, object] = {"file": pdf.name, "size_mb": round(pdf.stat().st_size / 1048576, 1)}
    app = create_app(init_on_create=True)
    app.state.extract_autorun = False
    client = TestClient(app, raise_server_exceptions=False)
    started = time.perf_counter()
    deal = client.post(
        "/api/v1/deals",
        json={"name": "robustness", "issuer": "SYNTHETIC LTD", "board": "MAINBOARD"},
        headers=USER,
    )
    deal_id = deal.json()["result"]["deal_id"]
    up = client.post(
        f"/api/v1/deals/{deal_id}/documents",
        files={"file": (pdf.name, pdf.read_bytes(), "application/pdf")},
        data={"confidentiality": "PUBLIC"},
        headers=USER,
    )
    out["http_upload"] = up.status_code
    if up.status_code not in (200, 201):
        out["upload_error"] = up.json().get("exceptions")
        return out
    doc = up.json()["result"]
    out["doc_type"], out["pdf_pages"] = doc["doc_type"], doc["page_count"]
    started_job = client.post(f"/api/v1/documents/{doc['doc_id']}/extract", headers=USER)
    out["http_start"] = started_job.status_code
    runner = threading.Thread(target=get_worker(app).run_once, daemon=True)
    t0 = time.perf_counter()
    runner.start()
    status: dict[str, object] = {}
    while time.perf_counter() - t0 < TIME_LIMIT_SECONDS:
        status = client.get(f"/api/v1/documents/{doc['doc_id']}/extraction", headers=USER).json()[
            "result"
        ]
        if status["status"] in ("DONE", "FAILED"):
            break
        time.sleep(1.0)
    out["job_status"] = status.get("status")
    out["job_error"] = status.get("error_message")
    out["extract_seconds"] = round(time.perf_counter() - t0, 1)
    summary = status.get("summary") or {}
    if isinstance(summary, dict):
        out["summary"] = {k: v for k, v in summary.items()}
    page = client.get(f"/api/v1/deals/{deal_id}/candidates?limit=1", headers=USER)
    out["http_candidates"] = page.status_code
    if page.status_code == 200:
        out["candidates_total"] = page.json()["result"]["total"]
        for st in ("PENDING", "NOT_DISCLOSED"):
            n = client.get(f"/api/v1/deals/{deal_id}/candidates?limit=1&status={st}", headers=USER)
            out[f"candidates_{st.lower()}"] = n.json()["result"]["total"]
    out["total_seconds"] = round(time.perf_counter() - started, 1)
    out["peak_working_set_mb"] = peak_mb()
    return out


if __name__ == "__main__":
    result = run(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
    print(json.dumps(result, default=str))
