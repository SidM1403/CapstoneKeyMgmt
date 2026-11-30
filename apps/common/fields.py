"""Field-level symmetric encryption utilities backed by Fernet."""

import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models

ENCRYPTED_PREFIX = "enc::"


def _get_fernet() -> Fernet:
    configured = getattr(settings, "FIELD_ENCRYPTION_KEY", "")
    if configured:
        key_bytes = configured.encode("utf-8")
        return Fernet(key_bytes)

    settings_module = settings.SETTINGS_MODULE or os.environ.get("DJANGO_SETTINGS_MODULE", "")
    secret_key = getattr(settings, "SECRET_KEY", "")
    if (
        not settings.DEBUG
        and "test" not in settings_module
        and secret_key in ("", "insecure-build-only-key")
    ):
        raise ImproperlyConfigured(
            "FIELD_ENCRYPTION_KEY or a secure SECRET_KEY must be set in production."
        )

    digest = hashlib.sha256(secret_key.encode("utf-8")).digest()
    derived_key = base64.urlsafe_b64encode(digest)
    return Fernet(derived_key)


def encrypt_value(value: str | None) -> str | None:
    """Encrypts a plaintext string if non-empty and not already encrypted."""
    if value in (None, ""):
        return value
    if value.startswith(ENCRYPTED_PREFIX):
        return value
    token = _get_fernet().encrypt(value.encode("utf-8")).decode("ascii")
    return f"{ENCRYPTED_PREFIX}{token}"


def decrypt_value(value: str | None) -> str | None:
    """Decrypts an encrypted field string."""
    if value in (None, "") or not isinstance(value, str):
        return value
    if not value.startswith(ENCRYPTED_PREFIX):
        return value
    token = value[len(ENCRYPTED_PREFIX) :].encode("ascii")
    try:
        return _get_fernet().decrypt(token).decode("utf-8")
    except InvalidToken:
        return ""


class EncryptedTextField(models.TextField):
    """TextField that transparently encrypts at rest and decrypts on read."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return encrypt_value(value)

    def from_db_value(self, value, expression, connection):
        return decrypt_value(value)

    def to_python(self, value):
        value = super().to_python(value)
        return decrypt_value(value)


class EncryptedCharField(models.CharField):
    """CharField that transparently encrypts at rest and decrypts on read."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return encrypt_value(value)

    def from_db_value(self, value, expression, connection):
        return decrypt_value(value)

    def to_python(self, value):
        value = super().to_python(value)
        return decrypt_value(value)
