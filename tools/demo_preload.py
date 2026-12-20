"""Preload a sample deal so every screen has something to show.

Runs against a LOCAL server only (127.0.0.1 or localhost) through the normal web API, the same
way a person clicks through the app. It never touches the database directly.

What it does, in order:
  1. creates a deal, 2. uploads the public sample documents and reads them, 3. accepts a short
  list of key facts (each with a reason saying a script did it, so nobody mistakes it for a
  person's review), 4. saves one SYNTHETIC market data entry, 5. works out the numbers and runs
  the bank checks, 6. builds the draft files.

Most facts are left "To review" on purpose, so the Review facts screen still has work in it.
Nothing here approves anything or gives a verdict: the checks only report what the rules say.

Needs the server started with ALLOW_ACTING_USER_HEADER=true (local demo setting).
Usage:  python tools/demo_preload.py [--base http://127.0.0.1:8000]
        [--samples samples/tonbo_imaging] [--deal <existing deal id>]
        [--bank-figures bank_package/derived/bank_figures.json]
        [--companion "<pdf>=RATING_RATIONALE" ...]

--companion uploads and reads a companion document (anchor letter, exchange issue page, security
parameters, rating rationale, price band advert) before key facts are accepted. A fact whose
documents disagree is left for a person (the conflict stays open).

--bank-figures enters the bank's own figures (rupee amounts and percentages) through the audited
bank-figure route before the checks run. The file is LOCAL and confidential (git-ignored
bank_package/): {"as_on_date": "YYYY-MM-DD", "note": "...", "figures": {"bank.<key>": "<value>"}}.
With it, the default pack (the bank's pack when POLICY_PACK_DIR points at it) runs last, so the
checks page opens on the bank's rules.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LOCAL_HOSTS = {"127.0.0.1", "localhost"}
ACTING_USER = (
    "u-maker"  # the demo analyst (maker); the AI account is never used to write
)
POLL_SECONDS = 2
RATE_LIMIT_WAIT_SECONDS = (
    20  # the server allows a set number of calls a minute; wait, then retry
)
RATE_LIMIT_RETRIES = 6
JOB_TIMEOUT_SECONDS = 900
REASON = (
    "Sample walkthrough: accepted by the preload script so the screens have data. "
    "A person must check this value before it is used."
)

# (file name in the samples folder, document type the vault knows)
SAMPLE_DOCUMENTS = (
    ("Tonbo_RHP_2026-10_BSE.pdf", "RHP"),
    ("Tonbo_Price_Band_Ad_JM.pdf", "PRICE_BAND_AD"),
)

# Facts the walkthrough accepts. Everything else stays "To review".
KEY_FACTS = frozenset(
    {
        "issue.price_band_floor",
        "issue.price_band_cap",
        "issue.lot_size",
        "issue.open_date",
        "issue.close_date",
        "issue.anchor_bid_date",
        "issue.face_value",
        "issue.employee_discount_per_share",
        "issue.employee_reservation_shares",
        "issue.anchor_max_share_of_qib",
        "issue.icdr_eligibility_regulation",
        "issue.ofs_shares",
        "issue.pre_offer_shares",
        "cap.post_issue_shares",
        "issuer.legal_name",
        "issuer.promoters",
        "issuer.listing_exchanges",
        "fin.revenue_from_operations",
        "fin.pat",
        "fin.pbt",
        "fin.finance_costs",
        "fin.depreciation_amortisation",
        "fin.other_income",
        "fin.eps_diluted",
        "bs.total_equity",
        "bs.total_assets",
        "bs.long_term_borrowings",
        "bs.short_term_borrowings",
        "bs.cash_and_bank",
        "bs.total_current_assets",
        "bs.total_current_liabilities",
        "bs.trade_receivables",
        "bs.inventories",
        "cf.net_cash_operating",
        "cf.net_cash_investing",
        "cf.net_cash_financing",
        "val.pe_at_floor_disclosed",
        "val.pe_at_cap_disclosed",
        "issuer.brlm",
        "issuer.registrar",
        "rating.agency",
        "rating.grade",
        "rating.outlook",
        "rating.date",
        "anchor.total_shares",
        "anchor.total_amount",
        "anchor.price",
        "anchor.allotment_date",
        "anchor.num_investors",
        "anchor.top5_pct",
        "anchor.top10_pct",
        "anchor.mf_pct",
        "anchor.mf_count",
        "anchor.mf_scheme_count",
        "anchor.insurer_pct",
    }
)
_DOC_TYPE = re.compile(r"^[A-Z][A-Z0-9_]{1,40}$")


class PreloadError(RuntimeError):
    pass


class Api:
    def __init__(self, base: str, user: str) -> None:
        host = urllib.parse.urlparse(base).hostname or ""
        if host not in LOCAL_HOSTS:
            raise PreloadError(
                f"Refusing to run against {host!r}: only a local server is allowed."
            )
        self.base = base.rstrip("/")
        self.user = user

    def call(self, method: str, path: str, body: Any = None, *, raw: bytes | None = None,
             content_type: str = "application/json") -> dict[str, Any]:  # fmt: skip
        data = (
            raw
            if raw is not None
            else (json.dumps(body).encode() if body is not None else None)
        )
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("X-Acting-User", self.user)
        if method == "POST":
            req.add_header("Idempotency-Key", str(uuid.uuid4()))
        if data is not None:
            req.add_header("Content-Type", content_type)
        for _ in range(RATE_LIMIT_RETRIES):
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    return dict(json.loads(resp.read() or b"{}"))
            except urllib.error.HTTPError as exc:
                if exc.code != 429:
                    raise self._failure(method, path, exc) from exc
                _say(f"  (server busy, waiting {RATE_LIMIT_WAIT_SECONDS} seconds)")
                time.sleep(RATE_LIMIT_WAIT_SECONDS)
            except urllib.error.URLError as exc:
                raise PreloadError(
                    f"Cannot reach {self.base}. Is it running? ({exc})"
                ) from exc
        raise PreloadError(
            f"{method} {path}: the server stayed busy. Try again in a minute."
        )

    @staticmethod
    def _failure(method: str, path: str, exc: urllib.error.HTTPError) -> PreloadError:
        detail = exc.read().decode("utf-8", "replace")[:300]
        return PreloadError(f"{method} {path} failed with {exc.code}: {detail}")

    def result(self, method: str, path: str, body: Any = None) -> Any:
        return self.call(method, path, body).get("result")

    def upload(self, deal_id: str, pdf: Path, doc_type: str) -> dict[str, Any]:
        boundary = uuid.uuid4().hex
        parts = [
            _form_field(boundary, "doc_type", doc_type),
            _form_field(boundary, "confidentiality", "PUBLIC"),
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="{pdf.name}"\r\nContent-Type: application/pdf\r\n\r\n'
            ).encode()
            + pdf.read_bytes()
            + b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ]
        envelope = self.call(
            "POST",
            f"/api/v1/deals/{deal_id}/documents",
            raw=b"".join(parts),
            content_type=f"multipart/form-data; boundary={boundary}",
        )
        return dict(envelope.get("result") or {})


def _form_field(boundary: str, name: str, value: str) -> bytes:
    return (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
    ).encode()


def _say(text: str) -> None:
    print(text, flush=True)


def _wait_for_job(api: Api, job_id: str) -> str:
    deadline = time.monotonic() + JOB_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        job = api.result("GET", f"/api/v1/jobs/{job_id}") or {}
        status = str(job.get("status", "")).upper()
        if status in {"DONE", "FAILED"}:
            return status
        time.sleep(POLL_SECONDS)
    raise PreloadError(f"Reading job {job_id} did not finish in time.")


def _read_documents(api: Api, deal_id: str, samples: Path) -> None:
    for name, doc_type in SAMPLE_DOCUMENTS:
        pdf = samples / name
        if not pdf.is_file():
            _say(f"  skipped {name}: not found (run python tools/fetch_samples.py)")
            continue
        doc = api.upload(deal_id, pdf, doc_type)
        doc_id = doc.get("doc_id") or doc.get("document_id") or doc.get("id")
        job = api.result("POST", f"/api/v1/documents/{doc_id}/extract") or {}
        status = _wait_for_job(api, str(job.get("job_id")))
        _say(f"  read {name} ({doc_type}): {status.lower()}")


def parse_companion(raw: str) -> tuple[Path, str]:
    """`<pdf path>=<DOCUMENT_TYPE>` for one companion document to upload and read."""
    path_text, sep, doc_type = raw.rpartition("=")
    if not sep or not _DOC_TYPE.match(doc_type):
        raise PreloadError("Give a companion document as <pdf path>=<DOCUMENT_TYPE>")
    path = Path(path_text)
    if not path.is_file():
        raise PreloadError(f"Companion document not found: {path.name}")
    return path, doc_type


def _read_companions(api: Api, deal_id: str, items: list[tuple[Path, str]]) -> None:
    for pdf, doc_type in items:
        doc = api.upload(deal_id, pdf, doc_type)
        doc_id = doc.get("doc_id") or doc.get("document_id") or doc.get("id")
        job = api.result("POST", f"/api/v1/documents/{doc_id}/extract") or {}
        status = _wait_for_job(api, str(job.get("job_id")))
        _say(f"  read companion {pdf.name} ({doc_type}): {status.lower()}")


def _reading(candidate: dict[str, Any]) -> str:
    raw = (
        candidate.get("value")
        or candidate.get("value_decimal")
        or candidate.get("value_text")
    )
    return str(raw or "").strip()


def _same_value(reading: str) -> str:
    """A number written two ways (700 and 700.00) is one reading; other text is kept as written."""
    try:
        return format(Decimal(reading).normalize(), "f")
    except InvalidOperation:
        return reading


def _first_candidate(
    api: Api, deal_id: str, field_key: str, period: str
) -> dict[str, Any] | None:
    path = (
        f"/api/v1/deals/{deal_id}/evidence/fields/{urllib.parse.quote(field_key, safe='')}"
        f"/candidates?period_key={urllib.parse.quote(period, safe='')}"
    )
    candidates = (api.result("GET", path) or {}).get("candidates") or []
    usable = [c for c in candidates if _reading(c) and "●" not in _reading(c)]
    values = {_same_value(_reading(c)) for c in usable}
    if len(values) != 1:
        return None  # nothing usable, or the readings disagree: leave it for a person
    return dict(usable[0])


def _accept_key_facts(api: Api, deal_id: str) -> int:
    tree = api.result("GET", f"/api/v1/deals/{deal_id}/evidence/fields") or {}
    accepted = 0
    for group in tree.get("groups", []):
        for field in group.get("fields", []):
            key, period = field["field_key"], field["period_key"]
            if key not in KEY_FACTS or field.get("state") != "OPEN":
                continue
            cand = _first_candidate(api, deal_id, key, period)
            if cand is None:
                continue
            body = {
                "candidate_id": cand["candidate_id"],
                "period_key": period,
                "reason": REASON,
            }
            api.result(
                "POST", f"/api/v1/deals/{deal_id}/evidence/fields/{key}/accept", body
            )
            accepted += 1
    return accepted


def load_bank_figures(path: Path) -> dict[str, Any]:
    """The bank-figure request body from a local JSON file; values are sent as plain strings."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PreloadError(f"Cannot read bank figures file {path.name}") from exc
    figures = raw.get("figures") if isinstance(raw, dict) else None
    as_on = raw.get("as_on_date") if isinstance(raw, dict) else None
    if not isinstance(as_on, str) or not isinstance(figures, dict) or not figures:
        raise PreloadError(
            "Bank figures file needs as_on_date and a non-empty figures map"
        )
    clean: dict[str, str] = {}
    for key, value in figures.items():
        if not isinstance(key, str) or not key.startswith("bank."):
            raise PreloadError("Bank figure keys start with 'bank.'")
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            raise PreloadError("Bank figure values are plain strings or whole numbers")
        clean[key] = str(value)
    return {"as_on_date": as_on, "note": str(raw.get("note") or ""), "figures": clean}


def preload(
    base: str,
    samples: Path,
    deal_name: str,
    existing_deal: str | None = None,
    bank_figures: Path | None = None,
    companions: list[tuple[Path, str]] | None = None,
) -> str:
    api = Api(base, ACTING_USER)
    if existing_deal:  # finish a deal whose documents were already read
        deal_id = existing_deal
        _say(f"1-2. Continuing deal {deal_id}; its documents are already read")
    else:
        deal = api.result(
            "POST", "/api/v1/deals", {"name": deal_name, "issuer": "Tonbo Imaging India Limited",
                                      "board": "MAINBOARD"},
        )  # fmt: skip
        deal_id = str(deal.get("deal_id") or deal.get("id"))
        _say(f"1. Created deal {deal_name!r} ({deal_id})")
        _say(
            "2. Uploading and reading the sample documents (this takes a minute or two)"
        )
        _read_documents(api, deal_id, samples)
    if companions:
        _say("2b. Uploading and reading the companion documents")
        _read_companions(api, deal_id, companions)
    _say(
        f"3. Accepted {_accept_key_facts(api, deal_id)} key facts (marked as script-accepted)"
    )
    snapshots = (api.result("GET", f"/api/v1/deals/{deal_id}/snapshots") or {}).get(
        "items"
    )
    if not snapshots:
        _save_sample_snapshot(api, deal_id)
    _say("4. Market data: one SYNTHETIC entry is saved")
    if bank_figures is not None:
        api.result(
            "PUT",
            f"/api/v1/deals/{deal_id}/bank-figures",
            load_bank_figures(bank_figures),
        )
        _say(
            "4b. Entered the bank's own figures from the local file (audited, as the maker)"
        )
    api.result(
        "POST", f"/api/v1/deals/{deal_id}/calculations/run", {"price_basis": "cap"}
    )
    public_pack = _public_pack_id(api, "MAINBOARD")
    if bank_figures is None:
        api.result("POST", f"/api/v1/deals/{deal_id}/compliance/run", {})
    if public_pack:
        api.result(
            "POST",
            f"/api/v1/deals/{deal_id}/compliance/run",
            {"policy_pack_id": public_pack},
        )
    if bank_figures is not None:
        # Last, so the checks page opens on the bank's own rules.
        api.result("POST", f"/api/v1/deals/{deal_id}/compliance/run", {})
    _say(
        "5. Worked out the numbers and ran the bank checks (default and public regulation packs)"
    )
    api.result("POST", f"/api/v1/deals/{deal_id}/outputs/all", {"price_basis": "cap"})
    _say("6. Built the draft files")
    return deal_id


def _public_pack_id(api: Api, board: str) -> str | None:
    """The public regulation reference pack for a board, or None when it is not installed."""
    items = (api.result("GET", "/api/v1/policy-packs") or {}).get("items") or []
    for item in items:
        if item.get("status") == "PUBLIC_REFERENCE" and item.get("board") == board:
            return str(item["pack_id"])
    return None


def _save_sample_snapshot(api: Api, deal_id: str) -> None:
    api.result(
        "POST",
        f"/api/v1/deals/{deal_id}/snapshots",
        {"source_name": "SYNTHETIC sample market data", "source_url": "https://example.com/sample",
         "captured_at": None, "caveat": "SYNTHETIC example for the walkthrough. Not a real price."},
    )  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--samples", default=str(ROOT / "samples" / "tonbo_imaging"))
    parser.add_argument("--name", default="Tonbo Imaging (sample walkthrough)")
    parser.add_argument(
        "--deal", help="finish an existing deal instead of creating a new one"
    )
    parser.add_argument(
        "--bank-figures", help="local JSON file of the bank's own figures"
    )
    parser.add_argument(
        "--companion", action="append", default=[],
        help="companion document to read, as <pdf path>=<DOCUMENT_TYPE> (repeat)",
    )  # fmt: skip
    args = parser.parse_args(argv)
    figures = Path(args.bank_figures) if args.bank_figures else None
    try:
        companions = [parse_companion(item) for item in args.companion]
        deal_id = preload(
            args.base, Path(args.samples), args.name, args.deal, figures, companions
        )
    except PreloadError as exc:
        print(f"Preload stopped: {exc}", file=sys.stderr)
        return 1
    _say(
        f"\nDone. Open {args.base}/deals/ and press 'Work on this deal' for {args.name!r}."
    )
    _say(f"Deal id: {deal_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
