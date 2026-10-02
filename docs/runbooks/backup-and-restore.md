# Backup & Restore Runbook (`P16 CapStoneMgmt`)

## Recovery Objectives
- **RPO (Recovery Point Objective):** <= 24 hours (daily automated `pg_dump` + media tarballs; customizable via cron/S3 replication).
- **RTO (Recovery Time Objective):** <= 30 minutes for full PostgreSQL + media recovery.

## Automated Backup (`scripts/backup.sh`)
`scripts/backup.sh` executes:
1. Custom-compressed PostgreSQL dump (`pg_dump --format=custom --compress=9`).
2. `tar.gz` archive of uploaded deliverables, sponsorship agreements, final reports, and similarity JSON artifacts (`MEDIA_DIR`).
3. SHA-256 checksum manifest generation (`manifest_<timestamp>.sha256`).
4. Optional upload to `s3://$BACKUP_S3_BUCKET/<timestamp>/` when AWS CLI & bucket name are set.
5. Local retention pruning older than `RETENTION_DAYS` (default `14`).

Example nightly cron entry (`02:00 UTC`):
```cron
0 2 * * * PGHOST=127.0.0.1 PGUSER=capstone PGDATABASE=capstone_db BACKUP_DIR=/var/backups/capstone /opt/capstone/scripts/backup.sh >> /var/log/capstone_backup.log 2>&1
```

## Restore & Verification (`scripts/restore.sh`)
1. Quiesce application writes (`docker compose -f docker-compose.prod.yml stop web worker beat`).
2. Verify SHA-256 checksum against the manifest before restoring:
   ```bash
   sha256sum -c /var/backups/capstone/manifest_20261112T020000Z.sha256
   ```
3. Run the restore script:
   ```bash
   PGHOST=127.0.0.1 PGUSER=capstone PGDATABASE=capstone_db \
     ./scripts/restore.sh \
       /var/backups/capstone/db_capstone_db_20261112T020000Z.dump \
       /var/backups/capstone/media_20261112T020000Z.tar.gz
   ```
4. Run post-restore sanity verification:
   ```bash
   docker compose -f docker-compose.prod.yml up -d
   docker compose -f docker-compose.prod.yml exec web python manage.py check
   curl -fsS http://127.0.0.1:8000/ready/
   ```

