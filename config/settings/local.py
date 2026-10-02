"""Local development settings."""

import os
import socket

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "0.0.0.0", "testserver"]
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Support existing seed demo hashes while keeping PBKDF2 standard
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
    "django.contrib.auth.hashers.MD5PasswordHasher",
]


def _is_redis_available(host: str = "localhost", port: int = 6379) -> bool:
    try:
        s = socket.create_connection((host, port), timeout=0.2)
        s.close()
        return True
    except OSError:
        return False


# Fall back to high-performance local memory cache if local Redis daemon is not running
if not _is_redis_available():
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "local-dev-cache",
        }
    }

# Fall back to turnkey SQLite demo database when DATABASE_URL is not set and no .env exists
if "DATABASE_URL" not in os.environ and not (BASE_DIR / ".env").exists():  # noqa: F405
    DATABASES = {  # noqa: F405
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "trial_db.sqlite3",  # noqa: F405
        }
    }

# Disable mandatory TOTP MFA during local development for easy turnkey login
MFA_ENFORCE_ADMIN = False


