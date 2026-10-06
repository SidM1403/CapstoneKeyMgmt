"""Liveness and readiness probes for container orchestrators and uptime monitors."""

import logging

from django.conf import settings
from django.core.cache import cache
from django.db import connections
from django.http import JsonResponse
from django.views import View

logger = logging.getLogger(__name__)


class HealthCheckView(View):
    """Liveness probe: confirms the Django process can handle requests."""

    def get(self, request):
        return JsonResponse({"status": "ok"}, status=200)


class ReadinessCheckView(View):
    """Readiness probe: confirms PostgreSQL and Redis connectivity."""

    def get(self, request):
        checks = {"database": "error", "cache": "error"}
        status_code = 200

        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            checks["database"] = "ok"
        except Exception:
            logger.warning("Readiness check failed for database", exc_info=True)
            status_code = 503

        try:
            if settings.CACHES["default"]["BACKEND"].endswith("RedisCache"):
                import redis

                client = redis.Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
                client.ping()
            else:
                cache.set("ready_probe", "1", timeout=5)
                if cache.get("ready_probe") != "1":
                    raise RuntimeError("Cache probe read mismatch")
            checks["cache"] = "ok"
        except Exception:
            logger.warning("Readiness check failed for cache", exc_info=True)
            status_code = 503

        overall = "ok" if status_code == 200 else "degraded"
        return JsonResponse({"status": overall, "checks": checks}, status=status_code)
