"""
[ZONE: backend | LAYER: logic] backend/eval_runner/logic/scoring.py
Role: Accuracy (RAGAS + deterministic token overlap), latency percentiles, and INR cost scoring.
Pre-Flow (Upstream): Collected prompt/model outputs and latencies from eval_runner/orchestration/runner.py.
Functional Flow (This File): Computes per-model INR cost, p50/p95 latency percentiles, and RAGAS or deterministic token-F1 accuracy scores.
Post-Flow (Downstream): Aggregated scorecard JSON written back to Postgres eval_runs by runner.py.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List

PRICING_INR_PER_1M: Dict[str, Dict[str, float]] = {
    "gemini-2.5-flash": {"input": 12.5, "output": 50.0},
    "gemini-2.5-pro": {"input": 105.0, "output": 420.0},
    "llama-3.1-8b-instant": {"input": 4.2, "output": 6.7},
    "llama-3.3-70b-versatile": {"input": 49.5, "output": 66.5},
}


def compute_cost_inr(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    rates = PRICING_INR_PER_1M.get(model, {"input": 15.0, "output": 60.0})
    return round(
        (prompt_tokens / 1_000_000.0) * rates["input"]
        + (completion_tokens / 1_000_000.0) * rates["output"],
        6,
    )


def percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 2)


def token_f1_score(prediction: str, reference: str) -> float:
    pred_toks = set(re.findall(r"\w+", prediction.lower()))
    ref_toks = set(re.findall(r"\w+", reference.lower()))
    if not pred_toks or not ref_toks:
        return 0.0
    common = len(pred_toks & ref_toks)
    if common == 0:
        return 0.0
    prec = common / len(pred_toks)
    rec = common / len(ref_toks)
    return round(2 * prec * rec / (prec + rec), 4)


async def score_with_ragas_or_fallback(samples: List[Dict[str, str]]) -> Dict[str, Any]:
    f1_scores = [token_f1_score(s["answer"], s["ground_truth"]) for s in samples]
    avg_f1 = round(sum(f1_scores) / max(1, len(f1_scores)), 4)

    if os.getenv("ENABLE_RAGAS_JUDGE", "false").lower() == "true" and os.getenv("OPENAI_API_KEY"):
        try:
            from datasets import Dataset
            from ragas import evaluate
            from ragas.metrics import answer_correctness, answer_similarity

            ds = Dataset.from_dict(
                {
                    "question": [s["question"] for s in samples],
                    "answer": [s["answer"] for s in samples],
                    "ground_truth": [s["ground_truth"] for s in samples],
                }
            )
            result = evaluate(ds, metrics=[answer_correctness, answer_similarity])
            return {
                "scorer": "ragas",
                "accuracy": round(float(result["answer_correctness"]), 4),
                "semantic_similarity": round(float(result["answer_similarity"]), 4),
                "token_f1": avg_f1,
            }
        except Exception as exc:
            return {"scorer": "deterministic_fallback", "accuracy": avg_f1, "note": str(exc)[:120]}

    return {"scorer": "deterministic_f1", "accuracy": avg_f1}

