#!/usr/bin/env bash
set -euo pipefail

# Automated PostgreSQL + media backup for P16 CapStoneMgmt.
# Usage:
#   BACKUP_DIR=/var/backups/capstone ./scripts/backup.sh

BACKUP_DIR="${BACKUP_DIR:-/var/backups/capstone}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
PGHOST="${PGHOST:-localhost}"
PGPORT="${PGPORT:-5432}"
PGDATABASE="${PGDATABASE:-capstone}"
PGUSER="${PGUSER:-capstone}"
MEDIA_DIR="${MEDIA_DIR:-./media}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"

mkdir -p "${BACKUP_DIR}"

DB_DUMP_PATH="${BACKUP_DIR}/db_${PGDATABASE}_${TIMESTAMP}.dump"
MEDIA_TAR_PATH="${BACKUP_DIR}/media_${TIMESTAMP}.tar.gz"
MANIFEST_PATH="${BACKUP_DIR}/manifest_${TIMESTAMP}.sha256"

echo "[backup] Dumping PostgreSQL database '${PGDATABASE}' to ${DB_DUMP_PATH}"
pg_dump \
  --host="${PGHOST}" \
  --port="${PGPORT}" \
  --username="${PGUSER}" \
  --format=custom \
  --compress=9 \
  --file="${DB_DUMP_PATH}" \
  "${PGDATABASE}"

if [[ -d "${MEDIA_DIR}" ]]; then
  echo "[backup] Archiving media directory '${MEDIA_DIR}' to ${MEDIA_TAR_PATH}"
  tar -czf "${MEDIA_TAR_PATH}" -C "$(dirname "${MEDIA_DIR}")" "$(basename "${MEDIA_DIR}")"
else
  echo "[backup] Media directory '${MEDIA_DIR}' not found; skipping media archive."
fi

if command -v sha256sum >/dev/null 2>&1; then
  sha256sum "${BACKUP_DIR}/"*"${TIMESTAMP}"* > "${MANIFEST_PATH}"
fi

if [[ -n "${BACKUP_S3_BUCKET:-}" ]] && command -v aws >/dev/null 2>&1; then
  echo "[backup] Uploading archives to s3://${BACKUP_S3_BUCKET}/${TIMESTAMP}/"
  aws s3 cp "${DB_DUMP_PATH}" "s3://${BACKUP_S3_BUCKET}/${TIMESTAMP}/"
  [[ -f "${MEDIA_TAR_PATH}" ]] && aws s3 cp "${MEDIA_TAR_PATH}" "s3://${BACKUP_S3_BUCKET}/${TIMESTAMP}/"
  [[ -f "${MANIFEST_PATH}" ]] && aws s3 cp "${MANIFEST_PATH}" "s3://${BACKUP_S3_BUCKET}/${TIMESTAMP}/"
fi

echo "[backup] Pruning backups older than ${RETENTION_DAYS} days in ${BACKUP_DIR}"
find "${BACKUP_DIR}" -type f -mtime +"${RETENTION_DAYS}" -delete

echo "[backup] Completed successfully at ${TIMESTAMP}"

