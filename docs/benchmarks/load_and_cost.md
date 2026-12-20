# Local Load Benchmark and AI Cost Projection

Measured locally against the FastAPI + SQLite runtime using `tools/bench_load.py` (Python standard library only; `RATE_LIMIT_PER_MIN=10000` for load sweep).

## HTTP Read-Route Throughput

| Metric | Value |
|---|---|
| Routes tested | `/healthz`, `/readyz`, `/metrics`, `/alerts`, `/api/v1/users`, `/api/v1/deals` |
| Total requests / concurrency | `180` requests @ `6` workers |
| Throughput (RPS) | `192.8 req/s` (`0.93s` total) |
| Errors | `0` (`0.00%`) |
| Latency avg / p95 / max | `30.61 ms` / `56.48 ms` / `113.28 ms` |

## Outbox Job Queue Throughput & Memory

| Metric | Value |
|---|---|
| Enqueued / processed | `40` / `40` |
| Queue throughput | `58.5 jobs/s` (`0.68s`) |
| Peak traced Python allocation | `0.26 MB` |

## Metered AI Calls & Cost Projection

- Live `/metrics` `result.ai.calls_total` observed during offline run (`LLM_MODE=off`): `0`.
- Recorded `result.ai.cost_usd_total` observed from `/metrics`: `0` USD.
- Reference projection basis (`SYNTHETIC` estimate when primary cloud calls are enabled at `0.015` USD/call x `25` calls per deal): `0.3750` USD per full deal pass; actual provider tariffs remain `TO_BE_MAPPED` per bank contract.
