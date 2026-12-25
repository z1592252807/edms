import logging

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django_redis import get_redis_connection
from django.core.files.storage import default_storage

logger = logging.getLogger(__name__)


def check_database():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()


def check_redis():
    if getattr(settings,'EDMS_DEMO_MODE',False):
        from django.core.cache import cache
        cache.set('edms-probe','ok',5)
        if cache.get('edms-probe')!='ok': raise RuntimeError('cache probe failed')
    else:
        get_redis_connection("default").ping()


def check_storage():
    if getattr(settings,'EDMS_DEMO_MODE',False):
        from pathlib import Path
        Path(default_storage.location).mkdir(parents=True,exist_ok=True)
        if not Path(default_storage.location).is_dir(): raise RuntimeError('storage unavailable')
    else:
        default_storage.connection.meta.client.head_bucket(Bucket=settings.MINIO_BUCKET_NAME)


@require_GET
def live(request):
    return JsonResponse({"status": "ok", "service": "edms"})


@require_GET
def ready(request):
    checks = {}
    probes=[("database",check_database),("redis",check_redis),("storage",check_storage)]
    if settings.WORKFLOW_BACKEND=='flowable':
        from apps.workflows.client import FlowableClient
        probes.append(('flowable',FlowableClient().probe))
    for name, probe in probes:
        try:
            probe()
            checks[name] = "ok"
        except Exception:
            # Do not expose endpoints, credentials or exception messages in HTTP responses.
            logger.warning("Readiness check failed: %s", name)
            checks[name] = "unavailable"
    healthy = all(value == "ok" for value in checks.values())
    return JsonResponse({"status": "ok" if healthy else "unavailable", "checks": checks},
                        status=200 if healthy else 503)
