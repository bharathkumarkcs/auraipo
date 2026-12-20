# Offline Models

Model weights are never committed to Git. Store offline models under the data folder (for example `OLLAMA_MODELS=<data root>/models`, `HF_HOME=<data root>/cache/hf`).

## Recommended Offline Tiers (DD-03, DD-04)
- Laptop `FAST` / `JUDGE`: `qwen2.5:1.5b-instruct`
- Laptop `EXTRACTION` / `REASONING`: `phi4-mini`
- Server / 8 GB+ free RAM: `qwen2.5:7b-instruct`
- Embeddings: `multilingual-e5-small` (optional `bge-m3`)

Run `python tools/bench_llm.py` to measure tokens/sec and memory on this machine.
