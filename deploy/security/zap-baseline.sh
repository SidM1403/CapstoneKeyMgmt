#!/usr/bin/env bash
set -euo pipefail

# OWASP ZAP Baseline DAST scan against running CapStoneMgmt staging/prod target.
# Usage:
#   TARGET_URL=http://host.docker.internal:8000 ./deploy/security/zap-baseline.sh

TARGET_URL="${TARGET_URL:-http://localhost:8000}"
REPORT_DIR="${REPORT_DIR:-./artifacts/security}"
REPORT_HTML="${REPORT_HTML:-zap-baseline-report.html}"
REPORT_JSON="${REPORT_JSON:-zap-baseline-report.json}"

mkdir -p "${REPORT_DIR}"

echo "[zap] Running OWASP ZAP baseline scan against ${TARGET_URL}"
docker run --rm \
  -v "$(pwd)/${REPORT_DIR}:/zap/wrk/:rw" \
  ghcr.io/zaproxy/zaproxy:stable \
  zap-baseline.py \
  -t "${TARGET_URL}" \
  -r "${REPORT_HTML}" \
  -J "${REPORT_JSON}" \
  -I

echo "[zap] Reports written to ${REPORT_DIR}/${REPORT_HTML} and ${REPORT_DIR}/${REPORT_JSON}"

