# Deployment & Rollback Runbook (`P16 CapStoneMgmt`)

## Architecture Topology (Production)
`deploy/` + `docker-compose.prod.yml` runs:
- **Nginx (`nginx:1.27-alpine`)**: TLS 1.2/1.3 termination, security headers (HSTS, CSP, `X-Frame-Options: DENY`), static caching, Gunicorn upstream proxy.
- **Gunicorn (`web`)**: 4 workers x 2 threads serving WSGI (`config.wsgi:application`) under `DJANGO_SETTINGS_MODULE=config.settings.production`.
- **PgBouncer (`pgbouncer`)**: Transaction-mode connection pooling (`max_client_conn = 200`, `default_pool_size = 25`) fronting PostgreSQL 16 (`db`).
- **PostgreSQL 16 (`db`)** & **Redis 7 (`redis`)**: Primary relational/FTS/JSONB store + cache/Celery broker.
- **Celery (`worker`, `beat`)**: Async similarity scanning, scheduled overdue milestone detection, notifications.

## Pre-Deployment Checklist
1. Populate `.env` with production values (`DJANGO_SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `POSTGRES_PASSWORD`). Reference `docs/env-vars.md`.
2. Create `deploy/pgbouncer/userlist.txt` from `deploy/pgbouncer/userlist.txt.example` with SCRAM/MD5 credentials matching `POSTGRES_USER` and `POSTGRES_PASSWORD`.
3. Provision TLS certificates at `deploy/nginx/certs/fullchain.pem` and `deploy/nginx/certs/privkey.pem`.
4. Confirm migrations and system checks cleanly:
   ```bash
   docker compose -f docker-compose.prod.yml run --rm web python manage.py check --deploy
   docker compose -f docker-compose.prod.yml run --rm web python manage.py makemigrations --check --dry-run
   ```

## Zero-Downtime Deployment Steps
1. Take a pre-release snapshot via `./scripts/backup.sh`.
2. Pull/build the new container image:
   ```bash
   docker compose -f docker-compose.prod.yml build web worker beat
   ```
3. Run additive database migrations before rotating web/worker traffic:
   ```bash
   docker compose -f docker-compose.prod.yml run --rm web python manage.py migrate --noinput
   docker compose -f docker-compose.prod.yml run --rm web python manage.py collectstatic --noinput
   ```
4. Roll out services and verify health/readiness probes:
   ```bash
   docker compose -f docker-compose.prod.yml up -d
   curl -fsS https://your-domain.example/health/
   curl -fsS https://your-domain.example/ready/
   ```

## Rollback Procedure
1. Stop incoming workers cleanly and restore previous container tag:
   ```bash
   docker compose -f docker-compose.prod.yml stop web worker beat
   ```
2. If the release included backward-incompatible schema changes, revert migration target (`python manage.py migrate <app> <previous_migration>`) or restore pre-release dump using `docs/runbooks/backup-and-restore.md`.
3. Bring previous image version up and confirm `GET /ready/` returns `200 {"status": "ok"}`.

