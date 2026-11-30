"""Base Django settings for P16 Capstone & Sponsored Project Management Platform."""

from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CSRF_TRUSTED_ORIGINS=(list, []),
    USE_S3_STORAGE=(bool, False),
    RATELIMIT_ENABLE=(bool, True),
    MFA_ENFORCE_ADMIN=(bool, True),
    LOG_LEVEL=(str, "INFO"),
)

env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(env_file)

SECRET_KEY = env("SECRET_KEY", default=env("DJANGO_SECRET_KEY", default="insecure-build-only-key"))
DEBUG = env("DJANGO_DEBUG")

# Resolve allowed hosts from ALLOWED_HOSTS or DJANGO_ALLOWED_HOSTS (always include onrender.com)
_raw_hosts = env("ALLOWED_HOSTS", default=None) or env("DJANGO_ALLOWED_HOSTS", default=["*"])
if isinstance(_raw_hosts, str):
    ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(",") if h.strip()]
elif isinstance(_raw_hosts, (list, tuple)):
    ALLOWED_HOSTS = list(_raw_hosts)
else:
    ALLOWED_HOSTS = ["*"]

if "*" not in ALLOWED_HOSTS:
    if ".onrender.com" not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(".onrender.com")
    if "keystone-capstone-platform.onrender.com" not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append("keystone-capstone-platform.onrender.com")
    if "localhost" not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append("localhost")
    if "127.0.0.1" not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append("127.0.0.1")

_raw_csrf = env(
    "CSRF_TRUSTED_ORIGINS",
    default=["https://*.onrender.com", "https://keystone-capstone-platform.onrender.com"],
)
if isinstance(_raw_csrf, str):
    CSRF_TRUSTED_ORIGINS = [c.strip() for c in _raw_csrf.split(",") if c.strip()]
elif isinstance(_raw_csrf, (list, tuple)):
    CSRF_TRUSTED_ORIGINS = list(_raw_csrf)
else:
    CSRF_TRUSTED_ORIGINS = ["https://*.onrender.com"]

if "https://*.onrender.com" not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append("https://*.onrender.com")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.postgres",
    # Third-party
    "rest_framework",
    "drf_spectacular",
    "django_celery_beat",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "allauth",
    "allauth.account",
    # Local apps
    "apps.common.apps.CommonConfig",
    "apps.accounts.apps.AccountsConfig",
    "apps.sponsors.apps.SponsorsConfig",
    "apps.problems.apps.ProblemsConfig",
    "apps.teams.apps.TeamsConfig",
    "apps.allocations.apps.AllocationsConfig",
    "apps.milestones.apps.MilestonesConfig",
    "apps.supervision.apps.SupervisionConfig",
    "apps.similarity.apps.SimilarityConfig",
    "apps.evaluations.apps.EvaluationsConfig",
    "apps.archive.apps.ArchiveConfig",
    "apps.dashboards.apps.DashboardsConfig",
]

AUTH_USER_MODEL = "accounts.CustomUser"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:dashboard"
LOGOUT_REDIRECT_URL = "home"

SITE_ID = 1

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "apps.common.middleware.InstitutionMiddleware",
    "apps.common.middleware.AdminCoordinatorMFAMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.i18n",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# Database (PostgreSQL 16 default via DATABASE_URL)
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgres://capstone:capstone_dev_pw@localhost:5432/capstone_db",
    )
}
DATABASES["default"]["CONN_MAX_AGE"] = 60

# Cache: Use Redis when REDIS_URL is explicitly set; otherwise fall back safely to in-memory cache
REDIS_URL = env("REDIS_URL", default="")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "keystone-default-cache",
        }
    }

# Celery
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/2")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
CELERY_BEAT_SCHEDULER = "django_celery_beat.schedulers:DatabaseScheduler"
CELERY_BEAT_SCHEDULE = {
    "mark-overdue-milestones-daily": {
        "task": "apps.milestones.tasks.mark_overdue_milestones",
        "schedule": crontab(hour=1, minute=0),
    },
}

# Similarity & plagiarism checks
SIMILARITY_PROVIDER = env("SIMILARITY_PROVIDER", default="builtin")
SIMILARITY_DEFAULT_THRESHOLD = env("SIMILARITY_DEFAULT_THRESHOLD", default="25.00")
JPLAG_JAR_PATH = env("JPLAG_JAR_PATH", default="")
MOSS_USER_ID = env("MOSS_USER_ID", default="")
SIMILARITY_RUNNER_TIMEOUT = env.int("SIMILARITY_RUNNER_TIMEOUT", default=120)

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

ACCOUNT_EMAIL_VERIFICATION = "optional"
ACCOUNT_LOGOUT_ON_GET = False

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Internationalization
LANGUAGE_CODE = "en"
LANGUAGES = [
    ("en", "English"),
    ("hi", "Hindi"),
    ("pa", "Punjabi"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

USE_S3_STORAGE = env("USE_S3_STORAGE")
if USE_S3_STORAGE:
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "access_key": env("AWS_ACCESS_KEY_ID"),
            "secret_key": env("AWS_SECRET_ACCESS_KEY"),
            "bucket_name": env("AWS_STORAGE_BUCKET_NAME"),
            "region_name": env("AWS_S3_REGION_NAME", default="us-east-1"),
            "endpoint_url": env("AWS_S3_ENDPOINT_URL", default=None) or None,
            "custom_domain": env("AWS_S3_CUSTOM_DOMAIN", default=None) or None,
            "default_acl": "private",
            "querystring_auth": True,
            "querystring_expire": 300,
        },
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
FORMS_URLFIELD_ASSUME_HTTPS = True

# DRF & OpenAPI
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "P16 Capstone & Sponsored Project Management API",
    "DESCRIPTION": "REST API for capstone lifecycle, allocation, milestones, and evaluations.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Security defaults
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True

RATELIMIT_ENABLE = env("RATELIMIT_ENABLE")
MFA_ENFORCE_ADMIN = env("MFA_ENFORCE_ADMIN")
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default="")

# Email
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="noreply@capstone.local")

# Logging (Structured JSON with PII/secret scrubbing)
LOG_LEVEL = env("LOG_LEVEL")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "scrub_sensitive": {
            "()": "apps.common.logging.SensitiveDataFilter",
        },
    },
    "formatters": {
        "json": {
            "()": "apps.common.logging.JsonFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["scrub_sensitive"],
        },
    },
    "root": {
        "handlers": ["console"],
        "level": LOG_LEVEL,
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": LOG_LEVEL,
            "propagate": False,
        },
    },
}

# Optional Sentry
SENTRY_DSN = env("SENTRY_DSN", default="")
if SENTRY_DSN:
    import sentry_sdk

    sentry_sdk.init(dsn=SENTRY_DSN, send_default_pii=False)
