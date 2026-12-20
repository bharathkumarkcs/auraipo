"""Exception queue and human resolution contracts."""

from app.main import create_app
from app.models.deals import Deal
from app.models.policy import ExceptionRecord
from fastapi.testclient import TestClient


def test_exception_list_and_resolution() -> None:
    app = create_app()
    with TestClient(app) as client:
        with app.state.session_factory() as db:
            db.add(
                Deal(
                    id="synthetic-exceptions",
                    name="SYNTHETIC",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                )
            )
            db.flush()
            db.add(
                ExceptionRecord(
                    id="synthetic-exception",
                    deal_id="synthetic-exceptions",
                    category="MISSING_DOC",
                    ref_type="document",
                    ref_id="synthetic-doc",
                )
            )
            db.commit()
        queue = "/api/v1/deals/synthetic-exceptions/exceptions"
        resolution = "/api/v1/exceptions/synthetic-exception/resolution"
        maker = {"X-Acting-User": "u-maker", "Idempotency-Key": "synthetic-resolution"}
        ai = {"X-Acting-User": "u-ai"}
        reviewer = {"X-Acting-User": "u-reviewer"}
        payload = {"resolution": "RESOLVED", "reason": "Verified the required document"}
        response = client.get(queue, headers=maker)
        assert response.json()["result"]["items"][0]["category"] == "MISSING_DOC"
        assert client.get(queue, headers=ai).status_code == 403
        assert client.get(queue, headers=maker, params={"limit": 0}).status_code == 422
        assert client.post(resolution, headers=ai, json=payload).status_code == 403
        assert client.post(resolution, headers=reviewer, json=payload).status_code == 403
        assert (
            client.post(
                resolution,
                headers={"X-Acting-User": "u-maker"},
                json={"resolution": "RESOLVED", "reason": "short"},
            ).status_code
            == 422
        )
        closed = client.post(resolution, headers=maker, json=payload)
        assert closed.status_code == 200, closed.text
        assert closed.json()["result"]["status"] == "RESOLVED"
        assert client.post(resolution, headers=maker, json=payload).json() == closed.json()
        audit = client.get(queue.replace("/exceptions", "/audit/verify"), headers=maker)
        assert audit.json()["result"]["valid"]
        assert audit.json()["result"]["count"] == 1
