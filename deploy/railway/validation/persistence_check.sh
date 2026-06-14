#!/usr/bin/env bash
# PHASE H — persistence smoke. STATUS: NOT YET EXECUTED.
# Runs the Gateway REST validation, then prompts a restart/redeploy of a stateful
# service, then re-runs — proving indexed data + retrieval survive. Full DR
# (backup -> restore into a fresh environment, reindex from source of truth) is
# documented in BACKUP_RESTORE_RUNBOOK.md.
set -euo pipefail
HERE="$(dirname "$0")"

echo "== BEFORE restart =="
python "$HERE/validate_gateway_rest.py"

cat <<'EOF'

ACTION REQUIRED (manual, then press Enter):
  railway redeploy --service elasticsearch     # and/or mysql / redis (no minio: object storage is Backblaze B2)
  # wait until ragflow-api /v1/health/ready is green again
EOF
read -r _

echo "== AFTER restart =="
python "$HERE/validate_gateway_rest.py"

# Object-storage persistence: the raw file lives in Backblaze B2 (not Railway),
# so it MUST survive any Railway redeploy. Verify the known object still exists.
if [[ -n "${S3_VERIFY_KEY:-}" ]]; then
  echo "== B2 object survival =="
  python "$HERE/validate_backblaze_storage.py"
fi
echo "If both runs PASS with identical retrieval results (and the B2 object is"
echo "still present), persistence holds across restart/redeploy."
