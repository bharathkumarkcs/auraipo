"""Item 4: dates that differ between two companion documents become a conflict (SYNTHETIC files).

Through the HTTP routes: two documents print the same field with different dates, and the
reviewer sees one open conflict that lists both candidates and both dates.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.module.p2_helpers import create_deal, headers
from tests.module.test_document_type_dispatch import _candidates, _extract, _pdf

pytestmark = pytest.mark.module


def _conflicts(client: TestClient, deal_id: str) -> list[dict]:  # type: ignore[type-arg]
    response = client.get(f"/api/v1/deals/{deal_id}/conflicts", headers=headers("u-maker"))
    return list(response.json()["result"]["items"])


def _two_documents(client: TestClient, first: list[str], second: list[str]) -> str:
    deal_id = create_deal(client)
    _extract(
        client,
        deal_id,
        _pdf(["EXCHANGE ISSUE INFORMATION", *first]),
        "EXCHANGE_ISSUE_INFO",
        "a.pdf",
    )
    _extract(
        client,
        deal_id,
        _pdf(["PRICE BAND ADVERTISEMENT", *second]),
        "PRICE_BAND_AD",
        "b.pdf",
    )
    return deal_id


def test_different_open_dates_in_two_documents_raise_one_conflict(
    client: TestClient,
) -> None:
    deal_id = _two_documents(
        client,
        [
            "Issue Opening Date: October 15, 2026",
            "Issue Closing Date: October 19, 2026",
        ],
        [
            "Issue Opening Date: October 16, 2026",
            "Issue Closing Date: October 19, 2026",
        ],
    )

    items = _conflicts(client, deal_id)

    assert [(c["field_key"], c["kind"], len(c["candidate_ids"])) for c in items] == [
        ("issue.open_date", "VALUE", 2)
    ]
    candidates = {c["candidate_id"]: c for c in _candidates(client, deal_id, "issue.open_date")}
    assert len(candidates) == 2  # both kept, none chosen
    shown = {candidates[i]["value_text"] for i in items[0]["candidate_ids"]}
    assert shown == {"2026-10-15", "2026-10-16"}


def test_the_same_date_written_two_ways_raises_no_conflict(client: TestClient) -> None:
    deal_id = _two_documents(
        client,
        ["Issue Opening Date: October 15, 2026"],
        ["Issue Opening Date: 15 October 2026"],
    )

    assert _conflicts(client, deal_id) == []


def test_a_date_in_only_one_document_raises_no_conflict(client: TestClient) -> None:
    deal_id = _two_documents(
        client, ["Issue Opening Date: October 15, 2026"], ["Floor Price: Rs. 100"]
    )

    assert _conflicts(client, deal_id) == []


def test_a_second_different_date_field_raises_its_own_conflict(
    client: TestClient,
) -> None:
    deal_id = _two_documents(
        client,
        [
            "Issue Opening Date: October 15, 2026",
            "Issue Closing Date: October 19, 2026",
        ],
        [
            "Issue Opening Date: October 16, 2026",
            "Issue Closing Date: October 20, 2026",
        ],
    )

    assert sorted(c["field_key"] for c in _conflicts(client, deal_id)) == [
        "issue.close_date",
        "issue.open_date",
    ]
