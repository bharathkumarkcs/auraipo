# Web UI API Needs (`web/docs/API_NEEDS.md`)

Every endpoint, request shape, and response shape below is taken directly from **Spec Section 13**, **Spec Section 17.7**, **Spec Annex E.1–E.2**, and the **P1 implementation** (`backend/app/api/`). No endpoints are invented.

> **Envelope convention (Spec Section 8.5, Annex E.1):** Every JSON API response returns:
> `{"status": "OK" | "ERROR", "result": {...}, "evidence": [...], "exceptions": [{"category": "...", "code": "...", "ref": "..."}], "meta": {"engine_version": "...", "rule_version": "...", "model_id": null, "prompt_version": null, "mode": "...", "run_id": "..."}}`.
> All money, quantities, and ratios are decimal strings (`BR-04`). Write calls send `X-Acting-User: <user_id>` and `POST` calls accept `Idempotency-Key`.

> **Ownership reference (`docs/build_status/the owners list` on `main`):**
> - **Platform team:** P1 (Platform base — **LIVE**), P11 (`web/`)
> - **Reading team:** P2 (Evidence Vault & Reading), P3 (Extraction v1), P8 (AI router, failover, trust, Reader B, RAG)
> - **Engines team:** P4–P6 (Calculations, Policy, Truth layer, Conflict Court, Exceptions, Outputs), P7 (Workflow, Replay, Scoring)
> - **P13:** Deployment & Public-mode operations (Integrators)

---

## Screen-by-Screen API Contract

### 1. Global Shell & Login Role Switch (`/`, `/role/`)

| Item | Detail |
| --- | --- |
| **Live P1/P3 Endpoints** | `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`<br>`GET /api/v1/users` (List seeded acting users)<br>`GET /api/v1/admin/config` (Admin runtime config check; `ADMIN` role only) |
| **Request Shape** | `GET /api/v1/users` (no body)<br>`GET /api/v1/admin/config` with header `X-Acting-User: <user_id>` |
| **Response Shape** | `GET /api/v1/users` → `{"result": {"items": [{"id": "u-maker", "name": "...", "role": "MAKER", "active": true}]}}`<br>`GET /api/v1/admin/config` → `{"result": {"items": [{"key": "...", "value": "...", "source": "DEFAULT\|ENV\|CONSOLE", "type": "..."}]}}` (or `403 ROLE_FORBIDDEN` / `AI_ACTOR_FORBIDDEN`) |
| **Phase & Owner** | **P1 — Platform (LIVE)** |

---

### 2. Health & Metrics (`/health/`)

| Item | Detail |
| --- | --- |
| **Live P1 Endpoints** | `GET /healthz`<br>`GET /readyz`<br>`GET /metrics` (JSON) and `GET /metrics?format=prometheus` (`text/plain`) |
| **Request Shape** | `GET` (no body) |
| **Response Shape** | `/healthz` → `{"result": {"service": "aura-ipo", "healthy": true}}`<br>/readyz → `{"result": {"ready": true\|false, "checks": {"database": {"ok": bool, ...}, "migrations": {"ok": bool, ...}, "artifacts": {"ok": bool, ...}}}}` (`200` or `503 NOT_READY`)<br>/metrics → `{"result": {"uptime_seconds": int, "http": {...}, "queue": {"pending": int, "processing": int, "done": int, "failed": int, "depth": int}, "jobs": {...}, "ocr": {...}, "ai": {...}, "gates": {...}}}` |
| **Phase & Owner** | **P1 — Platform (LIVE)** |

---

### 3. Deals Home (`/`, `/deals/`)

| Item | Detail |
| --- | --- |
| **Needed Endpoints (Pending)** | `GET /api/v1/deals` (list deals)<br>`POST /api/v1/deals` (create deal)<br>`GET /api/v1/deals/{id}` (deal detail)<br>`PATCH /api/v1/deals/{id}` (board, policy pack, template) |
| **Live P1 Endpoint Used Now** | `GET /api/v1/deals/{deal_id}/audit`, `GET /api/v1/deals/{deal_id}/audit/verify` |
| **Request Shape** | `POST /api/v1/deals`: `{"name": "Tonbo Imaging", "issuer": "Tonbo Imaging India Limited", "board": "MAINBOARD"\|"SME"}` |
| **Response Shape** | `POST /api/v1/deals` → `{"status": "OK", "result": {"deal_id": "...", "state": "CREATED", "policy_pack_id": null, "checklist": [{"doc_type": "RHP", "mandatory": true, "status": "MISSING"}]}}` |
| **Phase & Owner** | Audit lookup: **P1 — Platform (LIVE)**; Deals CRUD: **P2 — Reading team** (per `the owners list`) |

---

### 4. Deal Room (`/deal-room/`)

| Item | Detail |
| --- | --- |
| **Needed Endpoints (Pending)** | `POST /api/v1/deals/{id}/documents` (multipart upload)<br>`GET /api/v1/deals/{id}/documents` (registered documents & checklist)<br>`GET /api/v1/documents/{id}`<br>`POST /api/v1/deals/{id}/parse` (enqueue parse job) |
| **Live P1 Endpoint Used Now** | `GET /api/v1/jobs/{job_id}` (and `GET /api/v1/jobs/{job_id}/stream` SSE; Spec Section 13 also lists `GET /jobs/{id}/events`) |
| **Request Shape** | `POST /api/v1/deals/{id}/documents`: multipart form (`file`, `doc_type?`, `source_owner`, `confidentiality`, `version_label`, `doc_date`, `licence_note`) |
| **Response Shape** | `POST /api/v1/deals/{id}/documents` → `{"result": {"document_id": "...", "sha256": "...", "authority_tier": 1, "page_count": 554, "ocr_status": "PENDING"}}` (`DUPLICATE` returns `200` with existing id)<br>`GET /api/v1/jobs/{job_id}` → `{"result": {"job_id": "...", "deal_id": "...", "event_type": "...", "handler": "...", "status": "PENDING\|PROCESSING\|DONE\|FAILED", "attempts": int, "progress_pct": int, "error_message": null\|str, "updated_at": "..."}}` |
| **Phase & Owner** | Job status: **P1 — Platform (LIVE)**; Documents/Parse: **P2 — Reading team**; Snapshots are live and wired in the Evidence Map (per `the owners list`) |

---

### 5. Evidence Map & 554-Page Viewer (`/evidence-map/`)

| Item | Detail |
| --- | --- |
| **Live Integration Slice Endpoints** | `GET /api/v1/documents/{doc_id}/pages/{page_index}/image` (page PNG; returns `501` until `get_page_source` is wired to vault)<br>`GET /api/v1/documents/{doc_id}/pages/{page_index}/boxes` (normalised overlay boxes) |
| **Needed Endpoints (Pending)** | `GET /api/v1/deals/{id}/fields` (field tree)<br>`GET /api/v1/fields/{key}?deal={deal_id}` (field detail + candidates)<br>`GET /api/v1/fields/{key}/lineage`<br>`POST /api/v1/fields/{key}/decisions` (`accept` / `correct` / `not_available` + reason) |
| **Request Shape** | `POST /api/v1/fields/{key}/decisions`: decision action (`accept` \| `correct` \| `not_available`), `candidate_id?`, corrected value/unit if `correct`, and mandatory `reason` (`REASON_REQUIRED` 422 if missing where required) |
| **Response Shape** | `GET /api/v1/deals/{id}/fields/{key}` (Annex E.2) → `{"result": {"field_key": "...", "period": {"start": "...", "end": "...", "kind": "FULL_YEAR"}, "accepted": {"value": "...", "unit": "INR", "display": "...", "candidate_id": "...", "accepted_by": "...", "reason": null}, "candidates": [{"candidate_id": "...", "reader": "A"\|"B", "value": "...", "unit_source": "...", "basis": "...", "scope": "...", "document_id": "...", "pdf_page_index": int, "printed_page": "...", "table_id": "...", "cell_id": "...", "bbox": [x0, y0, x1, y1], "confidence": float, "status": "AGREED"\|"DISAGREE"}], "conflict": {"conflict_id": "...", "status": "OPEN", "kind": "VALUE", "ladder": [...], "causes": [...]}}}` |
| **Phase & Owner** | Page images/boxes: **P2 — Reading team**; Field dictionary, candidates, decisions: **P3 — Reading team**; Lineage graph: **P5 — Engines team** (per `the owners list`) |

---

### 6. Conflict Court (`/conflict-court/`)

| Item | Detail |
| --- | --- |
| **Live Integration Slice Endpoint** | `POST /api/v1/conflicts/{conflict_id}/decision` (mounted from `routes_conflicts.py`) |
| **Needed Endpoints (Pending)** | `GET /api/v1/deals/{id}/conflicts` |
| **Request Shape** | `POST /api/v1/conflicts/{id}/decision`: `{"chosen_candidate_id": "...", "reason": "..."}` (reason mandatory, `len >= 10`; missing/empty returns `422 REASON_REQUIRED`; `AI_ACTOR` returns `403 AI_ACTOR_FORBIDDEN`) |
| **Response Shape** | `{"status": "OK", "result": {"decision_id": "...", "conflict_id": "...", "chosen_candidate_id": "...", "retained_candidate_ids": [...], "reason": "...", "decided_by": "..."}}` |
| **Phase & Owner** | **P5 — Engines team** (per `the owners list`) |

---

### 7. Calculation Sheet (`/calculations/`)

| Item | Detail |
| --- | --- |
| **Needed Endpoints (Pending)** | `POST /api/v1/deals/{id}/calculations/run`<br>`GET /api/v1/deals/{id}/metrics`<br>`GET /api/v1/metrics/{id}/lineage` |
| **Request Shape** | `POST /api/v1/deals/{id}/calculations/run`: `{"price_basis": "floor" \| "cap" \| "final"}` |
| **Response Shape** | Envelope returning metric runs with exact decimal strings, formula version, operand lineage, and `OK` or `BLOCKED` status (with missing/conflicting input refs) |
| **Phase & Owner** | **P4–P6 — Engines team** (per `the owners list`) |

---

### 8. Exceptions (`/exceptions/`)

| Item | Detail |
| --- | --- |
| **Needed Endpoints (Pending)** | `GET /api/v1/deals/{id}/exceptions`<br>`POST /api/v1/exceptions/{id}/resolution`<br>`GET /api/v1/deals/{id}/readiness` (six gates) |
| **Request Shape** | `GET /api/v1/deals/{id}/exceptions` (`limit`, `cursor`, `sort` query params)<br>`POST /api/v1/exceptions/{id}/resolution` (resolution payload + reason) |
| **Response Shape** | Envelope listing exceptions across the six categories (`MISSING_DOC`, `OCR_UNREADABLE`, `CONFLICT_OPEN`, `CALC_BLOCKED`, `POLICY_FAIL`, `STALE_INPUT`) and `/readiness` reporting the six gate states |
| **Phase & Owner** | **P5 — Engines team** (per `the owners list`) |

---

### 9. Outputs (`/outputs/`)

| Item | Detail |
| --- | --- |
| **Needed Endpoints (Pending)** | `POST /api/v1/deals/{id}/outputs/{kind}` (`kind` in `excel`, `note_docx`, `note_pdf`, `exceptions`, `audit`)<br>`GET /api/v1/outputs/{id}` |
| **Request Shape** | `POST /api/v1/deals/{id}/outputs/{kind}` (optional draft vs final parameter; `Idempotency-Key` supported) |
| **Response Shape** | Envelope returning build id, version, build timestamp, SHA-256 hash, Formula Twin & cross-check status (`TWIN_MISMATCH` / `CROSSCHECK_FAILED` 409 on mismatch, `GATE_OPEN` 409 if final requested with any gate open) |
| **Phase & Owner** | **P6 — Engines team** (per `the owners list`) |

---

### 10. Replay & Audit (`/audit/`)

| Item | Detail |
| --- | --- |
| **Live P1 Endpoints** | `GET /api/v1/deals/{deal_id}/audit?limit=50&cursor=0`<br>`GET /api/v1/deals/{deal_id}/audit/verify` |
| **Needed Endpoints (Pending)** | `POST /api/v1/deals/{id}/replay?as_of=<ISO8601>`<br>`POST /api/v1/deals/{id}/transition` (`submit_maker`, `sign_checker`, `approve`, `reject`)<br>`GET /api/v1/deals/{id}/versions`<br>`GET /api/v1/deals/{id}/diff?a=&b=` |
| **Request Shape** | `POST /api/v1/deals/{id}/transition`: `{"action": "submit_maker"\|"sign_checker"\|"approve"\|"reject", "comment": "..."}` |
| **Response Shape** | `GET /api/v1/deals/{deal_id}/audit` → `{"result": {"items": [{"id": "...", "deal_id": "...", "seq": int, "actor_id": "...", "actor_kind": "...", "action": "...", "ref_type": "...", "ref_id": "...", "reason": "...", "created_at": "...", "prev_hash": "...", "hash": "..."}], "next_cursor": int\|null}}`<br>`GET /api/v1/deals/{deal_id}/audit/verify` → `{"status": "OK"\|"ERROR", "result": {"deal_id": "...", "valid": bool, "count": int, "broken_seq": int\|null}}`<br>`POST /api/v1/deals/{id}/transition` → `{"result": {"from": "...", "to": "...", "version": "..."}}` (`403 SELF_APPROVAL` if maker == checker) |
| **Phase & Owner** | Audit query & verify: **P1 — Platform (LIVE)**; Replay, transitions, versions, diff: **P7 — Engines team** (per `the owners list`) |

---

### 11. Public-Mode Pages (`/sample-deal/`, `/terms/`, `/privacy/`, `/licences/`)

| Item | Detail |
| --- | --- |
| **API Needs** | Static / preloaded read-only sample deal (`SYNTHETIC` in P11 skeleton; frozen Tonbo read-only pack in P13); legal Terms & Privacy placeholders (`TO BE WRITTEN BY LEGAL`); zero upload calls permitted on sample deal view. |
| **Phase & Owner** | Static UI: **P11 — Platform (LIVE skeleton)**; Public-mode server enforcement (`PUBLIC_MODE=true`): **P13** |

---

## Missing in backend

The endpoints below are required by the web screens and are not yet present in `openapi.json`. Endpoints that exist under a different path are listed in the table that follows.

| Endpoint | Screen | Purpose |
| --- | --- | --- |
| _None at present._ | | Snapshots routes exist and the web screen uses them. |

---

## Routes the reviewer screens rely on (P17)

| Screen item | Route and fields used | State |
| --- | --- | --- |
| Exception report: filters and downloads | `GET /api/v1/deals/{id}/exceptions` (`category`, `severity`), `GET /api/v1/outputs/{id}/download` | Live |
| Policy panel | `GET /api/v1/policy-packs` (`approved_by`), `POST /api/v1/deals/{id}/compliance/run` result rows: `rule_key`, `clause_ref`, `threshold`, `actual`, `verdict`, `reason_code` | Live |
| Override form and version list | `POST /api/v1/deals/{id}/evidence/fields/{key}/correct` (`value`, `unit`, `reason` of 10 or more characters), `GET /api/v1/deals/{id}/versions`, `POST /api/v1/deals/{id}/outputs/all` to regenerate | Live |
| Template choice at deal creation | `POST /api/v1/deals` (`board`: `MAINBOARD` or `SME`), `PATCH /api/v1/deals/{id}` (`board`, `policy_pack_id`, `template_id`) | Live |
| Four provenance labels | Derived in `web/lib/provenance.ts` from the evidence field state (`accepted.version`, `accepted.candidate_id`, `not_available`) | Live (no extra route) |
| Market data access time | `GET` and `POST /api/v1/deals/{id}/snapshots`; the Evidence Map lists recorded snapshots and records new ones; the stale and time-missing flags come from the server (`snapshotFreshness` in `web/lib/market-freshness.ts`) | Live |
| Field lineage after override | `GET /api/v1/fields/{key}/lineage` (query `deal`) | Live |

## Mismatches between API_NEEDS.md and Backend Code

Observed by inspecting the real route files on `feat/p2-routes`, `feat/p2-extract`, and `feat/p4-p6-integration` before T5 merge:

| Topic | `API_NEEDS.md` | Actual Backend Code | Action / Owner |
| --- | --- | --- | --- |
| Document extraction trigger | `POST /api/v1/deals/{id}/parse` | `POST /api/v1/documents/{doc_id}/extract` and `GET /api/v1/documents/{doc_id}/extraction` (`routes_extract.py`) | `web/lib/api.ts` calls `/documents/{doc_id}/extract` |
| Document upload form fields & response | Form fields `source_owner`, `version_label`, `doc_date`; response `document_id`, `authority_tier`, `ocr_status` | `routes_documents.py` accepts `file` (`.pdf`), `doc_type?`, `confidentiality`, `licence_note`; returns `doc_id`, `tier`, `version`, `uploaded_by` | `web/lib/api.ts` accepts both `doc_id` and `document_id` |
| Deal creation response | Includes `policy_pack_id` and `checklist` | `routes_deals.py` returns `{deal_id, name, issuer, board, state, issue_open, issue_close, created_by, created_at}` (`PATCH /deals/{id}` absent) | `DealListView` handles actual shape |
| Evidence tree, candidates & decisions | `GET /deals/{id}/fields`, `GET /fields/{key}?deal=`, `POST /fields/{key}/decisions` | `routes_extract.py` has `GET /deals/{id}/candidates`; `routes_evidence.py` has `GET /deals/{id}/evidence/fields`, `GET /deals/{id}/evidence/fields/{field_key}/candidates`, and `POST /deals/{id}/evidence/fields/{field_key}/{accept,correct,not-available}` (`MIN_REASON_CHARS = 10`) | `web/lib/api.ts` & `EvidenceMapView` match real routes; `canCorrectField` in fixture mode still allows 5+ chars while live calls validate 10+ chars |
| Policy routes | Not listed in `API_NEEDS.md` screen/Missing tables | `routes_policy.py` implements `GET /api/v1/policy-packs`, `POST /api/v1/policy-packs/{pack_id}/approve`, `POST /api/v1/deals/{deal_id}/compliance/run`, `GET /api/v1/compliance-runs/{run_id}`, `POST /api/v1/deals/{deal_id}/sandbox` | `web/lib/api.ts` & `CalculationSheetView` wire `/policy-packs` & `/compliance/run` |
| Workflow transition & reviews | Listed as pending in initial spec | `routes_workflow.py` mounts `POST /api/v1/deals/{deal_id}/transition`, `POST .../replay`, `GET .../versions`, `GET .../diff`; `routes_outputs.py` mounts `POST /api/v1/deals/{deal_id}/reviews` and `GET /outputs/{id}/download` | Now live in OpenAPI; wired in P4/P17 |
| Snapshots | `snapshots` listed as missing | `routes_snapshots.py` now mounts `GET` and `POST /api/v1/deals/{deal_id}/snapshots` | Done: `MarketSnapshotsPanel` reads and writes the live route |
| SSE jobs path | Section 4 mentions Spec Section 13 `GET /jobs/{id}/events` | Live P1 `routes_jobs.py` mounts `GET /api/v1/jobs/{job_id}/stream` | Use `/api/v1/jobs/{job_id}/stream` |
