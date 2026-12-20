"""GET narrative blocks: roles, deal scope, topic filter, read-only, error envelope."""

from __future__ import annotations

import pytest

pytest.importorskip("app.db")  # needs the platform modules of the integration branch

from app.rag.narrative import Citation, NarrativeBlock, Sentence  # noqa: E402
from app.rag.narrative_store import NarrativeStore  # noqa: E402
from tests.module.p2_helpers import create_deal, error_code, headers  # noqa: E402


def block(deal_id: str, topic: str = "risk") -> NarrativeBlock:
    sentence = Sentence(text="One customer gives 41% of revenue.", quote="41% of our revenue",
                        page_index=12, category="concentration")  # fmt: skip
    return NarrativeBlock(
        block_id="b1", deal_id=deal_id, topic=topic, sentences=(sentence,),
        citations=(Citation(page_index=12, quote="41% of our revenue"),),
    )  # fmt: skip


@pytest.fixture
def seeded(app, client):  # type: ignore[no-untyped-def]
    deal = create_deal(client)
    store = NarrativeStore()
    store.put(block(deal, "risk"))
    store.put(block(deal, "litigation"))
    app.state.narrative_store = store
    return deal


@pytest.mark.module
@pytest.mark.parametrize("user", ["u-maker", "u-auditor", "u-reviewer"])
def test_human_roles_can_read_blocks_with_citations(client, seeded, user):  # type: ignore[no-untyped-def]
    response = client.get(f"/api/v1/deals/{seeded}/narrative", headers=headers(user))
    assert response.status_code == 200, response.text
    body = response.json()
    assert [b["topic"] for b in body["result"]["blocks"]] == ["litigation", "risk"]
    assert body["evidence"][0]["quote"] == "41% of our revenue"
    assert body["result"]["blocks"][0]["actor"] == "AI"


@pytest.mark.module
def test_ai_actor_passes_the_role_check_but_stays_deal_scoped(client, seeded):  # type: ignore[no-untyped-def]
    response = client.get(f"/api/v1/deals/{seeded}/narrative", headers=headers("u-ai"))
    # allowed to read (not ROLE_FORBIDDEN) but not an oversight role: another maker's deal is hidden
    assert response.status_code == 404 and error_code(response) == "NOT_FOUND"


@pytest.mark.module
def test_topic_filter_and_unknown_topic(client, seeded):  # type: ignore[no-untyped-def]
    ok = client.get(f"/api/v1/deals/{seeded}/narrative?topic=risk", headers=headers("u-maker"))
    assert [b["topic"] for b in ok.json()["result"]["blocks"]] == ["risk"]
    bad = client.get(f"/api/v1/deals/{seeded}/narrative?topic=advice", headers=headers("u-maker"))
    assert bad.status_code == 422 or error_code(bad) == "VALIDATION_ERROR"


@pytest.mark.module
def test_no_user_and_unknown_user_are_refused_with_the_envelope(client, seeded):  # type: ignore[no-untyped-def]
    for hdrs in ({}, headers("nobody")):
        response = client.get(f"/api/v1/deals/{seeded}/narrative", headers=hdrs)
        assert response.status_code == 403
        assert error_code(response) == "ROLE_FORBIDDEN"


@pytest.mark.module
def test_another_makers_deal_is_not_found(client, seeded):  # type: ignore[no-untyped-def]
    other = create_deal(client, user="u-dual", name="Other maker deal")
    client.app.state.narrative_store.put(block(other))
    response = client.get(f"/api/v1/deals/{other}/narrative", headers=headers("u-maker"))
    assert response.status_code == 404
    assert error_code(response) == "NOT_FOUND"


@pytest.mark.module
def test_route_is_read_only(client, seeded):  # type: ignore[no-untyped-def]
    for method in ("post", "put", "patch", "delete"):
        response = getattr(client, method)(
            f"/api/v1/deals/{seeded}/narrative", headers=headers("u-maker")
        )
        assert response.status_code == 405


@pytest.mark.module
def test_bad_deal_id_is_rejected(client):  # type: ignore[no-untyped-def]
    response = client.get("/api/v1/deals/..%2Fx/narrative", headers=headers("u-maker"))
    assert response.status_code in {404, 422}
