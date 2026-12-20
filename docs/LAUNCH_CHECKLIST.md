# Launch checklist

Operational and engineering gate ledger for AURA-IPO. The project lead owns release sign-off.

| Gate | Owner | Status | Verified evidence / open item |
|---|---|---|---|
| Local no-`D:` fallback | Part 3 | DONE | `get_data_root()` falls back to `./.local_data`; `python run.py` returned `/healthz` 200 in `4.39s` |
| Compose YAML validation | Part 3 | DONE | `docker compose config --quiet` exited `0` |
| Compose full runtime (`db` + `api` + `web`) | Part 3 | NOT RUN | Docker CLI installed, Docker Desktop Linux engine pipe not started on Windows host |
| Kit verification (`verify_kit.py`) | Part 3 | PARTIAL | `datasets/MANIFEST.json`: `61/61` verified; the 12 sample PDFs download with `tools/fetch_samples.py` (done on the integration machine; never committed) |
| Migrations & migration gate (`3001`) | Part 3 | DONE | `python tools/check_migrations.py`: single head (`3001`), upgrade -> downgrade -> upgrade passed |
| Authentication (`scrypt` + signed cookie) | Part 3 | DONE | `test_auth.py` passes; `ALLOW_ACTING_USER_HEADER` defaults to `false`; AI login blocked |
| Security pass (`uploads`, `ssrf`, schema walk, `secret_scan`) | Part 3 | DONE | `test_p6_security_pass.py` (`5 passed`), `secret_scan.py` (0 leaked secrets), `npm audit` (0 vulns) |
| Public mode enforcement (`FR-PUB-01..10`) | Part 3 | DONE | `test_public_mode.py` passes; blocks general writes when `PUBLIC_MODE=true` |
| Monitoring rules & alerts | Part 3 | DONE | `ops/check_health.py`, `ops/ALERT_RULES.md`, and `test_ops_check_health.py` verify all rules |
| Web build, lint, typecheck, no external hosts | Part 3 | DONE | All 5 `web/` gates pass (`38/38` Node tests, 0 external hosts) |
| Load benchmark & offline kit | Part 3 | DONE | `tools/bench_load.py` (`150.6 req/s`, 0% err) -> `docs/benchmarks/load_and_cost.md`; `pack_offline_kit.py` verified |
| Licence & no-float gates | Shared | DONE | `licence_gate.py: OK`, `no_float_lint.py: OK (0 violations)` |
| Gold labels independently spot-checked | DCM analyst | BLOCKED | `eval/gold/tonbo_rhp_gold_draft.csv` remains `DRAFT_UNVERIFIED` |
| Bank policy extract & legal text | Bank / Legal | BLOCKED | `TO_BE_MAPPED` policy extract (`MISSING.md`); `TO BE WRITTEN BY LEGAL` in UI |
| Human interactive browser click-through | Reviewer | NOT RUN | Automated HTTP walkthrough & Node tests run; visual desktop click-through left to human |
| Public regulation pack | Shared | DONE | ADR-0039; every rule cites an official source; never reports COMPLIANT; `tests/unit/policy/test_public_regulatory_pack.py` |
| Bank figures entered by a person | Shared | DONE | ADR-0040; maker or checker only, audited, AI refused; `tests/unit/policy/test_policy_route.py` |
| Page reload keeps its script hashes (CSP on 304) | Part 3 | DONE | `tests/security/test_static_csp.py` |
| Scanned pages read by OCR, flagged for review | Part 1 | DONE | ADR-0041; `tests/unit/reading/test_pipeline_ocr.py`; Hindi model not installed (REMAINING_WORK A9) |
| Model cards | Technical writer | DONE | `docs/MODEL_CARDS.md` (models in use; trained models not built) |
| Bank figures for Tier 1 limits | Bank | BLOCKED | Entered on the checks page by the bank (REMAINING_WORK A8) |
