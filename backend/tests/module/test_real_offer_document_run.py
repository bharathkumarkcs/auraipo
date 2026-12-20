"""Task 1.5: one public offer document through the HTTP routes (skipped when it is absent).

Upload, extraction, candidate listing, conflicts and the mandatory-field warnings, all through
the routes. The offer document is a public file fetched by `tools/fetch_samples.py`; it is never
committed. The counts asserted here are loose floors, not accuracy claims.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from app.extract.bank_fields import load_bank_field_map, load_key_aliases, resolve_keys
from fastapi.testclient import TestClient
from tests.module.p2_helpers import create_deal, headers

pytestmark = pytest.mark.module

SAMPLE = Path(__file__).resolve().parents[3] / "samples/tonbo_imaging/Tonbo_RHP_2026-10_BSE.pdf"
PAGE = 500
MIN_CRITICAL_FOUND = 10


def _all_candidates(client: TestClient, deal_id: str) -> list[dict]:  # type: ignore[type-arg]
    items: list[dict] = []  # type: ignore[type-arg]
    while True:
        result = client.get(
            f"/api/v1/deals/{deal_id}/candidates",
            params={"limit": PAGE, "offset": len(items)},
            headers=headers("u-maker"),
        ).json()["result"]
        items.extend(result["items"])
        if len(items) >= result["total"]:
            return items


@pytest.mark.skipif(not SAMPLE.is_file(), reason="run tools/fetch_samples.py to fetch the sample")
def test_a_public_offer_document_goes_from_upload_to_candidates_and_warnings(
    client: TestClient,
) -> None:
    deal_id = create_deal(client)
    with SAMPLE.open("rb") as handle:
        uploaded = client.post(
            f"/api/v1/deals/{deal_id}/documents",
            files={"file": (SAMPLE.name, handle, "application/pdf")},
            data={"doc_type": "RHP", "confidentiality": "PUBLIC"},
            headers=headers("u-maker"),
        )
    assert uploaded.status_code == 201, uploaded.text
    doc_id = uploaded.json()["result"]["doc_id"]
    started = client.post(f"/api/v1/documents/{doc_id}/extract", headers=headers("u-maker"))
    assert started.status_code == 202, started.text

    status = client.get(f"/api/v1/documents/{doc_id}/extraction", headers=headers("u-maker"))
    result = status.json()["result"]
    assert result["status"] == "DONE" and result["summary"]["status"] == "COMPLETED"
    assert result["summary"]["crashes"] == []

    candidates = _all_candidates(client, deal_id)
    assert len(candidates) >= 400
    assert all(c["pdf_page_index"] is not None and c["excerpt"] for c in candidates)

    critical = {
        key
        for entry in load_bank_field_map()
        if entry.severity == "CRITICAL"
        for key in entry.dictionary_keys
    }
    found = (
        resolve_keys(
            [c["field_key"] for c in candidates if c["status"] == "PENDING"],
            load_key_aliases(),
        )
        & critical
    )
    missing = {w["field_key"] for w in result["mandatory_warnings"]}
    assert not found & missing  # a found key is never also warned as missing
    flagged = {
        c["field_key"].split("[", 1)[0] for c in candidates if c["status"] == "NOT_DISCLOSED"
    } & critical
    print(
        f"MANDATORY critical={len(critical)} found={len(found)} missing={len(missing)} "
        f"flagged={len(flagged)}",
        sorted(missing),
        sorted(flagged),
    )
    # An offer document alone cannot hold every critical field: the anchor and exchange fields
    # come from the companion documents. The floor is below the measured count, not a target.
    assert len(found) >= MIN_CRITICAL_FOUND
