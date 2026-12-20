"""Benchmark offline LLM tiers via Ollama (tokens/sec and memory) and write reports/bench/llm_bench.json."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "bench" / "llm_bench.json"

DEFAULT_TIERS = {
    "FAST_JUDGE": "qwen2.5:1.5b-instruct",
    "EXTRACTION_REASONING": "phi4-mini",
    "SERVER_7B": "qwen2.5:7b-instruct",
}


def _check_ollama(base_url: str) -> list[str] | None:
    try:
        with urllib.request.urlopen(f"{base_url}/api/tags", timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return [m.get("name", "") for m in data.get("models", [])]
    except (urllib.error.URLError, TimeoutError, OSError):
        return None


def _bench_model(base_url: str, model: str) -> dict[str, object]:
    payload = json.dumps(
        {
            "model": model,
            "prompt": "Extract Revenue from Operations: FY26 = 3,626.48 INR million. Reply in 10 words.",
            "stream": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    elapsed = time.perf_counter() - t0
    eval_count = int(data.get("eval_count", 0))
    eval_duration_ns = int(data.get("eval_duration", 0))
    tps = (eval_count / (eval_duration_ns / 1e9)) if eval_duration_ns > 0 else 0.0
    return {
        "model": model,
        "status": "measured",
        "tokens": eval_count,
        "elapsed_s": round(elapsed, 3),
        "tokens_per_sec": round(tps, 2),
    }


def main() -> int:
    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    installed = _check_ollama(base_url)

    results: dict[str, object] = {
        "ollama_base_url": base_url,
        "ollama_reachable": installed is not None,
        "tiers": {},
    }

    tiers_out: dict[str, object] = {}
    if installed is None:
        for tier, model in DEFAULT_TIERS.items():
            tiers_out[tier] = {
                "model": model,
                "status": "not_measured",
                "reason": "Ollama daemon not reachable at OLLAMA_BASE_URL",
            }
    else:
        for tier, model in DEFAULT_TIERS.items():
            if any(m.startswith(model.split(":")[0]) for m in installed):
                tiers_out[tier] = _bench_model(base_url, model)
            else:
                tiers_out[tier] = {
                    "model": model,
                    "status": "not_measured",
                    "reason": "Model not pulled in Ollama",
                }
    results["tiers"] = tiers_out

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
