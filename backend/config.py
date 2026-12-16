import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-4.1-mini')
AI_PROVIDER = (os.getenv('AI_PROVIDER') or 'gemini').strip().lower()
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '').strip()
GEMINI_MODEL = (os.getenv('GEMINI_MODEL') or 'gemini-3.5-flash-lite').strip()
GEMINI_EMBEDDING_MODEL = (os.getenv('GEMINI_EMBEDDING_MODEL') or 'gemini-embedding-001').strip()
if AI_PROVIDER not in {'gemini', 'openai'}:
    raise RuntimeError('AI_PROVIDER must be gemini or openai.')
# Search-only discovery adapters (SerpApi/FX-Port) are distinct from Duffel bookable offers.
SERPAPI_API_KEY = os.getenv('SERPAPI_API_KEY', '').strip()
FX_PORT_API_KEY = os.getenv('FX_PORT_API_KEY', '').strip()
FX_PORT_HOTEL_RESIDENCY = os.getenv('FX_PORT_HOTEL_RESIDENCY', 'in').strip().lower()
FX_PORT_HOTEL_RADIUS_METERS = int(os.getenv('FX_PORT_HOTEL_RADIUS_METERS', '5000'))
AMADEUS_CLIENT_ID = os.getenv('AMADEUS_CLIENT_ID', '').strip()
AMADEUS_CLIENT_SECRET = os.getenv('AMADEUS_CLIENT_SECRET', '').strip()
AMADEUS_ENV = os.getenv('AMADEUS_ENV', 'test').strip().lower()
if AMADEUS_ENV not in {'test', 'production'}:
    raise RuntimeError('AMADEUS_ENV must be test or production.')
AMADEUS_BASE_URL = os.getenv('AMADEUS_BASE_URL', 'https://test.api.amadeus.com' if AMADEUS_ENV == 'test' else 'https://api.amadeus.com').rstrip('/')
DUFFEL_ACCESS_TOKEN = os.getenv('DUFFEL_ACCESS_TOKEN', '').strip()
DUFFEL_BASE_URL = os.getenv('DUFFEL_BASE_URL', 'https://api.duffel.com').rstrip('/')
DUFFEL_FLIGHTS_ENABLED = os.getenv('DUFFEL_FLIGHTS_ENABLED', 'false').lower() == 'true'
DUFFEL_STAYS_ENABLED = os.getenv('DUFFEL_STAYS_ENABLED', 'false').lower() == 'true'
OVERPASS_URL = os.getenv('OVERPASS_URL', 'https://overpass-api.de/api/interpreter').strip()
JWT_SECRET = os.getenv('JWT_SECRET', 'local-development-secret-change-before-deploy')
DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./travel_agent.db')
CORS_ORIGINS = [x.strip() for x in os.getenv('CORS_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173,http://localhost:8501,http://127.0.0.1:8501').split(',') if x.strip()]
BACKEND_URL = os.getenv('BACKEND_URL', 'http://localhost:8000').rstrip('/')
MAX_UPLOAD_MB = int(os.getenv('MAX_UPLOAD_MB', '15'))
RATE_LIMIT_STORAGE = os.getenv('RATE_LIMIT_STORAGE', 'memory').lower()
RATE_LIMIT_REDIS_URL = os.getenv('RATE_LIMIT_REDIS_URL', '')
TRUSTED_HOSTS = [x.strip() for x in os.getenv('TRUSTED_HOSTS', '').split(',') if x.strip()]
# Booking stays fail-closed unless each provider entitlement has been tested and explicitly enabled.
AMADEUS_BOOKING_ENABLED = os.getenv('AMADEUS_BOOKING_ENABLED', 'false').lower() == 'true'
HOTEL_BOOKING_ENABLED = os.getenv('HOTEL_BOOKING_ENABLED', 'false').lower() == 'true'
RAZORPAY_KEY_ID = os.getenv('RAZORPAY_KEY_ID', '')
RAZORPAY_KEY_SECRET = os.getenv('RAZORPAY_KEY_SECRET', '')
RAZORPAY_WEBHOOK_SECRET = os.getenv('RAZORPAY_WEBHOOK_SECRET', '')
RAZORPAY_BASE_URL = os.getenv('RAZORPAY_BASE_URL', 'https://api.razorpay.com').rstrip('/')
ROUTING_PROVIDER = os.getenv('ROUTING_PROVIDER', 'osrm').lower()
ROUTING_BASE_URL = os.getenv('ROUTING_BASE_URL', 'https://router.project-osrm.org').rstrip('/')
ROUTING_TIMEOUT_SECONDS = float(os.getenv('ROUTING_TIMEOUT_SECONDS', '10'))
ROUTING_FALLBACK_URL = os.getenv('ROUTING_FALLBACK_URL', '').rstrip('/')
AMADEUS_HOTEL_CANCEL_PATH_TEMPLATE = os.getenv('AMADEUS_HOTEL_CANCEL_PATH_TEMPLATE', '').strip()
AMADEUS_HOTEL_PAYMENT_METHOD = os.getenv('AMADEUS_HOTEL_PAYMENT_METHOD', 'AGENCY_ACCOUNT').upper()
DATA_ENCRYPTION_KEY = os.getenv('DATA_ENCRYPTION_KEY', '').strip()
ENVIRONMENT = os.getenv('ENVIRONMENT', 'development').lower()
ADMIN_EMAIL = os.getenv('ADMIN_EMAIL', 'admin@example.com').strip().lower()
ADMIN_PASSWORD_HASH = os.getenv('ADMIN_PASSWORD_HASH', '').strip()
ADMIN_JWT_SECRET = os.getenv('ADMIN_JWT_SECRET', '').strip()
ADMIN_BOOTSTRAP_ENABLED = os.getenv('ADMIN_BOOTSTRAP_ENABLED', 'false').strip().lower() == 'true'
if ADMIN_BOOTSTRAP_ENABLED and not ADMIN_EMAIL:
    raise RuntimeError('Set ADMIN_EMAIL when ADMIN_BOOTSTRAP_ENABLED=true.')
if (DUFFEL_FLIGHTS_ENABLED or DUFFEL_STAYS_ENABLED) and not DUFFEL_ACCESS_TOKEN:
    raise RuntimeError('DUFFEL_ACCESS_TOKEN is required when Duffel booking is enabled.')
if AMADEUS_BOOKING_ENABLED and not (AMADEUS_CLIENT_ID and AMADEUS_CLIENT_SECRET):
    raise RuntimeError('Amadeus credentials are required when legacy Amadeus flight booking is enabled.')
if not 1 <= MAX_UPLOAD_MB <= 50:
    raise RuntimeError('MAX_UPLOAD_MB must be between 1 and 50.')
if RATE_LIMIT_STORAGE not in {'memory', 'redis'}:
    raise RuntimeError('RATE_LIMIT_STORAGE must be memory or redis.')
if ENVIRONMENT == 'production':
    if RATE_LIMIT_STORAGE != 'redis' or not RATE_LIMIT_REDIS_URL:
        raise RuntimeError('Production requires RATE_LIMIT_STORAGE=redis and RATE_LIMIT_REDIS_URL.')
    if len(JWT_SECRET) < 32 or JWT_SECRET.startswith('local-development'):
        raise RuntimeError('Set a strong JWT_SECRET (at least 32 characters) in production.')
    if not CORS_ORIGINS or any('*' in origin for origin in CORS_ORIGINS):
        raise RuntimeError('Production CORS_ORIGINS must contain explicit trusted origins; wildcards are not allowed.')
    if not TRUSTED_HOSTS:
        raise RuntimeError('Set TRUSTED_HOSTS to the API hostnames in production.')
    if not ADMIN_EMAIL or not ADMIN_PASSWORD_HASH.startswith('$argon2id$') or len(ADMIN_JWT_SECRET) < 32:
        raise RuntimeError('Production requires ADMIN_EMAIL, an Argon2 admin password hash, and a strong ADMIN_JWT_SECRET.')
    if not DATA_ENCRYPTION_KEY:
        raise RuntimeError('Set DATA_ENCRYPTION_KEY (Fernet URL-safe base64 key) to encrypt passenger and guest PII.')
    if not DUFFEL_BASE_URL.startswith('https://') or not RAZORPAY_BASE_URL.startswith('https://') or not BACKEND_URL.startswith('https://'):
        raise RuntimeError('Production Duffel, Razorpay and backend URLs must use HTTPS.')

# Background worker and observability
REDIS_URL = os.getenv('REDIS_URL', RATE_LIMIT_REDIS_URL or 'redis://localhost:6379/1')
WEBHOOK_LEASE_SECONDS = int(os.getenv('WEBHOOK_LEASE_SECONDS', '300'))
WEBHOOK_HEARTBEAT_SECONDS = int(os.getenv('WEBHOOK_HEARTBEAT_SECONDS', '30'))
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO').upper()
WORKER_HEARTBEAT_TTL_SECONDS = int(os.getenv('WORKER_HEARTBEAT_TTL_SECONDS', '90'))
BEAT_HEARTBEAT_TTL_SECONDS = int(os.getenv('BEAT_HEARTBEAT_TTL_SECONDS', '90'))
ALERT_WEBHOOK_URL = os.getenv('ALERT_WEBHOOK_URL', '').strip()
ALERT_DEDUPE_SECONDS = int(os.getenv('ALERT_DEDUPE_SECONDS', '900'))
OPS_BACKLOG_ALERT_THRESHOLD = int(os.getenv('OPS_BACKLOG_ALERT_THRESHOLD', '25'))
if WORKER_HEARTBEAT_TTL_SECONDS < 30 or BEAT_HEARTBEAT_TTL_SECONDS < 30 or ALERT_DEDUPE_SECONDS < 60 or OPS_BACKLOG_ALERT_THRESHOLD < 1:
    raise RuntimeError('Worker heartbeat and alert settings are invalid.')
if WEBHOOK_LEASE_SECONDS < 60 or WEBHOOK_HEARTBEAT_SECONDS < 5 or WEBHOOK_HEARTBEAT_SECONDS >= WEBHOOK_LEASE_SECONDS:
    raise RuntimeError('Webhook lease/heartbeat settings are invalid.')

RAZORPAY_CHECKOUT_ENABLED = os.getenv('RAZORPAY_CHECKOUT_ENABLED', 'false').lower() == 'true'
if RAZORPAY_CHECKOUT_ENABLED and not (RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET and RAZORPAY_WEBHOOK_SECRET):
    raise RuntimeError('Razorpay credentials and webhook secret are required when checkout is enabled.')
