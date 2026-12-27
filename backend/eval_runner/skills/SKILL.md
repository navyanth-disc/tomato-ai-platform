---
name: offline-ragas-eval-runner
description: Rules for offline Prompt v1 vs v2 x 2 Models evaluation using RAGAS (M6).
---
# Offline Eval Runner Rules
1. Keep `ragas` and `datasets` isolated here—never import them in `gateway_services/`.
2. `logic/`: Accuracy (RAGAS `AnswerCorrectness`/`SemanticSimilarity` + deterministic JSON checks), p50/p95 latency, and INR cost calculation.
3. `integration/`: Executes candidate prompts/models through `gateway_services` and saves comparison matrices to Postgres `eval_runs`.
4. `orchestration/`: Background eval job runner.
5. `security/`: Bound max dataset size / eval spend per run to avoid free-tier quota exhaustion.

