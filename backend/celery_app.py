"""Celery application. Redis is the broker; DB operational_jobs is the durable outbox."""
from celery import Celery
from .config import REDIS_URL, WORKER_HEARTBEAT_TTL_SECONDS

celery_app = Celery('itinera', broker=REDIS_URL, backend=REDIS_URL, include=['backend.worker_tasks'])
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    broker_transport_options={'visibility_timeout': 3600},
    result_expires=3600,
    beat_schedule={
        'dispatch-durable-outbox-every-15-seconds': {
            'task': 'backend.worker_tasks.dispatch_outbox', 'schedule': 15.0,
        },
        'recover-expired-webhook-leases-every-minute': {
            'task': 'backend.worker_tasks.recover_expired_webhook_leases', 'schedule': 60.0,
        },
        'worker-heartbeat-every-20-seconds': {
            'task': 'backend.worker_tasks.worker_heartbeat', 'schedule': 20.0,
        },
        'beat-heartbeat-every-20-seconds': {
            'task': 'backend.worker_tasks.beat_heartbeat', 'schedule': 20.0,
        },
        'operational-alert-scan-every-minute': {
            'task': 'backend.worker_tasks.scan_operational_alerts', 'schedule': 60.0,
        },
    },
)


# Worker process lifecycle heartbeat. The periodic task below refreshes it while
# the worker can actually consume scheduled work.
from celery.signals import worker_ready, worker_shutdown
import socket
from .ops import heartbeat

@worker_ready.connect
def _worker_ready(sender=None, **kwargs):
    try:
        heartbeat("worker", socket.gethostname(), WORKER_HEARTBEAT_TTL_SECONDS)
    except Exception:
        import logging; logging.getLogger("itinera.worker").exception("worker_initial_heartbeat_failed")

@worker_shutdown.connect
def _worker_shutdown(sender=None, **kwargs):
    try:
        import redis
        from .config import REDIS_URL
        redis.Redis.from_url(REDIS_URL).delete(f"itinera:health:worker:{socket.gethostname()}")
    except Exception:
        pass
