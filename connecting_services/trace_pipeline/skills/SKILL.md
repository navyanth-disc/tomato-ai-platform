---
name: async-trace-pipeline
description: Rules for the non-blocking Redis Streams -> OpenSearch trace consumer (M7).
---
# Async Trace Pipeline Rules
1. `logic/`: Trace document normalization, INR cost & latency helpers.
2. `integration/`: Redis Streams `XREADGROUP` consumer & OpenSearch bulk index client.
3. `orchestration/`: Infinite worker batch loop with `XACK` only after OpenSearch confirms persistence.
4. `security/`: Defensive second-pass PII verification before indexing into OpenSearch.
5. `harness/`: Pending-entry retry & stream replay test scripts.

