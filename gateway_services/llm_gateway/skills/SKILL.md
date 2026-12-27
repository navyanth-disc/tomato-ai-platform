---
name: llm-gateway-hotpath
description: Rules for the <50ms p95 FastAPI LLM Gateway covering M1-M5, chaos hook, and XADD trace handoff.
---
# LLM Gateway Hot-Path Rules
1. `logic/`: Routing policies (`cheapest`, `fastest`, `best_quality`), A/B split (`ab_config`), 3-state Circuit Breaker (`CLOSED`/`OPEN`/`HALF-OPEN`), L1/L2 Semantic Cache isolation (`team_id`, tool/temp bypass).
2. `integration/`: Pre-heated `httpx.AsyncClient` adapters for Gemini & Groq (`stream_options.include_usage=True`, `finish_reason` normalization), Redis, and Qdrant.
3. `orchestration/`: FastAPI `lifespan` warm-up, `/v1/chat/completions` (`X-Accel-Buffering: no`), `/api/eval/*`, async G3 shadow dispatch (`shadow_config`), ending hot path at `redis.xadd("tomato:traces", ...)`.
4. `security/`: Indian PII scrubber (Phone, Email, Aadhaar, PAN, Hindi), `blocked_topics`, 1-retry JSON-Schema repair (`jsonschema`), RPM & INR `429` enforcement.
5. `harness/`: `X-Tomato-Chaos: fail-provider=<name>` handler + 50-stream latency test hooks.

