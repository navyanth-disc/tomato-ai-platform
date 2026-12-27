# Future Implementation Roadmap — Precision System-1 & Simulation Sandbox

## 1. Calibrated System-1 Precision Wrapper (Around `gateway_services/`)
While our current v1 platform uses deterministic rules + fast ONNX/Presidio + offline RAGAS System-2 judges, a future v2 upgrade wraps the gateway in a **calibrated System-1 precision model** (a small, fast, confidence-calibrated classifier/router):
- **Cost Reduction:** Predicts query difficulty before routing—sending simple queries to ultra-cheap models (`llama-3.1-8b-instant`) and escalating only genuinely complex queries to frontier models (`gemini-2.5-pro`).
- **Precision Security & Scoring:** Computes calibrated confidence scores for prompt injection, topic drift, and semantic cache match quality instead of static thresholds alone.
- **Latency Discipline:** Deployed as a quantized ONNX/TensorRT sidecar so System-1 inference stays within the `< 50 ms` p95 gateway budget.

## 2. Adversarial Simulation Sandbox
Before promoting any System-1 model, prompt version, or routing policy to production:
- **Mock-Break Sandbox:** Replays anonymized OpenSearch production traces against synthetic chaos (`429` storms, latency spikes, malformed tool arguments, adversarial PII/Hindi jailbreaks).
- **Automated Resilience Gate:** Measures fallback survival rate, calibrated accuracy, and `₹` cost variance before promotion—making the platform self-verifying, flexible, and cost-predictable at 10x–100x scale.

## 3. Cloud Infrastructure & Protocol Upgrades
- **Terraform (`infra/terraform/`):** Reproducible IaC modules (`terraform fmt`, `terraform validate` in GitHub Actions) for zero-bill Oracle Always Free / GCP Cloud Run + Cloud SQL + Memorystore deployments.
- **MCP OAuth 2.1:** Upgrade `connecting_services/mcp_analytics/` from shared `X-Internal-Admin-Token` to full OAuth 2.1 + PKCE + RFC 9728 metadata discovery for multi-tenant external MCP clients.

