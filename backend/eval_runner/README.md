# `backend/eval_runner/` — Offline RAGAS Prompt & Model Lab

- `security/guard.py`: Bounds dataset items (`MAX_EVAL_ITEMS=50`) and renders templates via `SandboxedEnvironment`.
- `logic/scoring.py`: Computes RAGAS (`answer_correctness`, `answer_similarity`) with deterministic token-F1 fallback, `p50`/`p95` latency, and INR cost.
- `integration/gateway_client.py`: Executes candidate `(prompt v1 vs v2) × (model A vs B)` runs strictly through `edge-nginx/v1`.
- `orchestration/runner.py`: Background worker polling `tomato:eval_queue`.

