# Environment Variable Reference

| Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `DJANGO_SETTINGS_MODULE` | Yes | `config.settings.local` | Settings module (`local`, `test`, `production`) |
| `DJANGO_SECRET_KEY` | Yes (Prod) | `insecure-build-only-key` | Django cryptographic secret key |
| `DJANGO_DEBUG` | No | `False` | Enable Django debug mode (must be `False` in prod) |
| `DJANGO_ALLOWED_HOSTS` | Yes (Prod) | `localhost,127.0.0.1` | Comma-separated allowed hostnames |
| `CSRF_TRUSTED_ORIGINS` | Yes (Prod) | `""` | Comma-separated trusted HTTPS origins |
| `DATABASE_URL` | Yes | `postgres://...` | PostgreSQL 16 connection URI |
| `REDIS_URL` | Yes | `redis://localhost:6379/0` | Redis URL for Django cache |
| `CELERY_BROKER_URL` | Yes | `redis://localhost:6379/1` | Redis URL for Celery broker |
| `CELERY_RESULT_BACKEND` | Yes | `redis://localhost:6379/2` | Redis URL for Celery result backend |
| `USE_S3_STORAGE` | No | `False` | Enable `django-storages` S3/MinIO storage backend |
| `AWS_ACCESS_KEY_ID` | If S3 | `minioadmin` | S3/MinIO access key |
| `AWS_SECRET_ACCESS_KEY` | If S3 | `minioadmin123` | S3/MinIO secret key |
| `AWS_STORAGE_BUCKET_NAME` | If S3 | `capstone-deliverables` | Bucket name for uploads & reports |
| `AWS_S3_ENDPOINT_URL` | Optional | `http://minio:9000` | Custom S3 endpoint for MinIO/R2 |
| `FIELD_ENCRYPTION_KEY` | Yes (Prod) | `""` | 32-byte URL-safe base64 Fernet key |
| `RATELIMIT_ENABLE` | No | `True` | Toggle `django-ratelimit` protection |
| `MFA_ENFORCE_ADMIN` | No | `True` | Enforce TOTP MFA on Admin/Coordinator roles |
| `LOG_LEVEL` | No | `INFO` | Python root log level |
| `SENTRY_DSN` | Optional | `""` | Sentry DSN for production error tracking |

