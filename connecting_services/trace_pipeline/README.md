# `connecting_services/trace_pipeline/` — Async Trace Consumer (`M7`)

- `security/scrubber.py`: Defensive second-pass PII check before OpenSearch writes.
- `logic/transform.py`: Converts Redis Stream string entries into typed `tomato-traces` documents.
- `integration/stores.py`: Creates OpenSearch index (`traces_mapping.json`), bulk-indexes traces, and syncs live INR/token deltas to Postgres.
- `orchestration/worker.py`: `XREADGROUP` batch loop (`trace-workers`) calling `XACK` only after confirmed persistence.

