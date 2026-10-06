"""Tests for health probes, logging filter, and base UI shell."""

import logging
from unittest.mock import patch

import pytest
from django.test import override_settings
from django.urls import reverse

from apps.common.logging import SensitiveDataFilter


@pytest.mark.django_db
def test_health_endpoint_returns_200(client):
    response = client.get(reverse("health"))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_ready_endpoint_returns_200_when_healthy(client):
    response = client.get(reverse("ready"))
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["checks"] == {"database": "ok", "cache": "ok"}


@pytest.mark.django_db
def test_ready_endpoint_returns_503_on_db_failure(client):
    with patch("apps.common.health_views.connections") as mock_connections:
        mock_connections.__getitem__.return_value.cursor.side_effect = RuntimeError("DB down")
        response = client.get(reverse("ready"))
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "degraded"
    assert data["checks"]["database"] == "error"


@pytest.mark.django_db
@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": "redis://localhost:6379/0",
        }
    }
)
def test_ready_endpoint_returns_503_on_redis_failure(client):
    with patch("redis.Redis.from_url") as mock_redis:
        mock_redis.return_value.ping.side_effect = ConnectionError("Redis unreachable")
        response = client.get(reverse("ready"))
    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "degraded"
    assert data["checks"]["cache"] == "error"


@pytest.mark.django_db
def test_home_template_renders_accessible_shell(client):
    response = client.get(reverse("home"))
    assert response.status_code == 200
    html = response.content.decode("utf-8")
    assert 'href="#main-content"' in html
    assert "<header>" in html
    assert "<main" in html
    assert "<footer" in html


def test_sensitive_data_filter_redacts_emails_and_secrets():
    flt = SensitiveDataFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Failed login for alice@university.edu",
        args={"password": "supersecret", "user": "alice"},
        exc_info=None,
    )
    assert flt.filter(record) is True
    assert "alice@university.edu" not in record.msg
    assert "[REDACTED_EMAIL]" in record.msg
    assert record.args["password"] == "[REDACTED]"
