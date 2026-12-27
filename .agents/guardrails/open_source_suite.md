# Open-Source & Free-Tier Guardrail Suite Reference

Every tool below is open-source (MIT / Apache 2.0 / Open-Weights) or has a ₹0 developer free tier, mapped to where it fits without breaking the `< 50 ms` Gateway p95 budget.

## 1. Runtime & Agent Guardrail Frameworks

| Tool / Library | License | Latency Impact | Where to Use in Tomato AI | What It Solves |
| :--- | :--- | :--- | :--- | :--- |
| **Microsoft Presidio** (`presidio-analyzer` / `anonymizer`) | **MIT** | ~2–5 ms (with `spacy.blank("en")` + compiled regexes; heavier with `en_core_web_lg`) | `gateway_services/llm_gateway/security/` + `trace_pipeline/security/` | Phone, Email, custom **Aadhaar** (Verhoeff), **PAN**, and **Hindi PII** detection & redaction (`M5` + Bonus). |
| **Compiled Regex + `jsonschema`** | **MIT / Built-in** | `< 1 ms` | `gateway_services/llm_gateway/security/` | Instant Tier-1 Indian PII patterns + `json_schema` validation with 1-retry repair (`M5`). |
| **LLM Guard** (Protect AI) | **MIT** | `< 5–20 ms` (heuristic/regex scanners); higher if ML models run on CPU | Optional in `llm_gateway/security/` (light scanners) or `trace_pipeline/` | Composable input/output scanners for secrets, prompt injection patterns, and topic bans. |
| **Guardrails AI** (`guardrails-ai`) | **Apache 2.0** | Low for structural validators; adds 1 LLM round-trip only on repair | Optional in `connecting_services/refund_agent/` or `llm_gateway/` | Declarative schema/RAIL validators with automatic corrective re-prompting. |
| **NVIDIA NeMo Guardrails** | **Apache 2.0** | Low for Colang rules; moderate if invoking auxiliary LLM rails | `connecting_services/refund_agent/security/` (optional M8 dialog steering) | Keeps multi-turn customer agents inside approved refund dialog & tool-call rails. |
| **Llama Guard** (Meta) | **Llama Community License** | 50–300 ms (model inference) | **Off hot path only:** `backend/eval_runner/` or optional `refund_agent/` safety judge (e.g., via Groq free tier) | Semantic safety / jailbreak classification without slowing the `< 50 ms` Gateway hot path. |
| **Zod** | **MIT** | `< 1 ms` | `gateway_services/bff_zod_barrier/` & `frontend/` | Strict runtime TypeScript schema barrier between React UI and Python Control Plane. |

## 2. CI / Static Code & Supply-Chain Guardrails (Free & Open Source)
Run automatically in `.github/workflows/ci.yml`:
- **`bandit`** (`Apache 2.0`) — Python security anti-pattern scanner (detects SQL string formatting, hardcoded secrets, unsafe `eval`).
- **`pip-audit`** (`Apache 2.0`) & **`npm audit`** — Checks Python `requirements.txt` and Node `package.json` for known CVEs.
- **`gitleaks`** (`MIT`) — Prevents accidental commits of `GEMINI_API_KEY`, `GROQ_API_KEY`, or tokens to your public GitHub repo.
- **`ruff`** (`MIT`) & **`mypy`** (`MIT`) + **`tsc --noEmit`** — Enforces code hygiene and strict types across Python and TypeScript.
- **`.agents/skills/database-schema-validator/scripts/validate_schema.py`** — Guards `backend/datastores/postgres/init.sql` against unsafe DDL.

