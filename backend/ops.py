"""Operational heartbeats and privacy-safe alert delivery."""
from __future__ import annotations
import logging
import os
import socket
from datetime import datetime, timezone
import requests
from .config import REDIS_URL, ALERT_WEBHOOK_URL, ALERT_DEDUPE_SECONDS

log = logging.getLogger("itinera.ops")

def redis_client():
    import redis
    return redis.Redis.from_url(REDIS_URL, socket_connect_timeout=2, socket_timeout=2, decode_responses=True)

def heartbeat(component: str, identity: str | None = None, ttl: int = 90) -> str:
    identity = identity or socket.gethostname()
    key = f"itinera:health:{component}:{identity}"
    redis_client().setex(key, ttl, datetime.now(timezone.utc).isoformat())
    return key

def component_status(component: str) -> dict:
    client = redis_client()
    pattern = f"itinera:health:{component}:*"
    keys = list(client.scan_iter(match=pattern, count=100))
    return {"healthy": bool(keys), "instances": len(keys)}

def send_alert(alert_key: str, title: str, details: dict) -> bool:
    """Send a deduplicated alert; never include secrets, tokens, PII or raw provider payloads."""
    if not ALERT_WEBHOOK_URL:
        log.warning("alert_not_configured key=%s title=%s", alert_key, title)
        return False
    client = redis_client()
    dedupe = f"itinera:alert:dedupe:{alert_key}"
    if not client.set(dedupe, "1", nx=True, ex=ALERT_DEDUPE_SECONDS):
        return False
    payload = {"source": "itinera", "key": alert_key, "title": title, "details": details, "timestamp": datetime.now(timezone.utc).isoformat()}
    try:
        response = requests.post(ALERT_WEBHOOK_URL, json=payload, timeout=5)
        response.raise_for_status()
        log.warning("alert_delivered key=%s", alert_key)
        return True
    except Exception:
        client.delete(dedupe)
        log.exception("alert_delivery_failed key=%s", alert_key)
        return False
