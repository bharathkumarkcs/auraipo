"""T4: first end-to-end run on the Tonbo RHP: deal, upload, extraction job, candidates, gold draft.

The PDF is read in place and never copied into the repository (the vault keeps its own blob in the
test's temporary artifact folder). The gold file is an UNVERIFIED DRAFT: matching it is a
regression check, not an accuracy claim. No OCR runs.
"""

from __future__ import annotations

import csv
import datetime as dt
import threading
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app.extract.financials import Candidate, Statement
from app.extract.scoring import GoldRow, gold_period_end, score
from app.main import create_app
from app.reading.job import get_worker
from app.reading.types import PeriodKind
from fastapi.testclient import TestClient

pytestmark = pytest.mark.slow

RHP = (
    Path(__file__).resolve().parents[3] / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
)
GOLD = Path(__file__).resolve().parents[3] / "eval" / "gold" / "tonbo_rhp_gold_draft.csv"
GOLD_PAGES = (91, 92, 93, 94)  # 0-based
GOLD_PREFIXES = ("fin.", "bs.", "cf.")
EXPECTED_GOLD_VALUES = 176
TIME_LIMIT_SECONDS = 240
POLL_SECONDS = 1.0
USER = {"X-Acting-User": "u-maker"}


def _gold() -> list[GoldRow]:
    rows: list[GoldRow] = []
    with GOLD.open(encoding="utf-8-sig", newline="") as handle:
        for r in csv.DictReader(handle):
            end = gold_period_end(r["period"])
            page = int(r["pdf_page_index0"])
            if r["key"].startswith(GOLD_PREFIXES) and end and page in GOLD_PAGES:
                rows.append(GoldRow(r["key"], r["value"], end, page))
    return rows


def _scored_candidate(item: dict[str, Any]) -> Candidate:
    period_end = item["period_end"]
    return Candidate(
        key=item["field_key"],
        label="",
        value=(Decimal(item["value_decimal"]) if item["value_decimal"] is not None else None),
        is_nil=item["value_text"] == "NIL",
        period_end=None if period_end is None else dt.date.fromisoformat(period_end),
        period_kind=PeriodKind.UNKNOWN,
        page_index=item["page_index0"],
        row_top=Decimal(0),
        unit_scale=None,
        scope=item["scope"],
        statement=Statement.UNKNOWN,
        raw="",
    )


def _all_candidates(client: TestClient, deal_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    while True:
        page = client.get(
            f"/api/v1/deals/{deal_id}/candidates?limit=500&offset={len(items)}",
            headers=USER,
        ).json()["result"]
        items += page["items"]
        if len(items) >= page["total"] or not page["items"]:
            return items


@pytest.mark.skipif(not RHP.is_file(), reason="Tonbo RHP sample is not on this machine")
def test_tonbo_rhp_upload_extract_and_compare_with_the_draft_gold(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'e2e.sqlite'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    app = create_app(init_on_create=True)
    app.state.extract_autorun = False  # the test runs the worker itself and waits with a limit
    client = TestClient(app)
    timings: dict[str, float] = {}

    started = time.perf_counter()
    deal = client.post(
        "/api/v1/deals",
        json={"name": "Tonbo e2e", "issuer": "Tonbo Imaging", "board": "MAINBOARD"},
        headers=USER,
    )
    assert deal.status_code == 201
    deal_id = deal.json()["result"]["deal_id"]

    t0 = time.perf_counter()
    up = client.post(
        f"/api/v1/deals/{deal_id}/documents",
        files={"file": (RHP.name, RHP.read_bytes(), "application/pdf")},
        data={"confidentiality": "PUBLIC"},
        headers=USER,
    )
    timings["upload_s"] = round(time.perf_counter() - t0, 1)
    assert up.status_code == 201, up.text
    doc = up.json()["result"]
    assert doc["doc_type"] == "RHP" and doc["tier"] == 1 and doc["page_count"] > 100

    t0 = time.perf_counter()
    start = client.post(f"/api/v1/documents/{doc['doc_id']}/extract", headers=USER)
    assert start.status_code == 202
    runner = threading.Thread(target=get_worker(app).run_once, daemon=True)
    runner.start()
    status: dict[str, Any] = {}
    while time.perf_counter() - t0 < TIME_LIMIT_SECONDS:
        status = client.get(f"/api/v1/documents/{doc['doc_id']}/extraction", headers=USER).json()[
            "result"
        ]
        if status["status"] in ("DONE", "FAILED"):
            break
        time.sleep(POLL_SECONDS)
    timings["extract_s"] = round(time.perf_counter() - t0, 1)
    runner.join(timeout=5)
    assert status.get("status") == "DONE", status
    summary = status["summary"]
    assert summary["crashes"] == []

    items = _all_candidates(client, deal_id)
    timings["total_s"] = round(time.perf_counter() - started, 1)
    assert len(items) == summary["candidates"] > 0

    # Every candidate carries page evidence; table values carry a box.
    assert all(i["pdf_page_index"] and i["page_index0"] == i["pdf_page_index"] - 1 for i in items)
    financial = [i for i in items if i["field_key"].startswith(GOLD_PREFIXES)]
    assert financial and all(i["bbox"] is not None for i in financial)

    # The fin./bs./cf. values on pages 91-94 equal the gold draft (176 values).
    gold = _gold()
    assert len(gold) == EXPECTED_GOLD_VALUES
    scored = score(gold, [_scored_candidate(i) for i in financial])
    assert (scored.hits, scored.total) == (
        EXPECTED_GOLD_VALUES,
        EXPECTED_GOLD_VALUES,
    ), [(m.key, str(m.period_end), m.gold, m.got) for m in scored.misses[:10]]

    # Every blank placeholder is NOT_DISCLOSED, never a value. A scalar fact (key without a [name]
    # row tag) whose matched text holds [●] must be NOT_DISCLOSED. Per-holder rows are exempt: their
    # excerpt spans neighbouring columns, and their value is a real number from another column.
    blanks = [i for i in items if "[●]" in (i["excerpt"] or "") and "[" not in i["field_key"]]
    assert len(blanks) >= 4, "the Tonbo RHP prints several blanks: the check must see them"
    assert all(i["status"] == "NOT_DISCLOSED" and i["value"] is None for i in blanks)
    # No value holds a blank. `objects.purpose` is exempt by decision: it keeps the printed
    # sentence, which can print "[●]" inside the prose; nothing may read a number from it.
    holding_blank = [i for i in items if "●" in str(i["value"] or "")]
    assert {i["field_key"] for i in holding_blank} <= {"objects.purpose"}
    assert all(i["excerpt"] for i in items if i["status"] == "NOT_DISCLOSED")

    with capsys.disabled():
        print(
            f"\nTONBO e2e timings {timings} pages={summary['pdf_pages']} "
            f"routing={summary['routing']} candidates={len(items)} "
            f"gold={scored.hits}/{scored.total} blanks={len(blanks)} stages={summary['seconds']}"
        )
