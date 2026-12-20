"""Time the four pipeline stages and write reports/latency.json (P19, CONTRACTS 8.6).

Usage:
    python tools/bench_latency.py [--out reports/latency.json] [--document PATH]

Stages, timed through the application's own HTTP routes (FastAPI test client, temporary SQLite
database, AI off):

    ingest_parse  upload the PDF and read its pages
    extract       run the extraction job and list the candidates
    calc_policy   accept the inputs, run the calculations and the policy check
    outputs       build the four outputs

`measured_on` is `synthetic` for the built-in synthetic offer document. When `--document` is
given, or `BANK_PACKAGE_DIR` holds a public offer document PDF, that document is timed for
ingest and extraction and `measured_on` is `local-tonbo`; the calculation and output stages
always run on the synthetic deal, because a real deal needs a person to accept its values.
Every number written is measured on this machine; nothing is estimated.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile
import time
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

MAKER = {"X-Acting-User": "u-maker"}
FACTS: tuple[tuple[str, str, str], ...] = (
    ("revenue", "500", "INR"),
    ("pat", "25", "INR"),
    ("post_issue_shares", "1000", "SHARES"),
    ("price", "50", "INR_PER_SHARE"),
)
PERIOD = "FY25"


def synthetic_pdf() -> bytes:
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    for page in range(1, 21):
        pdf.drawString(72, 760, f"SYNTHETIC OFFER DOCUMENT - PAGE {page}")
        pdf.drawString(72, 730, "Revenue from operations 500; Profit after tax 25")
        pdf.drawString(72, 712, "Price per equity share 50; Post-issue shares 1000")
        pdf.showPage()
    pdf.save()
    return buf.getvalue()


def find_private_document() -> Path | None:
    folder = Path(os.getenv("BANK_PACKAGE_DIR") or ROOT / "bank_package")
    if not folder.is_absolute():
        folder = ROOT / folder
    if not folder.is_dir():
        return None
    for path in sorted(folder.rglob("*.pdf")):
        name = path.name.lower()
        if "rhp" in name or "drhp" in name or "prospectus" in name:
            return path
    return None


def seconds(start: float) -> Decimal:
    return Decimal(str(time.perf_counter() - start)).quantize(
        Decimal("0.001"), rounding=ROUND_HALF_UP
    )


def check(response: Any, status: int = 200) -> dict[str, Any]:
    if response.status_code != status:
        raise SystemExit(f"bench step failed: HTTP {response.status_code}: {response.text[:300]}")
    return dict(response.json()["result"])


def run(document: Path | None) -> dict[str, Any]:
    # ignore_cleanup_errors: on Windows the SQLite file can still be open at cleanup.
    with tempfile.TemporaryDirectory(prefix="aura-bench-", ignore_cleanup_errors=True) as tmp:
        os.environ["DATABASE_URL"] = f"sqlite:///{Path(tmp, 'bench.sqlite').as_posix()}"
        os.environ["ARTIFACT_DIR"] = str(Path(tmp, "artifacts"))
        os.environ["ALLOW_ACTING_USER_HEADER"] = "true"
        os.environ["LLM_MODE"] = "off"
        from app.main import create_app
        from app.models.fields import FieldCandidate
        from app.models.policy import PolicyPack, PolicyRule
        from app.reading.job import get_worker
        from fastapi.testclient import TestClient

        app = create_app(init_on_create=True)
        app.state.extract_autorun = False
        with TestClient(app) as client:

            def new_deal(name: str) -> str:
                body = {"name": name, "issuer": "SYNTHETIC Ltd", "board": "MAINBOARD"}
                return str(check(client.post("/api/v1/deals", json=body, headers=MAKER), 201)["deal_id"])

            def ingest_and_extract(deal_id: str, data: bytes, name: str) -> tuple[str, Decimal, Decimal]:
                start = time.perf_counter()
                upload = check(
                    client.post(
                        f"/api/v1/deals/{deal_id}/documents",
                        files={"file": (name, data, "application/pdf")},
                        data={"doc_type": "RHP", "confidentiality": "PUBLIC", "licence_note": "bench"},
                        headers=MAKER,
                    ),
                    201,
                )
                ingest = seconds(start)
                doc_id = str(upload["doc_id"])
                start = time.perf_counter()
                check(client.post(f"/api/v1/documents/{doc_id}/extract", headers=MAKER), 202)
                get_worker(app).run_once()
                done = check(client.get(f"/api/v1/documents/{doc_id}/extraction", headers=MAKER))
                if done.get("status") != "DONE":
                    raise SystemExit(f"extraction did not finish: {done.get('status')}")
                check(client.get(f"/api/v1/deals/{deal_id}/candidates?limit=100", headers=MAKER))
                return doc_id, ingest, seconds(start)

            deal_id = new_deal("SYNTHETIC latency")
            doc_id, ingest, extract = ingest_and_extract(deal_id, synthetic_pdf(), "synthetic.pdf")
            measured_on = "synthetic"
            if document is not None:
                _, ingest, extract = ingest_and_extract(
                    new_deal("Public offer document latency"), document.read_bytes(), document.name
                )
                measured_on = "local-tonbo"

            with app.state.session_factory() as db:
                for key, value, unit in FACTS:
                    db.add(
                        FieldCandidate(
                            id=f"bench.{key}", deal_id=deal_id, source_document_id=doc_id,
                            field_key=key, period_key=PERIOD, value_decimal=Decimal(value),
                            unit_canonical=unit, pdf_page_index=1, printed_page_label="1",
                            reader="RULE", validation_status="PENDING",
                        )
                    )  # fmt: skip
                db.add(
                    PolicyPack(
                        id="bench-pack", name="SYNTHETIC_BENCH", board="MAINBOARD",
                        status="APPROVED", sha256="e" * 64, created_by="u-policy",
                        approved_by="u-admin",
                    )
                )  # fmt: skip
                db.flush()
                db.add(
                    PolicyRule(
                        id="bench-rule", pack_id="bench-pack", rule_key="SYNTHETIC.PAT_POSITIVE",
                        input_ref="pat", operator="GT", threshold=Decimal(0),
                    )
                )  # fmt: skip
                db.commit()

            start = time.perf_counter()
            base = f"/api/v1/deals/{deal_id}"
            for key, _, _ in FACTS:
                check(
                    client.post(
                        f"{base}/evidence/fields/{key}/accept",
                        json={"candidate_id": f"bench.{key}", "period_key": PERIOD},
                        headers=MAKER,
                    )
                )
            check(
                client.post(
                    f"{base}/calculations/run",
                    json={"price_basis": "cap", "formulas": ["FM-04", "FM-16"]},
                    headers=MAKER,
                )
            )
            check(
                client.post(
                    f"{base}/compliance/run", json={"policy_pack_id": "bench-pack"}, headers=MAKER
                )
            )
            calc_policy = seconds(start)

            start = time.perf_counter()
            check(
                client.post(
                    f"{base}/outputs/all",
                    json={"mandatory_fields": [key for key, _, _ in FACTS]},
                    headers=MAKER,
                )
            )
            outputs = seconds(start)

    stages = {
        "ingest_parse": ingest,
        "extract": extract,
        "calc_policy": calc_policy,
        "outputs": outputs,
    }
    stages["total"] = sum(stages.values(), Decimal(0))
    return {"measured_on": measured_on, "stages": stages, "unit": "seconds"}


def to_json(report: dict[str, Any]) -> str:
    # CONTRACTS 8.6 uses JSON numbers; Decimal values are written exactly as measured.
    def encode(value: Any) -> Any:
        if isinstance(value, Decimal):
            return _RawNumber(str(value))
        if isinstance(value, dict):
            return {k: encode(v) for k, v in value.items()}
        if isinstance(value, list):
            return [encode(v) for v in value]
        return value

    return _dumps(encode(report))


class _RawNumber(str):
    """A decimal string emitted as a bare JSON number."""


def _dumps(value: Any, indent: int = 0) -> str:
    pad = "  " * (indent + 1)
    if isinstance(value, _RawNumber):
        return str(value)
    if isinstance(value, dict):
        items = [f"{pad}{json.dumps(k)}: {_dumps(v, indent + 1)}" for k, v in value.items()]
        return "{\n" + ",\n".join(items) + "\n" + "  " * indent + "}"
    if isinstance(value, list):
        items = [f"{pad}{_dumps(v, indent + 1)}" for v in value]
        return "[\n" + ",\n".join(items) + "\n" + "  " * indent + "]"
    return json.dumps(value)


def _merge_runs(existing_path: Path, report: dict[str, Any]) -> dict[str, Any]:
    """Keep prior runs by measured_on in `runs` while exposing the latest run at top level."""
    runs: list[dict[str, Any]] = []
    if existing_path.is_file():
        try:
            prev = json.loads(existing_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            prev = None
        if isinstance(prev, dict):
            if isinstance(prev.get("runs"), list):
                runs = [r for r in prev["runs"] if isinstance(r, dict)]
            elif "measured_on" in prev and "stages" in prev:
                runs = [{"measured_on": prev["measured_on"], "stages": prev["stages"], "unit": prev.get("unit", "seconds")}]
    current = {"measured_on": report["measured_on"], "stages": report["stages"], "unit": report["unit"]}
    runs = [r for r in runs if r.get("measured_on") != current["measured_on"]]
    runs.append(current)
    merged = dict(report)
    if len(runs) > 1:
        merged["runs"] = runs
    return merged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Time the pipeline stages")
    parser.add_argument("--out", type=Path, default=ROOT / "reports" / "latency.json")
    parser.add_argument("--document", type=Path, default=None, help="public offer document PDF")
    args = parser.parse_args(argv)
    document = args.document or find_private_document()
    if document is not None and not document.is_file():
        raise SystemExit(f"document not found: {document}")
    report = _merge_runs(args.out, run(document))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(to_json(report) + "\n", encoding="utf-8", newline="\n")
    print(f"latency ({report['measured_on']}): " + ", ".join(
        f"{name}={value}s" for name, value in report["stages"].items()
    ))  # fmt: skip
    print(f"written: {args.out}")
    return 0



if __name__ == "__main__":
    sys.exit(main())
