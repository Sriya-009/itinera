"""Durable operational task dispatcher and lease recovery tasks."""
from datetime import datetime, timezone, timedelta
import json
import logging
from sqlalchemy import select, update, or_
from .celery_app import celery_app
from .database import SessionLocal
from .models import OperationalJob, PaymentWebhookEvent, Refund, Payment, FlightBooking, HotelBooking

log = logging.getLogger('itinera.worker')

@celery_app.task(name='backend.worker_tasks.dispatch_outbox')
def dispatch_outbox():
    """Claim DB outbox rows, commit ownership, then hand them to Celery."""
    now = datetime.now(timezone.utc)
    claimed = []
    with SessionLocal.begin() as db:
        stmt = select(OperationalJob).where(
            or_(OperationalJob.status.in_(['pending', 'retry']),
                (OperationalJob.status == 'dispatching') & ((OperationalJob.locked_until.is_(None)) | (OperationalJob.locked_until < now))),
            OperationalJob.available_at <= now,
        ).order_by(OperationalJob.id).limit(50).with_for_update(skip_locked=True)
        jobs = db.scalars(stmt).all()
        for job in jobs:
            job.status = 'dispatching'
            job.locked_until = now + timedelta(minutes=2)
            job.attempts += 1
            claimed.append((job.id, job.job_type, json.loads(job.payload_json or '{}'), job.attempts))
    dispatched = 0
    for job_id, job_type, payload, attempt in claimed:
        try:
            execute_operational_job.apply_async(kwargs={'job_id': job_id, 'job_type': job_type, 'payload': payload}, task_id=f'itinera-job-{job_id}-{attempt}')
            dispatched += 1
        except Exception as exc:
            with SessionLocal.begin() as db:
                job = db.scalar(select(OperationalJob).where(OperationalJob.id == job_id).with_for_update())
                if job and job.status != 'completed':
                    job.status = 'retry'; job.last_error = str(exc)[:1000]; job.locked_until = None
    return {'dispatched': dispatched}

@celery_app.task(name='backend.worker_tasks.execute_operational_job', bind=True, max_retries=5)
def execute_operational_job(self, job_id: int, job_type: str, payload: dict):
    """Fail closed for unregistered job types; never fabricate booking/payment success."""
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as db:
        job = db.scalar(select(OperationalJob).where(OperationalJob.id == job_id).with_for_update())
        if not job or job.status == 'completed':
            return {'ignored': True}
        if job.job_type != job_type:
            job.status = 'failed'; job.last_error = 'Job type mismatch.'
            return {'failed': True}
        # This release deliberately supports only operational reconciliation jobs.
        if job_type == 'recover_expired_webhook_leases':
            expired = db.execute(update(PaymentWebhookEvent).where(PaymentWebhookEvent.status == 'processing', PaymentWebhookEvent.processed.is_(False), PaymentWebhookEvent.lease_expires_at.is_not(None), PaymentWebhookEvent.lease_expires_at < now).values(status='failed', lease_token='', lease_expires_at=None, last_error='Processing lease expired; awaiting provider redelivery or admin reconciliation.'))
            job.status = 'completed'; job.completed_at = now; job.locked_until = None
            return {'completed': True, 'recovered': expired.rowcount or 0}
        job.status = 'failed'; job.last_error = f'Unsupported operational job type: {job_type}'
        return {'failed': True}

@celery_app.task(name='backend.worker_tasks.recover_expired_webhook_leases')
def recover_expired_webhook_leases():
    """Move abandoned leases to retryable failed state; original event delivery can safely retry."""
    now = datetime.now(timezone.utc)
    with SessionLocal.begin() as db:
        result = db.execute(update(PaymentWebhookEvent).where(
            PaymentWebhookEvent.status == 'processing',
            PaymentWebhookEvent.processed.is_(False),
            PaymentWebhookEvent.lease_expires_at.is_not(None),
            PaymentWebhookEvent.lease_expires_at < now,
        ).values(status='failed', lease_token='', lease_expires_at=None,
                 last_error='Processing lease expired; awaiting provider redelivery or admin reconciliation.'))
        count = result.rowcount or 0
    if count:
        log.warning('expired_webhook_leases_recovered count=%s', count)
    return {'recovered': count}


@celery_app.task(name='backend.worker_tasks.worker_heartbeat')
def worker_heartbeat():
    from .ops import heartbeat
    from .config import WORKER_HEARTBEAT_TTL_SECONDS
    import socket
    heartbeat('worker', socket.gethostname(), WORKER_HEARTBEAT_TTL_SECONDS)
    return {'healthy': True}

@celery_app.task(name='backend.worker_tasks.beat_heartbeat')
def beat_heartbeat():
    from .ops import heartbeat
    from .config import BEAT_HEARTBEAT_TTL_SECONDS
    heartbeat('beat', 'scheduler', BEAT_HEARTBEAT_TTL_SECONDS)
    return {'healthy': True}

@celery_app.task(name='backend.worker_tasks.scan_operational_alerts')
def scan_operational_alerts():
    """Aggregate operational risk counts and send deduplicated, PII-free alerts."""
    from sqlalchemy import func
    from .ops import send_alert
    from .config import OPS_BACKLOG_ALERT_THRESHOLD
    with SessionLocal() as db:
        failed_webhooks = db.scalar(select(func.count()).select_from(PaymentWebhookEvent).where(PaymentWebhookEvent.status == 'failed')) or 0
        pending_refunds = db.scalar(select(func.count()).select_from(Refund).where(Refund.status.in_(['failed', 'manual_review_required']))) or 0
        failed_payments = db.scalar(select(func.count()).select_from(Payment).where(Payment.status.in_(['failed', 'provider_review_required']))) or 0
        backlog = db.scalar(select(func.count()).select_from(OperationalJob).where(OperationalJob.status.in_(['pending', 'retry', 'dispatching']))) or 0
        flight_review = db.scalar(select(func.count()).select_from(FlightBooking).where(FlightBooking.status.in_(['provider_review_required', 'booking_unknown']))) or 0
        hotel_review = db.scalar(select(func.count()).select_from(HotelBooking).where(HotelBooking.status.in_(['provider_review_required', 'booking_unknown']))) or 0
        expired_leases = db.scalar(select(func.count()).select_from(PaymentWebhookEvent).where(PaymentWebhookEvent.status == 'processing', PaymentWebhookEvent.lease_expires_at.is_not(None), PaymentWebhookEvent.lease_expires_at < datetime.now(timezone.utc))) or 0
    from .ops import component_status, redis_client
    worker_health = component_status('worker')
    beat_health = component_status('beat')
    # Celery's default Redis transport queue is named 'celery'.
    celery_queue_backlog = int(redis_client().llen('celery') or 0)
    counts = {'failed_webhooks': failed_webhooks, 'expired_webhook_leases': expired_leases, 'failed_or_review_refunds': pending_refunds, 'failed_or_review_payments': failed_payments, 'flight_provider_review': flight_review, 'hotel_provider_review': hotel_review, 'operational_job_backlog': backlog, 'missing_worker_heartbeat': 0 if worker_health['healthy'] else 1, 'missing_beat_heartbeat': 0 if beat_health['healthy'] else 1, 'celery_queue_backlog': celery_queue_backlog}
    sent = []
    for key, count in counts.items():
        threshold = OPS_BACKLOG_ALERT_THRESHOLD if key in ('operational_job_backlog', 'celery_queue_backlog') else 0
        if count > threshold:
            if send_alert(f'{key}', f'Itinera operational alert: {key}', {'count': count}):
                sent.append(key)
    return {'counts': counts, 'alerts_sent': sent}
