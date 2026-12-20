from datetime import UTC, datetime
from pathlib import Path

from app.main import create_app
from app.models.deals import Deal
from fastapi.testclient import TestClient


def test_snapshot_routes_store_list_and_flag_missing_capture(tmp_path: Path) -> None:
    app = create_app(database_url=f"sqlite:///{tmp_path / 'snapshot.sqlite'}", init_on_create=True)
    with TestClient(app) as client:
        with app.state.session_factory() as db:
            db.add(
                Deal(
                    id="synthetic-snapshots",
                    name="SYNTHETIC",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                )
            )
            db.commit()
        url = "/api/v1/deals/synthetic-snapshots/snapshots"
        maker = {"X-Acting-User": "u-maker", "Idempotency-Key": "synthetic-snapshot"}
        body = {
            "source_name": "SYNTHETIC public page",
            "source_url": "https://example.org/public-page",
            "captured_at": datetime.now(UTC).isoformat(),
            "caveat": "SYNTHETIC demonstration",
        }
        created = client.post(url, headers=maker, json=body)
        assert created.status_code == 201, created.text
        assert created.json()["result"]["stale"] is False
        listed = client.get(url, headers=maker)
        assert listed.status_code == 200
        assert listed.json()["result"]["items"][0]["source_name"] == body["source_name"]
        assert (
            client.post(url, headers={"X-Acting-User": "u-reviewer"}, json=body).status_code == 403
        )
        assert client.post(url, headers={"X-Acting-User": "u-ai"}, json=body).status_code == 403
        assert client.get(url, headers={"X-Acting-User": "u-ai"}).status_code == 403
        missing = client.post(
            url,
            headers={**maker, "Idempotency-Key": "synthetic-missing"},
            json={**body, "captured_at": None},
        )
        assert missing.status_code == 201, missing.text
        assert missing.json()["result"]["stale"] is True
        assert "TIMESTAMP_MISSING" in missing.json()["result"]["flags"]
