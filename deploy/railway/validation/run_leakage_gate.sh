#!/usr/bin/env bash
# PHASE G — leakage + filter-correctness gate (BLOCKING).
# STATUS: NOT YET EXECUTED. Run against the LIVE seeded Gateway+RAGFlow stack.
#
# Reuses the existing eval harness, which scores recall@k / MRR / nDCG /
# citation_precision / latency AND enforces the blocking gates:
#     leakage_rate == 0   AND   filter_correctness == 1.0
# (plus per-dimension tenant/workspace/visibility/sensitivity/lifecycle/
#  source_owner/product_scope leakage == 0). Non-zero exit == DO NOT SHIP.
#
# Single-KB (metadata isolation) mode:
#   RAGFLOW_BASE, RAGFLOW_API_TOKEN, KB_ID
# Multi-tenant mode:
#   TENANTS_FILE  (tenant_id -> {base_url, api_token, dataset_ids})
set -euo pipefail

OUT_DIR="${OUT_DIR:-reports/rag_quality/prod_gate_$(date -u +%Y%m%dT%H%M%SZ)}"

cd "$(dirname "$0")/../../../conqr_knowledge"

if [[ -n "${TENANTS_FILE:-}" ]]; then
  exec python -m conqr_knowledge.eval.run_baseline \
    --tenants-file "$TENANTS_FILE" \
    --output-dir "$OUT_DIR" \
    --fail-on-gates
else
  : "${RAGFLOW_BASE:?set RAGFLOW_BASE or TENANTS_FILE}"
  : "${RAGFLOW_API_TOKEN:?set RAGFLOW_API_TOKEN}"
  : "${KB_ID:?set KB_ID}"
  exec python -m conqr_knowledge.eval.run_baseline \
    --base-url "$RAGFLOW_BASE" --api-token "$RAGFLOW_API_TOKEN" --dataset-ids "$KB_ID" \
    --output-dir "$OUT_DIR" \
    --fail-on-gates
fi
