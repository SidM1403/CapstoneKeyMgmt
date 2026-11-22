#!/usr/bin/env bash
set -euo pipefail

# Restore PostgreSQL dump (and optional media archive) for P16 CapStoneMgmt.
# Usage:
#   ./scripts/restore.sh /var/backups/capstone/db_capstone_20261112T000000Z.dump [/var/backups/capstone/media_20261112T000000Z.tar.gz]

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <db_dump_path> [media_tar_path]" >&2
  exit 1
fi

DB_DUMP_PATH="$1"
MEDIA_TAR_PATH="${2:-}"

PGHOST="${PGHOST:-localhost}"
PGPORT="${PGPORT:-5432}"
PGDATABASE="${PGDATABASE:-capstone}"
PGUSER="${PGUSER:-capstone}"
MEDIA_PARENT_DIR="${MEDIA_PARENT_DIR:-.}"

if [[ ! -f "${DB_DUMP_PATH}" ]]; then
  echo "[restore] Error: dump file not found: ${DB_DUMP_PATH}" >&2
  exit 1
fi

echo "[restore] Restoring database '${PGDATABASE}' from ${DB_DUMP_PATH}"
pg_restore \
  --host="${PGHOST}" \
  --port="${PGPORT}" \
  --username="${PGUSER}" \
  --dbname="${PGDATABASE}" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  "${DB_DUMP_PATH}"

if [[ -n "${MEDIA_TAR_PATH}" ]]; then
  if [[ ! -f "${MEDIA_TAR_PATH}" ]]; then
    echo "[restore] Error: media archive not found: ${MEDIA_TAR_PATH}" >&2
    exit 1
  fi
  echo "[restore] Extracting media archive ${MEDIA_TAR_PATH} into ${MEDIA_PARENT_DIR}"
  mkdir -p "${MEDIA_PARENT_DIR}"
  tar -xzf "${MEDIA_TAR_PATH}" -C "${MEDIA_PARENT_DIR}"
fi

echo "[restore] Verification query:"
psql --host="${PGHOST}" --port="${PGPORT}" --username="${PGUSER}" --dbname="${PGDATABASE}" \
  -c "SELECT COUNT(*) AS user_count FROM accounts_user;"

echo "[restore] Restore completed cleanly."

