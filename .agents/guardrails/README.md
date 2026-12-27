# `.agents/guardrails/` — Agent & Platform Guardrails Registry

> **Mandatory Rule for All AI Agents & Developers:**
> Before writing, modifying, or upgrading code in any of the 4 buildings (`frontend/`, `gateway_services/`, `connecting_services/`, `backend/`), read the guardrail specs in this folder. Whenever a new guardrail is added or upgraded, update the files here **first** so every agent follows the same security & safety contract.

## Contents
- [building_guardrails.md](file:///Users/apple/Documents/TomatoAIplatform_theLLMgateway40teamshipon/.agents/guardrails/building_guardrails.md) — Internal guardrails inside each of the 4 buildings.
- [door_guardrails.md](file:///Users/apple/Documents/TomatoAIplatform_theLLMgateway40teamshipon/.agents/guardrails/door_guardrails.md) — Boundary checks enforced when crossing doors between buildings.
- [open_source_suite.md](file:///Users/apple/Documents/TomatoAIplatform_theLLMgateway40teamshipon/.agents/guardrails/open_source_suite.md) — Free-tier & open-source guardrail tools (MIT / Apache 2.0) mapped to hot-path latency budgets.

## How to Upgrade or Modify a Guardrail
1. Identify whether the change affects a **Building** (`building_guardrails.md`), a **Boundary Door** (`door_guardrails.md`), or a **Tool/Library** (`open_source_suite.md`).
2. Verify it does **not** push `gateway_services/llm_gateway/` p95 overhead past **`< 50 ms`** (heavy classifiers belong in `connecting_services/trace_pipeline/`, `connecting_services/refund_agent/`, or `backend/eval_runner/`).
3. Update the markdown spec here, implement the check in the target service's `security/` folder, and add a regression test in its `harness/` folder (plus `.github/workflows/ci.yml` if static).

