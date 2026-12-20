# AURA-IPO Demo Runbook (Tonbo Imaging)

> **Principle:** AI reads. Code calculates and checks rules. Humans approve. The system never makes an investment decision.
> **Reference Case:** Tonbo Imaging India Limited RHP (`samples/tonbo_imaging/Tonbo_RHP_2026-10_BSE.pdf`, 554 pages, `samples/MANIFEST.json`).

## 1. Local start commands (no `D:` drive required)

From the repository root in PowerShell (when `D:` is absent, data automatically uses `./.local_data`; override with `AURA_DATA_ROOT` if desired):

```powershell
# 1) Set demo passphrase and allow X-Acting-User header only for local walkthrough
$env:AURA_DEMO_PASSWORD = "SYNTHETIC-demo-passphrase"
$env:ALLOW_ACTING_USER_HEADER = "true"
$env:LLM_MODE = "off"

# 2) Upgrade SQLite database to head (3001)
cd backend
..\.venv\Scripts\python -m alembic upgrade head
cd ..

# 3) Build static UI into web/out/
cd web; npm run build; cd ..

# 4) Launch unified API + static UI at http://127.0.0.1:8000
.\.venv\Scripts\python run.py
```

Verify probes before starting:
- `http://127.0.0.1:8000/healthz` -> HTTP `200` (`"healthy": true`)
- `http://127.0.0.1:8000/readyz` -> HTTP `200` (`"ready": true`, `migrations.current_revision: "3001"`)

## 2. Screen walk order & live backend status

| Screen | Live Backend Endpoints Wired | Synthetic / Pending Pieces |
|---|---|---|
| **Login & Role Switch** (`/role/`) | `POST /api/v1/auth/login`, `POST /logout`, `GET /me`, `GET /api/v1/users`, `GET /api/v1/admin/config` | None (real scrypt login + optional demo switch when `ALLOW_ACTING_USER_HEADER=true`) |
| **Health & Metrics** (`/health/`) | `GET /healthz`, `/readyz`, `/metrics`, `/alerts` | None |
| **Deals Home** (`/`, `/deals/`) | `GET/POST /api/v1/deals`, `GET /api/v1/deals/{id}/audit/verify` | `PATCH /api/v1/deals/{id}` (Missing) |
| **Deal Room** (`/deal-room/`) | `GET/POST /api/v1/deals/{id}/documents`, `POST /documents/{id}/extract`, `GET /jobs/{id}` | `POST/GET /deals/{id}/snapshots` (Evidence Map) |
| **Evidence Map** (`/evidence-map/`) | `GET /deals/{id}/evidence/fields`, `/candidates`, `POST /accept\|correct\|not-available`, `GET /documents/{id}/pages/{idx}/{boxes,image}`, `POST /outputs/all`, `GET /versions` | `GET /fields/{key}/lineage` (Missing); `SYNTHETIC` preview toggle |
| **Conflict Court** (`/conflict-court/`) | `GET /api/v1/deals/{id}/conflicts`, `POST /api/v1/conflicts/{id}/decision` | `SYNTHETIC` preview toggle |
| **Calculation Sheet & Policy** (`/calculations/`) | `POST /calculations/run`, `GET /metrics`, `GET /metrics/{id}/lineage`, `GET /policy-packs`, `POST /compliance/run` | `SYNTHETIC` preview toggle |
| **Exceptions** (`/exceptions/`) | `GET /api/v1/deals/{id}/exceptions`, `POST /exceptions/{id}/resolution`, `GET /outputs/{id}/download` | `SYNTHETIC` preview toggle |
| **Outputs** (`/outputs/`) | `GET /readiness`, `POST /outputs/{kind}`, `GET /outputs/{id}`, `GET /outputs/{id}/download`, `POST /reviews` | `SYNTHETIC` preview toggle |
| **Replay & Audit** (`/audit/`) | `GET /audit`, `/audit/verify`, `POST /transition`, `POST /replay`, `GET /versions`, `GET /diff` | None |
| **Public Pages** (`/sample-deal/`, `/terms/`, `/privacy/`, `/licences/`, `/scorecard/`) | Static export + server `PUBLIC_MODE=true` guard (`middleware.py`, `public_mode.py`) | `TO BE WRITTEN BY LEGAL` placeholders |

## 3. Boundaries (what is never claimed)

- **Gold dataset status:** `eval/gold/tonbo_rhp_gold_draft.csv` (`281` rows) stays `DRAFT_UNVERIFIED` until human analysts verify every field against the PDF.
- **No blind extraction accuracy claim:** Blind runs (`reports/bench/blind_report.md`) report extracted counts without accuracy scores; retrieval (`reports/bench/retrieval.json`) reports measured `recall@6`.
- **AI actor separation:** `u-ai` cannot log in (`AUTH_FAILED`) and receives `403 AI_ACTOR_FORBIDDEN` on any write action.
