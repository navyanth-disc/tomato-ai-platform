# `gateway_services/llm_gateway/` — Hot-Path FastAPI Gateway (`:8000`)

- `security/guardrails.py`: SHA-256 key hash, Redis sliding-window RPM (`429`), INR/token budgets, Indian+Hindi PII redaction, `blocked_topics`, `jsonschema` validation.
- `logic/routing_and_cache.py`: `cheapest`/`fastest`/`best_quality` routing, `"model": "auto"`, A/B split, `X-Tomato-Chaos`, 3-state Circuit Breaker, L1 cache keys & `tools`/temp bypass.
- `integration/providers_and_stores.py`: Pre-heated Gemini/Groq `httpx` adapters (`include_usage`, tool-call `finish_reason` fix) & Qdrant `team_id`-isolated cache.
- `integration/memory_redis.py`: In-memory Redis shim for standalone local demo/testing.
- `orchestration/app.py` & `visualizer.py`: `lifespan` pre-heat, `/v1/chat/completions`, `/api/eval/*`, G3 shadow clone, `XADD` exit, and live `/visualize`.

