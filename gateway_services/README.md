# Zone 2: `gateway_services/` (The Security Gate & Smart Traffic Cop)

## Plain-English Purpose
Nothing enters Tomato's backend or reaches an LLM provider without passing through `gateway_services/`. Think of it as three guards standing at the front door:

1. **`edge_nginx/` (The Outer Gate — Port 80):**
   - Hides every internal container port (`control_plane`, `postgres`, `redis`, `qdrant`, `opensearch`).
   - Blocks `/internal/*` (`403`) so product teams & agents cannot poke admin portals.
   - Turns off buffering (`proxy_buffering off`) on `/v1/*` so streamed AI words arrive instantaneously.

2. **`bff_zod_barrier/` (The Form Inspector — TypeScript + Zod + CORS):**
   - Sits strictly between `frontend/` and `backend/control_plane/`.
   - Uses **Zod** to check every JSON field going from browser -> backend and backend -> browser.
   - Attaches `X-Internal-Admin-Token` server-side so secrets never exist in the browser.

3. **`llm_gateway/` (The Smart AI Router — FastAPI Hot Path `< 50 ms`):**
   - OpenAI-compatible `POST /v1/chat/completions` (SSE streaming, `tools`, `"model": "auto"`).
   - Avoids calling unnecessary or broken LLMs via:
     - **L1 Redis + L2 Qdrant Semantic Cache** (repeated questions cost ₹0).
     - **RPM & ₹ Budget Checks** (stops overuse with `429` before calling an LLM).
     - **PII & Topic Guardrails** (scrubs Phone, Email, Aadhaar, PAN, Hindi PII before provider & logs; 1-shot JSON repair retry).
     - **Policy Router + Circuit Breaker + Chaos Hook** (`cheapest`, `fastest`, `best_quality`; automatic fallback on `429`/`5xx`/timeout/`X-Tomato-Chaos`).

