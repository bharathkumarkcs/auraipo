# Offline Models

Model weights are never committed to Git. Store all offline models on drive D: (`OLLAMA_MODELS=D:\aura-ipo-data\models`, `HF_HOME=D:\aura-ipo-data\cache\hf`).

## Recommended Offline Tiers (DD-03, DD-04)
- Laptop `FAST` / `JUDGE`: `qwen2.5:1.5b-instruct`
- Laptop `EXTRACTION` / `REASONING`: `phi4-mini`
- Server / 8 GB+ free RAM: `qwen2.5:7b-instruct`
- Embeddings: `multilingual-e5-small` (optional `bge-m3`)

Run `python tools/bench_llm.py` to measure tokens/sec and memory on this machine.
