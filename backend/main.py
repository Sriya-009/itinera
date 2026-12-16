from datetime import date
from pathlib import Path
import json, re, time, threading, math, hashlib, logging, uuid, secrets, hmac
from collections import defaultdict, deque
from fastapi import FastAPI, Depends, HTTPException, Header, UploadFile, File, Request, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from sqlalchemy import select, func, or_
from sqlalchemy.exc import IntegrityError
from typing import Literal
from datetime import datetime, timedelta, timezone
import requests
from .database import get_db, SessionLocal
from .models import User, Trip, ChatMessage, BookingRecord, UserPreference, FlightBooking, HotelBooking, Passenger, Payment, Refund, BookingStatusHistory, PaymentWebhookEvent, Notification, OperationalJob, AdminSession, FlightSearchHistory, HotelSearchHistory, TravelEnquiry, SavedTravelPackage
from .security import hash_password, verify_password, create_token, read_token, encrypt_sensitive, decrypt_sensitive, validate_data_encryption_key, verify_admin_password, create_admin_token, read_admin_token
from .services import weather, flights, hotels, places_sync, route_sync
from .search_history import record_flight_search, record_hotel_search
from .agent import AIProviderError, ai_provider_status, answer, detect_travel_intent
from .rag import retrieve_user, ingest_user, list_user_documents, invalidate_user_index, user_document_dir, user_document_lock, DOC_ROOT, ALLOWED
from .config import CORS_ORIGINS, MAX_UPLOAD_MB, ENVIRONMENT, SERPAPI_API_KEY, FX_PORT_API_KEY, AMADEUS_CLIENT_ID, AMADEUS_CLIENT_SECRET, AMADEUS_BASE_URL, DUFFEL_ACCESS_TOKEN, DUFFEL_FLIGHTS_ENABLED, DUFFEL_STAYS_ENABLED, TRUSTED_HOSTS, RATE_LIMIT_STORAGE, RAZORPAY_KEY_ID, AMADEUS_BOOKING_ENABLED, HOTEL_BOOKING_ENABLED, RAZORPAY_CHECKOUT_ENABLED, WEBHOOK_LEASE_SECONDS, WEBHOOK_HEARTBEAT_SECONDS, LOG_LEVEL, REDIS_URL, ADMIN_EMAIL, ADMIN_PASSWORD_HASH, ADMIN_JWT_SECRET, ADMIN_BOOTSTRAP_ENABLED

logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO), format='%(asctime)s %(levelname)s %(name)s %(message)s')
logger = logging.getLogger('itinera.api')
app = FastAPI(title='Itinera AI Travel Agent API', version='6.5.0', description='Conversational AI travel consultant with SerpApi and FX-Port search, itinerary planning, private RAG and enquiry CRM')
if TRUSTED_HOSTS:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=TRUSTED_HOSTS)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True, allow_methods=['GET','POST','PUT','PATCH','DELETE','OPTIONS'], allow_headers=['Authorization','Content-Type','Accept','Idempotency-Key','X-Request-ID','X-CSRF-Token','X-Session-Mode'], max_age=600)
_rate = defaultdict(deque)
_rate_lock = threading.Lock()
_redis_client = None
def rate_limit(request: Request, bucket: str, limit: int = 12, window: int = 60):
    key = f'{request.client.host if request.client else "unknown"}:{bucket}'
    if RATE_LIMIT_STORAGE == 'redis':
        global _redis_client
        try:
            if _redis_client is None:
                import redis
                from .config import RATE_LIMIT_REDIS_URL
                if not RATE_LIMIT_REDIS_URL:
                    raise RuntimeError('RATE_LIMIT_REDIS_URL is required when RATE_LIMIT_STORAGE=redis')
                _redis_client = redis.Redis.from_url(RATE_LIMIT_REDIS_URL, socket_connect_timeout=2, socket_timeout=2)
            count = _redis_client.incr(f'itinera:rate:{key}')
            if count == 1: _redis_client.expire(f'itinera:rate:{key}', window)
            if count > limit:
                ttl = max(1, _redis_client.ttl(f'itinera:rate:{key}'))
                raise HTTPException(429, 'Too many requests. Please wait and try again.', headers={'Retry-After': str(ttl)})
            return
        except HTTPException:
            raise
        except Exception:
            if ENVIRONMENT == 'production':
                raise HTTPException(503, 'Rate limiting service unavailable. Please retry later.')
            # Development may continue with the in-process limiter if Redis is down.
    now = time.monotonic()
    with _rate_lock:
        # Bound memory use for long-running single-process deployments.
        if len(_rate) > 10000:
            stale = [k for k, q in list(_rate.items()) if not q or q[-1] < now - window]
            for old_key in stale[:5000]: _rate.pop(old_key, None)
        q = _rate[key]
        while q and q[0] < now - window: q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, 'Too many requests. Please wait and try again.', headers={'Retry-After': str(max(1, int(window - (now-q[0]))) )})
        q.append(now)

class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
class ChatTurn(BaseModel):
    role: Literal['user', 'assistant']
    content: str = Field(min_length=1, max_length=4000)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=6000)
    conversation_id: str = Field(default='default', min_length=1, max_length=80, pattern=r'^[A-Za-z0-9_-]+$')
    use_documents: bool = True
    # Legacy field accepted for compatibility but deliberately ignored; server DB history is authoritative.
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)
class TripIn(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    destination: str = Field(min_length=1, max_length=180)
    start_date: str = ''
    end_date: str = ''
    budget: int = Field(default=0, ge=0, le=100000000)
    flight_budget_inr: int = Field(default=0, ge=0, le=100000000)
    hotel_budget_inr: int = Field(default=0, ge=0, le=100000000)
    food_budget_inr: int = Field(default=0, ge=0, le=100000000)
    itinerary: list[dict] = Field(default_factory=list, max_length=60)

class PreferencesIn(BaseModel):
    pace: Literal['Balanced', 'Relaxed', 'Packed'] = 'Balanced'
    currency: Literal['INR', 'USD', 'EUR', 'GBP'] = 'INR'
    interests: list[str] = Field(default_factory=list, max_length=12)
    preferred_destinations: list[str] = Field(default_factory=list, max_length=12)
    hotel_category: str = Field(default='Any', max_length=40)
    food_preferences: list[str] = Field(default_factory=list, max_length=12)
    departure_airport: str = Field(default='', max_length=3)
    travel_group: Literal['Any','Solo','Couple','Family','Friends','Group'] = 'Any'
    typical_budget_inr: int = Field(default=0, ge=0, le=100000000)

class EnquiryIn(BaseModel):
    title: str = Field(default='Travel enquiry', max_length=180)
    destination: str = Field(default='', max_length=180)
    departure_city: str = Field(default='', max_length=120)
    start_date: str = ''
    end_date: str = ''
    travellers: int = Field(default=1, ge=1, le=20)
    budget_inr: int = Field(default=0, ge=0, le=100000000)
    interests: list[str] = Field(default_factory=list, max_length=12)
    package_interest: Literal['','budget-friendly','comfort','premium'] = ''
    notes: str = Field(default='', max_length=3000)
    conversation_id: str = Field(default='workspace', max_length=80)

class SavedPackageIn(BaseModel):
    destination: str = Field(min_length=1, max_length=180)
    package_tier: Literal['budget-friendly','comfort','premium']
    package: dict
    conversation_id: str = Field(default='workspace', max_length=80)

class EnquiryUpdate(BaseModel):
    status: Literal['new','contacted','interested','converted','closed'] | None = None
    assigned_admin: str | None = Field(default=None, max_length=255)
    follow_up_at: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=3000)

class ItineraryRequest(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    destination: str = Field(min_length=2, max_length=180)
    start_date: str
    end_date: str
    budget: int = Field(default=0, ge=0, le=100000000)
    travellers: int = Field(default=1, ge=1, le=20)
    pace: Literal['Relaxed', 'Balanced', 'Packed'] = 'Balanced'
    interests: list[str] = Field(default_factory=list, max_length=12)

def validate_itinerary(items: list[dict], start_date: str, end_date: str, budget: int) -> list[dict]:
    if len(items) > 60:
        raise HTTPException(422, 'An itinerary can contain at most 60 activities.')
    start = end = None
    if start_date:
        try: start = date.fromisoformat(start_date)
        except ValueError: raise HTTPException(422, 'Start date must use YYYY-MM-DD format.')
    if end_date:
        try: end = date.fromisoformat(end_date)
        except ValueError: raise HTTPException(422, 'End date must use YYYY-MM-DD format.')
    duration = (end - start).days + 1 if start and end else 90
    seen = set(); clean = []
    for index, raw in enumerate(items):
        if not isinstance(raw, dict):
            raise HTTPException(422, f'Itinerary item {index + 1} must be an object.')
        # Preserve legacy AI text blocks, while validating structured activity records.
        if not any(k in raw for k in ('day', 'title', 'time', 'cost_inr')):
            clean.append(raw); continue
        title = str(raw.get('title', '')).strip()
        if not title or len(title) > 180:
            raise HTTPException(422, f'Activity {index + 1} needs a title of 1–180 characters.')
        try: day = int(raw.get('day', 0))
        except (TypeError, ValueError): raise HTTPException(422, f'Activity {index + 1} has an invalid day.')
        if not 1 <= day <= duration:
            raise HTTPException(422, f'Activity {index + 1} day must be between 1 and the trip duration ({duration}).')
        time_value = str(raw.get('time', '')).strip()
        if time_value and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d|(?:0?[1-9]|1[0-2]):[0-5]\d\s?[APap][Mm]', time_value):
            raise HTTPException(422, f'Activity {index + 1} time must be HH:MM (24-hour) or a valid AM/PM time.')
        try: cost = float(raw.get('cost_inr', 0) or 0)
        except (TypeError, ValueError): raise HTTPException(422, f'Activity {index + 1} cost must be numeric.')
        if not math.isfinite(cost) or cost < 0 or cost > 100000000:
            raise HTTPException(422, f'Activity {index + 1} cost must be between 0 and 100,000,000.')
        if budget and cost > budget:
            raise HTTPException(422, f'Activity {index + 1} cost cannot exceed the entire trip budget.')
        location = str(raw.get('location', '')).strip()[:240]
        key = (day, time_value.lower(), title.casefold(), location.casefold())
        if key in seen: raise HTTPException(422, f'Duplicate activity detected: {title}.')
        seen.add(key)
        clean.append({**raw, 'day': day, 'time': time_value, 'title': title, 'location': location, 'cost_inr': round(cost, 2), 'notes': str(raw.get('notes', ''))[:2000]})
    activity_total = sum(float(item.get('cost_inr', 0) or 0) for item in clean if 'day' in item and 'title' in item)
    if budget and activity_total > budget:
        raise HTTPException(422, 'Combined itinerary activity estimates cannot exceed the trip budget.')
    return clean

class BookingDraft(BaseModel):
    trip_id: int | None = Field(default=None, ge=1)
    kind: str = Field(pattern='^(flight|hotel)$')
    provider: str = Field(default='Manual', max_length=40)
    provider_reference: str = Field(default='', max_length=180)
    amount: float = Field(default=0, ge=0, allow_inf_nan=False)
    currency: Literal['INR'] = 'INR'
    notes: str = Field(default='', max_length=2000)

def current_user(request: Request, authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    # Bearer remains supported for legacy clients. React uses an HttpOnly cookie plus double-submit CSRF.
    if authorization and authorization.lower().startswith('bearer '):
        token = authorization.split(' ', 1)[1].strip()
    else:
        token = request.cookies.get('itinera_session', '')
        if not token:
            raise HTTPException(401, 'Sign in required')
        csrf_cookie = request.cookies.get('itinera_csrf', '')
        csrf_header = request.headers.get('X-CSRF-Token', '')
        if request.method not in {'GET','HEAD','OPTIONS'} and (not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie, csrf_header)):
            raise HTTPException(403, 'CSRF validation failed. Refresh the page and retry.')
    try: uid=read_token(token)
    except ValueError as e: raise HTTPException(401, str(e))
    user=db.get(User, uid)
    if not user: raise HTTPException(401, 'User no longer exists')
    return user



def _set_customer_cookies(response: Response, token: str):
    secure = ENVIRONMENT == 'production'
    same_site = 'none' if secure else 'lax'

    response.set_cookie(
        'itinera_session',
        token,
        httponly=True,
        secure=secure,
        samesite=same_site,
        path='/',
        max_age=43200
    )

    csrf = secrets.token_urlsafe(32)

    response.set_cookie(
        'itinera_csrf',
        csrf,
        httponly=False,
        secure=secure,
        samesite=same_site,
        path='/',
        max_age=43200
    )


def _admin_auth_configured() -> bool:
    return bool(
        ADMIN_BOOTSTRAP_ENABLED
        and bool(ADMIN_EMAIL)
        and ADMIN_PASSWORD_HASH.startswith('$argon2id$')
        and len(ADMIN_JWT_SECRET) >= 32
    )

def current_admin(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    if not authorization or not authorization.lower().startswith('bearer '):
        raise HTTPException(401, 'Admin sign in required')
    if not _admin_auth_configured():
        raise HTTPException(503, 'Admin authentication is not configured.')
    try:
        claims = read_admin_token(authorization.split(' ', 1)[1].strip(), ADMIN_JWT_SECRET, ADMIN_EMAIL)
    except ValueError:
        raise HTTPException(401, 'Invalid or expired admin session. Please sign in again.')
    now = datetime.now(timezone.utc)
    session = db.scalar(select(AdminSession).where(
        AdminSession.token_id == claims['jti'],
        AdminSession.email == ADMIN_EMAIL,
        AdminSession.revoked_at.is_(None),
        AdminSession.expires_at > now,
    ))
    if not session:
        raise HTTPException(401, 'Invalid or expired admin session. Please sign in again.')
    return session

def _idempotency_key(request: Request, scope: str, identity: dict) -> str:
    value = request.headers.get('Idempotency-Key')
    if value is not None and not re.fullmatch(r'[A-Za-z0-9._:-]{1,100}', value):
        raise HTTPException(400, 'Idempotency-Key must contain 1–100 safe characters.')
    if value is not None:
        return value
    bucket=int(time.time()//60)
    fingerprint=hashlib.sha256(json.dumps(
        {'scope':scope,'identity':identity,'time_bucket':bucket},
        sort_keys=True,separators=(',',':'),
    ).encode()).hexdigest()[:40]
    return f'auto-{fingerprint}'

@app.middleware('http')
async def request_observability(request: Request, call_next):
    request_id = request.headers.get('X-Request-ID') or str(uuid.uuid4())
    started = time.perf_counter()
    try:
        response = await call_next(request)
        response.headers['X-Request-ID'] = request_id
        logger.info('http_request request_id=%s method=%s path=%s status=%s duration_ms=%d', request_id, request.method, request.url.path, response.status_code, int((time.perf_counter()-started)*1000))
        return response
    except Exception:
        logger.exception('http_request_failed request_id=%s method=%s path=%s', request_id, request.method, request.url.path)
        raise

@app.get('/health')
def health(): return {'status':'ok','service':'Itinera API','version':'6.5.0'}

@app.get('/health/ready')
def readiness():
    checks = {'database': False, 'redis': False, 'worker': False, 'beat': False}
    try:
        from sqlalchemy import text as sql_text
        with SessionLocal() as session: session.execute(sql_text('SELECT 1'))
        checks['database'] = True
    except Exception: logger.exception('readiness_database_failed')
    try:
        import redis
        redis_client = redis.Redis.from_url(REDIS_URL, socket_connect_timeout=2, socket_timeout=2, decode_responses=True)
        checks['redis'] = bool(redis_client.ping())
        from .ops import component_status
        checks['worker'] = component_status('worker')['healthy']
        checks['beat'] = component_status('beat')['healthy']
    except Exception: logger.exception('readiness_redis_failed')
    if not all(checks.values()): raise HTTPException(503, {'status':'degraded','checks':checks})
    return {'status':'ready','checks':checks}
@app.get('/health/capabilities')
def capabilities():
    ai = ai_provider_status()
    return {
        'ai_configured': ai['configured'],
        'ai_usable': ai['usable'],
        'ai_provider': ai['provider'],
        'ai_model': ai['model'],
        'ai_status': ai['status'],
        'flight_search_configured': bool(SERPAPI_API_KEY),
        'hotel_search_configured': bool(FX_PORT_API_KEY),
        'flight_hotel_search_configured': bool(SERPAPI_API_KEY and FX_PORT_API_KEY),
        'flight_booking_enabled': False,
        'hotel_booking_enabled': False,
        'booking_provider': 'External seller checkout (SerpApi search links); no in-app ticketing from active search results',
        'razorpay_configured': bool(RAZORPAY_KEY_ID),
        'razorpay_checkout_enabled': RAZORPAY_CHECKOUT_ENABLED,
        'weather': 'Open-Meteo',
        'agent': 'LangGraph with the configured AI provider',
    }
@app.post('/auth/register')
def register(data: Credentials, request: Request, response: Response, db: Session=Depends(get_db)):
    rate_limit(request,'register',5)
    email=str(data.email).lower()
    if db.scalar(select(User).where(User.email==email)): raise HTTPException(409,'Email already registered')
    u=User(email=email,password_hash=hash_password(data.password)); db.add(u)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Email already registered')
    db.refresh(u)
    token=create_token(u.id); _set_customer_cookies(response, token)
    if request.headers.get('X-Session-Mode') == 'cookie': return {'email':u.email,'authenticated':True}
    return {'token':token,'email':u.email}
@app.post('/auth/login')
def login(data: Credentials, request: Request, response: Response, db: Session=Depends(get_db)):
    rate_limit(request,'login',10)
    u=db.scalar(select(User).where(User.email==str(data.email).lower()))
    if not u or not verify_password(data.password,u.password_hash): raise HTTPException(401,'Incorrect email or password')
    token=create_token(u.id); _set_customer_cookies(response, token)
    if request.headers.get('X-Session-Mode') == 'cookie': return {'email':u.email,'authenticated':True}
    return {'token':token,'email':u.email}
@app.post('/auth/logout')
def customer_logout(request: Request, response: Response):
    if request.cookies.get('itinera_session'):
        csrf_cookie=request.cookies.get('itinera_csrf',''); csrf_header=request.headers.get('X-CSRF-Token','')
        if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie,csrf_header): raise HTTPException(403,'CSRF validation failed.')
    response.delete_cookie('itinera_session', path='/'); response.delete_cookie('itinera_csrf', path='/')
    return {'message':'Session ended.'}
@app.get('/auth/me')
def me(user: User=Depends(current_user)): return {'id':user.id,'email':user.email}
@app.get('/auth/csrf')
def get_csrf_token(request: Request):
    if not request.cookies.get('itinera_session'):
        raise HTTPException(401, 'Sign in required')

    csrf = request.cookies.get('itinera_csrf', '')
    if not csrf:
        raise HTTPException(403, 'CSRF cookie missing')

    return {'csrf_token': csrf}
@app.get('/profile/preferences')
def get_preferences(extended:bool=False,user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=db.scalar(select(UserPreference).where(UserPreference.user_id==user.id))
    if not row: base={'pace':'Balanced','currency':'INR','interests':[]}
    else: base={'pace':row.pace,'currency':row.currency,'interests':json.loads(row.interests or '[]')}
    if extended:
        base.update({'preferred_destinations':json.loads((row.preferred_destinations if row else '[]') or '[]'),'hotel_category':row.hotel_category if row else 'Any','food_preferences':json.loads((row.food_preferences if row else '[]') or '[]'),'departure_airport':row.departure_airport if row else '', 'travel_group':row.travel_group if row else 'Any','typical_budget_inr':row.typical_budget_inr if row else 0})
    return base

@app.put('/profile/preferences')
def save_preferences(data:PreferencesIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    def clean(items):
        out=[]
        for item in items:
            value=str(item).strip()[:60]
            if value and value.casefold() not in {x.casefold() for x in out}: out.append(value)
        return out
    interests=clean(data.interests); destinations=clean(data.preferred_destinations); foods=clean(data.food_preferences)
    row=db.scalar(select(UserPreference).where(UserPreference.user_id==user.id))
    if row is None: row=UserPreference(user_id=user.id); db.add(row)
    row.pace=data.pace; row.currency=data.currency; row.interests=json.dumps(interests)
    row.preferred_destinations=json.dumps(destinations); row.hotel_category=data.hotel_category
    row.food_preferences=json.dumps(foods); row.departure_airport=data.departure_airport.upper()
    row.travel_group=data.travel_group; row.typical_budget_inr=data.typical_budget_inr
    db.commit()
    return get_preferences(True,user,db)

@app.delete('/profile/preferences')
def delete_preferences(user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=db.scalar(select(UserPreference).where(UserPreference.user_id==user.id))
    if row: db.delete(row); db.commit()
    return {'message':'Saved travel preferences cleared.'}

@app.post('/packages/saved')
def save_travel_package(data:SavedPackageIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    payload=json.dumps(data.package,ensure_ascii=False,separators=(',',':'))
    if len(payload)>100000: raise HTTPException(413,'Saved package is too large.')
    row=SavedTravelPackage(user_id=user.id,destination=data.destination,package_tier=data.package_tier,package_json=payload)
    db.add(row); db.commit(); db.refresh(row)
    return {'id':row.id,'destination':row.destination,'package_tier':row.package_tier,'created_at':row.created_at.isoformat() if row.created_at else None}

@app.get('/packages/saved')
def list_saved_packages(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(SavedTravelPackage).where(SavedTravelPackage.user_id==user.id).order_by(SavedTravelPackage.created_at.desc()).limit(100)).all()
    return [{'id':r.id,'destination':r.destination,'package_tier':r.package_tier,'package':json.loads(r.package_json or '{}'),'created_at':r.created_at.isoformat() if r.created_at else None} for r in rows]

@app.delete('/packages/saved/{package_id}')
def delete_saved_package(package_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=db.scalar(select(SavedTravelPackage).where(SavedTravelPackage.id==package_id,SavedTravelPackage.user_id==user.id))
    if not row: raise HTTPException(404,'Saved package not found.')
    db.delete(row); db.commit(); return {'message':'Saved package removed.'}

@app.post('/enquiries')
def create_travel_enquiry(data:EnquiryIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if data.start_date:
        try: date.fromisoformat(data.start_date)
        except ValueError: raise HTTPException(422,'start_date must use YYYY-MM-DD')
    if data.end_date:
        try: date.fromisoformat(data.end_date)
        except ValueError: raise HTTPException(422,'end_date must use YYYY-MM-DD')
    if data.start_date and data.end_date and date.fromisoformat(data.end_date)<date.fromisoformat(data.start_date): raise HTTPException(422,'end_date must not be before start_date')
    row=TravelEnquiry(user_id=user.id,title=data.title,destination=data.destination,departure_city=data.departure_city,start_date=data.start_date,end_date=data.end_date,travellers=data.travellers,budget_inr=data.budget_inr,interests=json.dumps(data.interests),package_interest=data.package_interest,notes=data.notes,conversation_id=data.conversation_id)
    db.add(row); db.commit(); db.refresh(row)
    return {'id':row.id,'status':row.status,'message':'Your travel enquiry has been saved.'}

@app.get('/enquiries')
def list_my_enquiries(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(TravelEnquiry).where(TravelEnquiry.user_id==user.id).order_by(TravelEnquiry.created_at.desc()).limit(100)).all()
    return [{'id':r.id,'title':r.title,'destination':r.destination,'departure_city':r.departure_city,'start_date':r.start_date,'end_date':r.end_date,'travellers':r.travellers,'budget_inr':r.budget_inr,'status':r.status,'package_interest':r.package_interest,'created_at':r.created_at.isoformat() if r.created_at else None} for r in rows]

@app.get('/admin/enquiries')
def admin_list_enquiries(admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db),status:str|None=None):
    query=select(TravelEnquiry,User.email).join(User,User.id==TravelEnquiry.user_id).order_by(TravelEnquiry.created_at.desc()).limit(300)
    if status: query=query.where(TravelEnquiry.status==status)
    return [{'id':r.id,'user_id':r.user_id,'email':email,'title':r.title,'destination':r.destination,'departure_city':r.departure_city,'start_date':r.start_date,'end_date':r.end_date,'travellers':r.travellers,'budget_inr':r.budget_inr,'interests':json.loads(r.interests or '[]'),'package_interest':r.package_interest,'status':r.status,'assigned_admin':r.assigned_admin,'follow_up_at':r.follow_up_at,'notes':r.notes,'created_at':r.created_at.isoformat() if r.created_at else None} for r,email in db.execute(query).all()]

@app.patch('/admin/enquiries/{enquiry_id}')
def admin_update_enquiry(enquiry_id:int,data:EnquiryUpdate,admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    row=db.get(TravelEnquiry,enquiry_id)
    if not row: raise HTTPException(404,'Enquiry not found')
    for field in ('status','assigned_admin','follow_up_at','notes'):
        value=getattr(data,field)
        if value is not None: setattr(row,field,value)
    db.commit()
    return {'id':row.id,'status':row.status,'assigned_admin':row.assigned_admin,'follow_up_at':row.follow_up_at}
@app.get('/trips')
def list_trips(user: User=Depends(current_user), db: Session=Depends(get_db)):
    return [{'id':t.id,'title':t.title,'destination':t.destination,'start_date':t.start_date,'end_date':t.end_date,'budget':t.budget,'flight_budget_inr':t.flight_budget_inr,'hotel_budget_inr':t.hotel_budget_inr,'food_budget_inr':t.food_budget_inr,'itinerary':json.loads(t.itinerary or '[]')} for t in db.scalars(select(Trip).where(Trip.user_id==user.id).order_by(Trip.id.desc())).all()]
@app.post('/trips')
def save_trip(data: TripIn,user: User=Depends(current_user),db: Session=Depends(get_db)):
    for d in (data.start_date,data.end_date):
        if d:
            try: date.fromisoformat(d)
            except ValueError: raise HTTPException(422,'Dates must use YYYY-MM-DD format')
    if data.start_date and data.end_date and data.end_date < data.start_date: raise HTTPException(422,'End date must be on or after start date')
    if not data.title.strip() or not data.destination.strip(): raise HTTPException(422, 'Trip title and destination cannot be blank')
    validated=validate_itinerary(data.itinerary,data.start_date,data.end_date,data.budget)
    t=Trip(user_id=user.id,title=data.title.strip(),destination=data.destination.strip(),start_date=data.start_date,end_date=data.end_date,budget=data.budget,flight_budget_inr=data.flight_budget_inr,hotel_budget_inr=data.hotel_budget_inr,food_budget_inr=data.food_budget_inr,itinerary=json.dumps(validated)); db.add(t); db.commit(); db.refresh(t)
    return {'id':t.id,'message':'Trip saved'}
@app.put('/trips/{trip_id}')
def update_trip(trip_id:int,data:TripIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.scalar(select(Trip).where(Trip.id==trip_id,Trip.user_id==user.id))
    if not t: raise HTTPException(404,'Trip not found')
    for d in (data.start_date,data.end_date):
        if d:
            try: date.fromisoformat(d)
            except ValueError: raise HTTPException(422,'Dates must use YYYY-MM-DD format')
    if data.start_date and data.end_date and data.end_date < data.start_date: raise HTTPException(422,'End date must be on or after start date')
    if not data.title.strip() or not data.destination.strip(): raise HTTPException(422, 'Trip title and destination cannot be blank')
    validated=validate_itinerary(data.itinerary,data.start_date,data.end_date,data.budget)
    t.title=data.title.strip(); t.destination=data.destination.strip(); t.start_date=data.start_date; t.end_date=data.end_date; t.budget=data.budget; t.flight_budget_inr=data.flight_budget_inr; t.hotel_budget_inr=data.hotel_budget_inr; t.food_budget_inr=data.food_budget_inr; t.itinerary=json.dumps(validated)
    db.commit(); return {'id':t.id,'message':'Trip updated'}
@app.delete('/trips/{trip_id}')
def delete_trip(trip_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.scalar(select(Trip).where(Trip.id==trip_id,Trip.user_id==user.id))
    if not t: raise HTTPException(404,'Trip not found')
    db.delete(t); db.commit(); return {'message':'Trip deleted'}

@app.get('/travel/weather')
async def get_weather(request:Request, city:str=Query(min_length=2,max_length=100), user:User=Depends(current_user)):
    rate_limit(request, 'weather', 20)
    try: return await weather(city.strip())
    except Exception: raise HTTPException(502,'Weather provider unavailable or destination not found. Please retry later or check the destination name.')
@app.get('/travel/flights')
async def get_flights(request:Request,origin:str,destination:str,departure_date:str,adults:int=1,return_date:str|None=None,user:User=Depends(current_user),db:Session=Depends(get_db)):
    rate_limit(request,'flights',20)
    if not re.fullmatch(r'[A-Za-z]{3}',origin) or not re.fullmatch(r'[A-Za-z]{3}',destination): raise HTTPException(422,'Origin and destination must be three-letter IATA codes')
    try: date.fromisoformat(departure_date)
    except ValueError: raise HTTPException(422,'departure_date must use YYYY-MM-DD')
    if return_date:
        try: rd=date.fromisoformat(return_date)
        except ValueError: raise HTTPException(422,'return_date must use YYYY-MM-DD')
        if rd <= date.fromisoformat(departure_date): raise HTTPException(422,'return_date must be after departure_date')
    if not 1 <= adults <= 9: raise HTTPException(422,'adults must be between 1 and 9')
    try:
        offers = await flights(origin,destination,departure_date,adults,return_date)
    except Exception:
        raise HTTPException(502,'Flight search provider is temporarily unavailable. Check provider credentials/access and retry later.')
    key = _idempotency_key(request,'flight',{
        'user_id':user.id,'origin':origin.upper(),'destination':destination.upper(),
        'departure_date':departure_date,'return_date':return_date,'adults':adults,
    })
    try:
        record_flight_search(db,user.id,key,origin,destination,departure_date,return_date,adults,offers)
    except ValueError as exc:
        raise HTTPException(409,str(exc))
    return {'source':'SerpApi / Google Flights','retrieved_at':time.time(),'offers':offers}
@app.get('/travel/bookable/flights')
def bookable_flights(origin:str, destination:str, departure_date:str, adults:int=1, return_date:str|None=None, user:User=Depends(current_user), db:Session=Depends(get_db)):
    try:
        if DUFFEL_ACCESS_TOKEN:
            from .travel_providers import duffel_flight_offers
            result=duffel_flight_offers(origin,destination,departure_date,adults,return_date)
            result['provider_booking_enabled']=DUFFEL_FLIGHTS_ENABLED
            result['checkout_enabled']=RAZORPAY_CHECKOUT_ENABLED
            result['booking_enabled']=DUFFEL_FLIGHTS_ENABLED and RAZORPAY_CHECKOUT_ENABLED
            record_flight_search(db,user.id,f"duffel-{uuid.uuid4().hex}",origin,destination,departure_date,return_date,adults,result)
            return result
        if not AMADEUS_CLIENT_ID or not AMADEUS_CLIENT_SECRET:
            raise HTTPException(503, 'Configure DUFFEL_ACCESS_TOKEN for primary bookable flight offers (or Amadeus credentials for legacy order support).')
        from .commerce import amadeus_request
        params={'originLocationCode':origin.upper(),'destinationLocationCode':destination.upper(),'departureDate':departure_date,'adults':adults,'currencyCode':'INR','max':20}
        if return_date: params['returnDate']=return_date
        result=amadeus_request('GET','/v2/shopping/flight-offers',params=params)
        return {'source':'Amadeus Flight Offers','offers':result.get('data',[]),'dictionaries':result.get('dictionaries',{}),'provider_booking_enabled':False,'checkout_enabled':False,'booking_enabled':False,'ticketing_note':'Production ticket issuance requires a signed consolidator agreement.'}
    except HTTPException: raise
    except Exception as exc:
        logger.warning('bookable_flight_search_failed: %s',exc)
        raise HTTPException(502,'Bookable-provider flight search failed. Check credentials, product access and requested route.')

@app.get('/travel/bookable/hotels')
def bookable_hotels(city:str|None=None, city_code:str|None=None, check_in:str='', check_out:str='', adults:int=1, user:User=Depends(current_user), db:Session=Depends(get_db)):
    if not DUFFEL_ACCESS_TOKEN:
        raise HTTPException(503,'Configure DUFFEL_ACCESS_TOKEN and request Duffel Stays access. FX-Port hotel results are discovery-only and cannot be booked.')
    try:
        from .travel_providers import duffel_stays_search
        result=duffel_stays_search(city or city_code or '',check_in,check_out,adults)
        result['provider_booking_enabled']=DUFFEL_STAYS_ENABLED
        result['checkout_enabled']=RAZORPAY_CHECKOUT_ENABLED
        result['booking_enabled']=DUFFEL_STAYS_ENABLED and RAZORPAY_CHECKOUT_ENABLED
        record_hotel_search(db,user.id,f"duffel-{uuid.uuid4().hex}",city or city_code or '',check_in,check_out,adults,result)
        return result
    except Exception as exc:
        logger.warning('duffel_stays_search_failed: %s',exc)
        raise HTTPException(502,'Duffel Stays search failed. Check credentials, product access and destination.')

@app.post('/travel/bookable/hotels/{search_result_id}/rates')
def bookable_hotel_rates(search_result_id:str,user:User=Depends(current_user)):
    if not DUFFEL_ACCESS_TOKEN:
        raise HTTPException(503,'Room-rate retrieval is currently supported through the configured Duffel Stays integration.')
    try:
        from .travel_providers import duffel_stays_rates
        return duffel_stays_rates(search_result_id)
    except Exception:
        raise HTTPException(502,'Could not retrieve current room rates. Search stays again and retry.')

@app.get('/travel/hotels')
async def get_hotels(request:Request,city:str,check_in:str,check_out:str,adults:int=1,user:User=Depends(current_user),db:Session=Depends(get_db)):
    rate_limit(request,'hotels',20)
    if not city.strip() or len(city.strip()) > 64: raise HTTPException(422,'city must be a destination name of 1–64 characters')
    try: ci=date.fromisoformat(check_in); co=date.fromisoformat(check_out)
    except ValueError: raise HTTPException(422,'Hotel dates must use YYYY-MM-DD')
    if co<=ci: raise HTTPException(422,'Check-out must be after check-in')
    if not 1 <= adults <= 9: raise HTTPException(422,'adults must be between 1 and 9')
    try:
        offers = await hotels(city.strip(),check_in,check_out,adults)
    except Exception:
        raise HTTPException(502,'Hotel search provider is temporarily unavailable. Check provider credentials/access and retry later.')
    key = _idempotency_key(request,'hotel',{
        'user_id':user.id,'city':city.strip(),'check_in':check_in,'check_out':check_out,'adults':adults,
    })
    try:
        record_hotel_search(db,user.id,key,city,check_in,check_out,adults,offers)
    except ValueError as exc:
        raise HTTPException(409,str(exc))
    return {'source':'FX-Port','retrieved_at':time.time(),'offers':offers}
@app.get('/travel/places')
def get_places(request: Request, city: str = Query(min_length=2, max_length=100), category: Literal['attraction','restaurant','hotel'] = 'attraction', user: User = Depends(current_user)):
    rate_limit(request, 'places', 10)
    try:
        return places_sync(city.strip(), category)
    except Exception:
        raise HTTPException(502, 'Destination discovery is temporarily unavailable. Please retry later.')

@app.get('/travel/route')
def get_route(request:Request,start_lat:float,start_lon:float,end_lat:float,end_lon:float,user:User=Depends(current_user)):
    rate_limit(request,'route',15)
    coords=[start_lat,start_lon,end_lat,end_lon]
    if not all(math.isfinite(v) for v in coords) or not (-90<=start_lat<=90 and -90<=end_lat<=90 and -180<=start_lon<=180 and -180<=end_lon<=180):
        raise HTTPException(422,'Route coordinates are outside valid latitude/longitude ranges.')
    try:
        return route_sync(start_lat,start_lon,end_lat,end_lon)
    except Exception:
        raise HTTPException(502,'Configured routing provider is unavailable for this route. This is an estimate without live traffic.')

@app.post('/agent/itinerary')
def generate_structured_itinerary_endpoint(data:ItineraryRequest,request:Request,user:User=Depends(current_user)):
    rate_limit(request,'agent_itinerary',8)
    try:
        start=date.fromisoformat(data.start_date); end=date.fromisoformat(data.end_date)
        days=(end-start).days+1
        if days<1 or days>30: raise HTTPException(422,'AI itinerary generation supports trips from 1 to 30 days.')
        from .itinerary_graph import generate_structured_itinerary as generate_itinerary_graph
        context=retrieve_user(user.id, f"Travel guidance for {data.destination}; " + ", ".join(data.interests))
        itinerary=generate_itinerary_graph(title=data.title,destination=data.destination,start_date=data.start_date,end_date=data.end_date,travellers=data.travellers,budget_inr=data.budget,pace=data.pace,interests=data.interests,context=context)
        activities=[]
        for day in itinerary.days:
            for item in day.activities:
                activities.append({'day':day.day,'date':day.date,'time':item.time,'title':item.title,'location':item.location,'category':item.category,'duration_minutes':item.duration_minutes,'cost_inr':item.cost_inr,'notes':item.notes})
        validated=validate_itinerary(activities,data.start_date,data.end_date,data.budget)
        return {'activities':validated,'days':days,'structured_days':[d.model_dump() for d in itinerary.days],'packing_list':itinerary.packing_list,'travel_documents':itinerary.travel_documents,'budget_notes':itinerary.budget_notes,'execution_mode':'langgraph_pydantic_structured_output','tools_used':[],'currency':'INR','note':'AI-generated planning estimates. Verify provider prices, travel times and local conditions before travelling.'}
    except HTTPException: raise
    except Exception as exc:
        logger.exception('structured_itinerary_generation_failed')
        raise HTTPException(502,'Could not generate a validated itinerary. Check Gemini configuration, quota and backend logs; the trip was not changed.')

@app.post('/agent/chat')
def chat(data:ChatRequest,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    rate_limit(request,'agent',20)
    try:
        context=retrieve_user(user.id,data.message) if data.use_documents else ''
        # Persistent, user-scoped conversation memory is loaded from the database.
        prior=db.scalars(select(ChatMessage).where(ChatMessage.user_id==user.id, ChatMessage.conversation_id==data.conversation_id).order_by(ChatMessage.id.desc()).limit(12)).all()
        history=[{'role':row.role,'content':row.content} for row in reversed(prior)]
        result=answer(data.message,context,history,user.id)
    except AIProviderError as exc:
        raise HTTPException(exc.status_code, exc.message)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    except Exception: raise HTTPException(502,'AI agent is temporarily unavailable. Check backend configuration and retry later.')
    db.add_all([ChatMessage(user_id=user.id,conversation_id=data.conversation_id,role='user',content=data.message),ChatMessage(user_id=user.id,conversation_id=data.conversation_id,role='assistant',content=result['answer'])]); db.commit()
    return {'answer':result['answer'],'document_context_used':bool(context),
            'execution_mode':result.get('execution_mode','unknown'),
            'provider':result.get('provider'),'model':result.get('model'),
            'tools_used':result.get('tools_used',[])}
@app.post('/agent/plan')
def conversational_travel_plan(data:ChatRequest,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    """AI-first travel consultant entry point; stores server-side conversation and returns live tool results via LangGraph."""
    rate_limit(request,'agent_plan',12)
    prior=db.scalars(select(ChatMessage).where(ChatMessage.user_id==user.id,ChatMessage.conversation_id==data.conversation_id).order_by(ChatMessage.id.desc()).limit(12)).all()
    history=[{'role':r.role,'content':r.content} for r in reversed(prior)]
    prefs=db.scalar(select(UserPreference).where(UserPreference.user_id==user.id))
    preference_context=''
    if prefs:
        preference_context=f"Saved preferences: pace={prefs.pace}; interests={prefs.interests}; preferred destinations={prefs.preferred_destinations}; food={prefs.food_preferences}; hotel={prefs.hotel_category}; departure airport={prefs.departure_airport}; group={prefs.travel_group}; typical INR budget={prefs.typical_budget_inr}."
    context=(retrieve_user(user.id,data.message) if data.use_documents else '')
    prompt=data.message + ("\n\n"+preference_context if preference_context else '')
    try: result=answer(prompt,context,history,user.id)
    except AIProviderError as exc: raise HTTPException(exc.status_code,exc.message)
    except Exception: logger.exception('conversational_planner_failed'); raise HTTPException(502,'Itinera could not complete the planning request. Check AI configuration and provider logs.')
    db.add_all([ChatMessage(user_id=user.id,conversation_id=data.conversation_id,role='user',content=data.message),ChatMessage(user_id=user.id,conversation_id=data.conversation_id,role='assistant',content=result['answer'])]); db.commit()
    return {'answer':result['answer'],'conversation_id':data.conversation_id,'document_context_used':bool(context),'execution_mode':result.get('execution_mode'),'provider':result.get('provider'),'model':result.get('model'),'tools_used':result.get('tools_used',[]),'active_search_providers':['SerpApi / Google Flights','FX-Port'],'intent':detect_travel_intent(data.message)}

@app.post('/agent/package')
async def build_live_package(request:Request,origin:str,destination:str,departure_date:str,return_date:str,adults:int=1,budget_inr:int=0,user:User=Depends(current_user),db:Session=Depends(get_db)):
    """Fetch actual SerpApi and FX-Port discovery data; package tiers are only built from returned prices and labelled estimates."""
    rate_limit(request,'agent_package',6)
    try:
        start=date.fromisoformat(departure_date); end=date.fromisoformat(return_date)
        if end<=start: raise HTTPException(422,'Return date must be after departure date')
        if not re.fullmatch(r'[A-Za-z]{3}',origin) or not re.fullmatch(r'[A-Za-z]{3}',destination): raise HTTPException(422,'Use three-letter IATA airport codes')
        if not 1<=adults<=9: raise HTTPException(422,'Travellers must be between 1 and 9')
        flight_result=await flights(origin,destination,departure_date,adults,return_date)
        hotel_result=await hotels(destination,departure_date,return_date,adults)
    except HTTPException: raise
    except Exception as exc: logger.warning('package_live_search_failed type=%s',type(exc).__name__); raise HTTPException(502,'Live SerpApi or FX-Port search failed. No package prices were invented.')
    flight_rows=flight_result if isinstance(flight_result,list) else (flight_result.get('offers') or [])
    hotel_rows=hotel_result if isinstance(hotel_result,list) else (hotel_result.get('offers') or [])
    def price(row):
        raw=row.get('price') or row.get('amount') or row.get('total_amount')
        try: return float(str(raw).replace(',',''))
        except (TypeError,ValueError): return None
    flights_priced=sorted([x for x in flight_rows if price(x) is not None],key=price)
    hotels_priced=sorted([x for x in hotel_rows if price(x) is not None],key=price)
    nights=(end-start).days
    tiers=[]
    for label,fi,hi,activity_pp in [('budget-friendly',0,0,500),('comfort',min(1,max(0,len(flights_priced)-1)),min(1,max(0,len(hotels_priced)-1)),1000),('premium',max(0,len(flights_priced)-1),max(0,len(hotels_priced)-1),1800)]:
        f=flights_priced[fi] if flights_priced else None; h=hotels_priced[hi] if hotels_priced else None
        fp=price(f) if f else None; hp=price(h) if h else None
        activity_est=activity_pp*adults*nights; food_est=700*adults*(nights+1)
        known=[v for v in (fp,hp) if v is not None]
        total=sum(known)+activity_est+food_est
        tiers.append({'tier':label,'flight':f,'hotel':h,'flight_price_inr':fp,'hotel_search_price':hp,'food_estimate_inr':food_est,'activities_estimate_inr':activity_est,'known_and_estimated_total_inr':round(total,2),'within_budget':bool(budget_inr and len(known)==2 and total<=budget_inr),'pricing_completeness':'live flight + hotel search prices' if len(known)==2 else 'incomplete: one or more provider prices unavailable','selection_note':'This tier may share a provider result with another tier because the providers returned too few distinct priced options.' if (len(flights_priced)<3 or len(hotels_priced)<3) else 'Selected from a distinct returned provider price option.','booking_note':'Search-only options. Use the seller/external booking link; Itinera has not reserved these options.'})
    key=_idempotency_key(request,'package',{'user_id':user.id,'origin':origin,'destination':destination,'departure_date':departure_date,'return_date':return_date,'adults':adults})
    record_flight_search(db,user.id,key+'-f',origin,destination,departure_date,return_date,adults,{'offers':flight_rows,'source':'SerpApi'})
    record_hotel_search(db,user.id,key+'-h',destination,departure_date,return_date,adults,{'offers':hotel_rows,'source':'FX-Port'})
    db.commit()
    return {'destination':destination,'origin':origin,'dates':{'departure':departure_date,'return':return_date,'nights':nights},'travellers':adults,'budget_inr':budget_inr,'providers':{'flights':'SerpApi / Google Flights','hotels':'FX-Port'},'flight_results':flight_rows,'hotel_results':hotel_rows,'packages':tiers,'disclaimer':'Only provider-returned prices are live search data. Food and activity figures are estimates, not quotes. Search results do not create a booking.'}

@app.get('/agent/conversations')
def list_conversations(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(ChatMessage).where(ChatMessage.user_id==user.id).order_by(ChatMessage.id.desc()).limit(300)).all()
    seen=set(); result=[]
    for row in rows:
        if row.conversation_id not in seen:
            seen.add(row.conversation_id)
            result.append({'conversation_id':row.conversation_id,'preview':row.content[:90],'updated_at':row.created_at.isoformat() if row.created_at else None})
    return result

@app.get('/agent/history')
def chat_history(conversation_id:str='default',user:User=Depends(current_user),db:Session=Depends(get_db)):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', conversation_id): raise HTTPException(422, 'Invalid conversation ID')
    rows=db.scalars(select(ChatMessage).where(ChatMessage.user_id==user.id,ChatMessage.conversation_id==conversation_id).order_by(ChatMessage.id.desc()).limit(50)).all()
    return [{'role':x.role,'content':x.content} for x in reversed(rows)]
@app.post('/documents/upload')
async def upload_document(request:Request,file:UploadFile=File(...),replace:bool=False,user:User=Depends(current_user)):
    rate_limit(request, 'document_upload', 10)
    suffix=Path(file.filename or '').suffix.lower()
    if suffix not in ALLOWED: raise HTTPException(415,'Only PDF, TXT and MD files are supported')
    content=await file.read(MAX_UPLOAD_MB*1024*1024+1)
    if not content: raise HTTPException(400,'Uploaded document is empty')
    if len(content)>MAX_UPLOAD_MB*1024*1024: raise HTTPException(413,f'Maximum upload size is {MAX_UPLOAD_MB} MB')
    if suffix == '.pdf' and not content.startswith(b'%PDF-'):
        raise HTTPException(415,'The uploaded file does not have a valid PDF signature')
    if suffix in {'.txt','.md'}:
        try: content.decode('utf-8-sig')
        except UnicodeDecodeError: raise HTTPException(415,'TXT and Markdown documents must be valid UTF-8 text')
    try: folder=user_document_dir(user.id)
    except ValueError: raise HTTPException(500, 'Unsafe document storage configuration')
    safe_name=re.sub(r'[^A-Za-z0-9._-]','_',Path(file.filename or 'document').name)[:100]
    if safe_name in {'', '.', '..'}: raise HTTPException(400, 'Invalid filename')
    with user_document_lock(user.id) as locked_folder:
        target=locked_folder/safe_name
        if target.is_symlink(): raise HTTPException(400, 'Symbolic-link document paths are not allowed')
        if target.exists() and not replace: raise HTTPException(409,'A document with this filename already exists. Choose replace=true to replace it.')
        temp=folder/(safe_name+'.'+str(time.time_ns())+'.uploading')
        try:
            temp.write_bytes(content)
            temp.replace(target)
            invalidate_user_index(user.id)
        finally:
            if temp.exists(): temp.unlink(missing_ok=True)
    return {'filename':safe_name,'bytes':len(content),'replaced':bool(replace),'message':'Uploaded privately. Re-index documents to refresh AI retrieval.'}
@app.get('/documents')
def list_documents(user:User=Depends(current_user)):
    return list_user_documents(user.id)

@app.get('/documents/{filename}/preview')
def preview_document(filename:str,user:User=Depends(current_user)):
    safe_name=Path(filename).name
    if safe_name!=filename or safe_name in {'','.','..'}: raise HTTPException(400,'Invalid document filename')
    try: folder=user_document_dir(user.id)
    except ValueError: raise HTTPException(500,'Unsafe document storage configuration')
    with user_document_lock(user.id) as locked_folder:
        target=locked_folder/safe_name
        if target.is_symlink() or not target.is_file() or target.suffix.lower() not in ALLOWED: raise HTTPException(404,'Document not found')
        try:
            if target.suffix.lower()=='.pdf':
                from pypdf import PdfReader
                from io import BytesIO
                reader=PdfReader(BytesIO(target.read_bytes()))
                content='\n\n'.join((page.extract_text() or '') for page in reader.pages[:10])
            else: content=target.read_text(encoding='utf-8-sig')
        except Exception: raise HTTPException(422,'This document could not be previewed. The file may be scanned or malformed.')
    return {'filename':safe_name,'preview':content[:16000],'truncated':len(content)>16000,'note':'Preview is extracted text only; scanned PDF pages may require OCR.'}


@app.delete('/documents/{filename}')
def delete_document(filename:str,request:Request,user:User=Depends(current_user)):
    rate_limit(request, 'document_delete', 10)
    safe_name = Path(filename).name
    if safe_name != filename or safe_name in {'', '.', '..'}: raise HTTPException(400, 'Invalid document filename')
    try: folder = user_document_dir(user.id)
    except ValueError: raise HTTPException(500, 'Unsafe document storage configuration')
    with user_document_lock(user.id) as locked_folder:
        target = locked_folder / safe_name
        if target.is_symlink() or not target.is_file() or target.suffix.lower() not in ALLOWED:
            raise HTTPException(404, 'Document not found')
        target.unlink()
        try: invalidate_user_index(user.id)
        except ValueError: raise HTTPException(500, 'Document deleted, but the index path is unsafe; contact the administrator.')
    return {'message':'Document deleted. Re-index remaining documents before using document retrieval.'}

@app.post('/documents/ingest')
def documents_ingest(request:Request,user:User=Depends(current_user)):
    rate_limit(request, 'document_ingest', 5)
    try:
        with user_document_lock(user.id): return {'chunks_indexed':ingest_user(user.id)}
    except ValueError as e: raise HTTPException(400,str(e))
    except AIProviderError as exc: raise HTTPException(exc.status_code,exc.message)
    except Exception: raise HTTPException(502,'Document indexing failed. Check document format and AI embedding configuration.')
@app.post('/bookings/drafts')
def create_booking_draft(data:BookingDraft,user:User=Depends(current_user),db:Session=Depends(get_db)):
    if data.trip_id is not None and not db.scalar(select(Trip).where(Trip.id==data.trip_id,Trip.user_id==user.id)):
        raise HTTPException(404,'Trip not found')
    row=BookingRecord(user_id=user.id,trip_id=data.trip_id,kind=data.kind,provider=data.provider,provider_reference=data.provider_reference,status='draft',amount=data.amount,currency=data.currency,notes=data.notes)
    db.add(row); db.commit(); db.refresh(row)
    return {'id':row.id,'trip_id':row.trip_id,'status':'draft','message':'Saved as a local draft only. No provider reservation or payment was made.'}
@app.get('/bookings')
def list_booking_drafts(trip_id:int|None=None,user:User=Depends(current_user),db:Session=Depends(get_db)):
    query=select(BookingRecord).where(BookingRecord.user_id==user.id)
    if trip_id is not None:
        if not db.scalar(select(Trip).where(Trip.id==trip_id,Trip.user_id==user.id)): raise HTTPException(404,'Trip not found')
        query=query.where(BookingRecord.trip_id==trip_id)
    rows=db.scalars(query.order_by(BookingRecord.id.desc())).all()
    return [{'id':r.id,'trip_id':r.trip_id,'kind':r.kind,'provider':r.provider,'status':r.status,'amount':r.amount,'currency':r.currency,'notes':r.notes} for r in rows]

# ---------------- Milestone 3.2: budget, itinerary changes and notifications ----------------
class ItineraryModifyIn(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)

@app.get('/trips/{trip_id}/budget')
def trip_budget(trip_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    trip=db.scalar(select(Trip).where(Trip.id==trip_id,Trip.user_id==user.id))
    if not trip: raise HTTPException(404,'Trip not found')
    activities=json.loads(trip.itinerary or '[]')
    linked_ids={str(x.get('booking_id') or x.get('linked_booking_id')) for x in activities if isinstance(x,dict) and (x.get('booking_id') or x.get('linked_booking_id'))}
    activity_estimates=sum(float(x.get('cost_inr',0) or 0) for x in activities if isinstance(x,dict) and 'day' in x and str(x.get('booking_id') or x.get('linked_booking_id') or '') not in linked_ids)
    drafts=db.scalars(select(BookingRecord).where(BookingRecord.user_id==user.id,BookingRecord.trip_id==trip_id,BookingRecord.status=='draft')).all()
    flight_rows=db.scalars(select(FlightBooking).where(FlightBooking.user_id==user.id,FlightBooking.trip_id==trip_id)).all()
    hotel_rows=db.scalars(select(HotelBooking).where(HotelBooking.user_id==user.id,HotelBooking.trip_id==trip_id)).all()
    confirmed=[x for x in flight_rows+hotel_rows if x.status in {'confirmed','ticketed','reserved','reservation_created'}]
    payment_rows=db.scalars(select(Payment).where(Payment.user_id==user.id,Payment.status.in_(['fulfilled','captured','refund_pending','partially_refunded']))).all()
    paid_rows=[p for p in payment_rows if (p.flight_booking_id and any(b.id==p.flight_booking_id for b in flight_rows)) or (p.hotel_booking_id and any(b.id==p.hotel_booking_id for b in hotel_rows))]
    draft_amount=sum(float(x.amount or 0) for x in drafts)
    confirmed_amount=sum(x.amount_minor/100 for x in confirmed)
    paid_amount=0.0
    for payment_row in paid_rows:
        refunded=sum(x.amount_minor for x in db.scalars(select(Refund).where(Refund.payment_id==payment_row.id,Refund.status=='processed')).all())
        paid_amount += max(0,payment_row.amount_minor-refunded)/100
    planned_allocations = float(trip.flight_budget_inr or 0) + float(trip.hotel_budget_inr or 0) + float(trip.food_budget_inr or 0)
    remaining_after_allocations = trip.budget - planned_allocations - activity_estimates - draft_amount if trip.budget else None
    return {'trip_id':trip_id,'currency':'INR','planned_budget':trip.budget,'flight_budget_inr':trip.flight_budget_inr,'hotel_budget_inr':trip.hotel_budget_inr,'food_budget_inr':trip.food_budget_inr,'planned_category_allocations':round(planned_allocations,2),'estimated_activities':round(activity_estimates,2),'booking_drafts':round(draft_amount,2),'confirmed_bookings':round(confirmed_amount,2),'paid_bookings':round(paid_amount,2),'remaining_after_estimates':round(trip.budget-activity_estimates-draft_amount,2) if trip.budget else None,'remaining_after_allocations_and_estimates':round(remaining_after_allocations,2) if remaining_after_allocations is not None else None,'remaining_after_confirmed':round(trip.budget-confirmed_amount,2) if trip.budget else None,'remaining_after_paid':round(trip.budget-paid_amount,2) if trip.budget else None,'over_budget_after_estimates':bool(trip.budget and activity_estimates+draft_amount>trip.budget),'over_budget_after_allocations_and_estimates':bool(trip.budget and planned_allocations+activity_estimates+draft_amount>trip.budget),'over_budget_after_confirmed':bool(trip.budget and confirmed_amount>trip.budget),'over_budget_after_paid':bool(trip.budget and paid_amount>trip.budget),'note':'Category allocations, activity estimates, booking drafts, confirmed provider bookings and captured payments are reported separately. Paid amounts are not added to confirmed booking totals a second time.'}

@app.post('/agent/itinerary/{trip_id}/modify')
def modify_saved_itinerary(trip_id:int,data:ItineraryModifyIn,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    rate_limit(request,'modify_itinerary',6)
    trip=db.scalar(select(Trip).where(Trip.id==trip_id,Trip.user_id==user.id))
    if not trip: raise HTTPException(404,'Trip not found')
    try:
        from .itinerary_graph import generate_structured_itinerary as generate_itinerary_graph
        context=retrieve_user(user.id, f"Travel guidance for {trip.destination}")
        current=json.loads(trip.itinerary or '[]')
        current_context='Existing saved activities (preserve useful items unless the instruction asks to change them): '+json.dumps(current,ensure_ascii=False)
        generated=generate_itinerary_graph(title=trip.title,destination=trip.destination,start_date=trip.start_date,end_date=trip.end_date,travellers=1,budget_inr=trip.budget,pace='Balanced',interests=[],context=(context+'\n'+current_context),instruction=data.instruction)
        updated=[]
        updated=[x for x in current if not (isinstance(x,dict) and 'day' in x)]
        for day in generated.days:
            for item in day.activities:
                updated.append({'day':day.day,'date':day.date,'time':item.time,'title':item.title,'location':item.location,'category':item.category,'duration_minutes':item.duration_minutes,'cost_inr':item.cost_inr,'notes':item.notes})
        validated=validate_itinerary(updated,trip.start_date,trip.end_date,trip.budget)
        if not validated: raise ValueError('The modified itinerary is empty')
    except HTTPException: raise
    except Exception:
        logger.exception('modify_itinerary_failed')
        raise HTTPException(502,'Could not safely modify the saved itinerary. The original trip was not changed.')
    trip.itinerary=json.dumps(validated); db.add(Notification(user_id=user.id,category='itinerary',title='Itinerary updated',message=f'AI updated the itinerary for {trip.title}.')); db.commit()
    return {'trip_id':trip.id,'activities':validated,'message':'Saved itinerary updated using structured AI output. Review all suggestions before travel.'}


@app.post('/agent/itinerary/{trip_id}/days/{day_number}/regenerate')
def regenerate_itinerary_day(trip_id:int,day_number:int,data:ItineraryModifyIn,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    rate_limit(request,'regenerate_itinerary_day',8)
    trip=db.scalar(select(Trip).where(Trip.id==trip_id,Trip.user_id==user.id))
    if not trip: raise HTTPException(404,'Trip not found')
    try:
        start=date.fromisoformat(trip.start_date); end=date.fromisoformat(trip.end_date)
        if not 1 <= day_number <= (end-start).days+1: raise HTTPException(422,'Day is outside this trip.')
        from .itinerary_graph import generate_structured_itinerary as generate_itinerary_graph
        context=retrieve_user(user.id, f"Travel guidance for {trip.destination}")
        current=json.loads(trip.itinerary or '[]')
        previous=[x for x in current if isinstance(x,dict) and int(x.get('day',0) or 0)==day_number]
        from datetime import timedelta
        generated=generate_itinerary_graph(title=trip.title,destination=trip.destination,start_date=trip.start_date,end_date=trip.end_date,travellers=1,budget_inr=trip.budget,pace='Balanced',interests=[],context=context,day_number=day_number,existing_day=previous,instruction=data.instruction)
        replacement=[]
        for item in generated.days[0].activities:
            replacement.append({'day':day_number,'date':generated.days[0].date,'time':item.time,'title':item.title,'location':item.location,'category':item.category,'duration_minutes':item.duration_minutes,'cost_inr':item.cost_inr,'notes':item.notes})
        merged=[x for x in current if not (isinstance(x,dict) and int(x.get('day',0) or 0)==day_number)] + replacement
        merged=validate_itinerary(merged,trip.start_date,trip.end_date,trip.budget)
        trip.itinerary=json.dumps(merged); db.add(trip); db.commit()
        return {'trip_id':trip.id,'day':day_number,'activities':[x for x in merged if isinstance(x,dict) and int(x.get('day',0) or 0)==day_number],'preserved_other_days':True,'message':f'Day {day_number} regenerated. All other days were preserved.'}
    except HTTPException: raise
    except Exception:
        db.rollback(); logger.exception('day_regeneration_failed')
        raise HTTPException(502,'Could not regenerate this day. The saved itinerary was not changed.')


@app.post('/trips/{trip_id}/activities/{activity_index}/link-booking')
def link_activity_booking(trip_id:int,activity_index:int,booking_kind:Literal['flight','hotel','draft'],booking_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    trip=db.scalar(select(Trip).where(Trip.id==trip_id,Trip.user_id==user.id))
    if not trip: raise HTTPException(404,'Trip not found')
    if booking_kind=='draft':
        booking=db.scalar(select(BookingRecord).where(BookingRecord.id==booking_id,BookingRecord.user_id==user.id,BookingRecord.trip_id==trip_id,BookingRecord.status=='draft'))
    else:
        model=FlightBooking if booking_kind=='flight' else HotelBooking
        booking=db.scalar(select(model).where(model.id==booking_id,model.user_id==user.id,model.trip_id==trip_id))
    if not booking: raise HTTPException(404,'A booking linked to this trip was not found')
    activities=json.loads(trip.itinerary or '[]')
    if activity_index<0 or activity_index>=len(activities): raise HTTPException(404,'Activity not found')
    if not isinstance(activities[activity_index],dict) or 'day' not in activities[activity_index]: raise HTTPException(422,'Only structured activities can be linked to a booking')
    activities[activity_index]['booking_id']=booking.id; activities[activity_index]['booking_kind']=booking_kind
    trip.itinerary=json.dumps(activities); db.commit()
    return {'message':'Activity linked to booking; its estimate is excluded from the separate activity estimate to prevent double counting.'}

@app.get('/notifications')
def list_notifications(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(Notification).where(Notification.user_id==user.id).order_by(Notification.id.desc()).limit(100)).all()
    return [{'id':x.id,'category':x.category,'title':x.title,'message':x.message,'read':bool(x.read_at),'created_at':x.created_at.isoformat() if x.created_at else None} for x in rows]

@app.post('/notifications/{notification_id}/read')
def mark_notification_read(notification_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    row=db.scalar(select(Notification).where(Notification.id==notification_id,Notification.user_id==user.id))
    if not row: raise HTTPException(404,'Notification not found')
    row.read_at=datetime.now(timezone.utc); db.commit(); return {'message':'Notification marked as read'}

# ---------------- Milestone 4: provider-backed booking and payment workflows ----------------
class PassengerIn(BaseModel):
    first_name:str=Field(min_length=1,max_length=100,pattern=r'^[A-Za-z][A-Za-z .\'-]*$')
    last_name:str=Field(min_length=1,max_length=100,pattern=r'^[A-Za-z][A-Za-z .\'-]*$')
    date_of_birth:str
    gender:Literal['MALE','FEMALE']
    email:EmailStr
    country_calling_code:str=Field(pattern=r'^[1-9][0-9]{0,2}$')
    phone:str=Field(min_length=4,max_length=14,pattern=r'^[0-9]{4,14}$')
class FlightCheckoutIn(BaseModel):
    trip_id:int|None=Field(default=None,ge=1)
    offer:dict
    passengers:list[PassengerIn]=Field(min_length=1,max_length=9)
    idempotency_key:str=Field(min_length=12,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
class HotelGuestIn(BaseModel):
    title:Literal['MR','MRS','MS','MISS','MSTR']
    first_name:str=Field(min_length=1,max_length=100,pattern=r'^[A-Za-z][A-Za-z .\'-]*$')
    last_name:str=Field(min_length=1,max_length=100,pattern=r'^[A-Za-z][A-Za-z .\'-]*$')
    phone:str=Field(min_length=8,max_length=16,pattern=r'^\+[1-9][0-9]{6,14}$')
    email:EmailStr
class HotelCheckoutIn(BaseModel):
    trip_id:int|None=Field(default=None,ge=1)
    offer_id:str=Field(min_length=3,max_length=180)
    hotel_details:dict=Field(default_factory=dict)
    guests:list[HotelGuestIn]=Field(min_length=1,max_length=9)
    contact_email:EmailStr
    idempotency_key:str=Field(min_length=12,max_length=100,pattern=r'^[A-Za-z0-9_-]+$')
class PaymentVerifyIn(BaseModel):
    razorpay_order_id:str=Field(min_length=5,max_length=180)
    razorpay_payment_id:str=Field(min_length=5,max_length=180)
    razorpay_signature:str=Field(min_length=20,max_length=300)
class RefundIn(BaseModel):
    payment_id:int=Field(ge=1)
    amount_minor:int|None=Field(default=None,ge=1)
    request_key:str=Field(min_length=16,max_length=70,pattern=r'^[A-Za-z0-9_-]+$')
    reason:str=Field(default='Customer requested refund',max_length=500)

def _status(db,kind,booking,user_id,new_status,note=''):
    old=booking.status; booking.status=new_status
    db.add(BookingStatusHistory(booking_kind=kind,booking_id=booking.id,user_id=user_id,old_status=old,new_status=new_status,note=note[:500]))

def _minor_amount(value,currency):
    try: amount=float(value)
    except (TypeError,ValueError): raise HTTPException(422,'Provider offer did not contain a valid price.')
    if not math.isfinite(amount) or amount<=0: raise HTTPException(422,'Provider offer price must be positive.')
    if currency!='INR': raise HTTPException(422,'This checkout currently supports INR-priced provider offers only.')
    return int(round(amount*100))

def _payment_response(payment,booking_kind,booking_id):
    return {'booking_kind':booking_kind,'booking_id':booking_id,'payment_id':payment.id,'gateway_order_id':payment.gateway_order_id,'amount_minor':payment.amount_minor,'currency':payment.currency,'key_id':RAZORPAY_KEY_ID,'status':payment.status,'message':'Payment order created. Reservation is not confirmed until the provider confirms it.'}

def _ensure_checkout_ready(kind):
    from .commerce import razorpay_configured
    if not RAZORPAY_CHECKOUT_ENABLED: raise HTTPException(503,'Razorpay checkout is disabled. Enable only after sandbox verification and operational sign-off.')
    if kind=='flight' and (not DUFFEL_ACCESS_TOKEN or not DUFFEL_FLIGHTS_ENABLED): raise HTTPException(503,'Duffel Flight Orders are disabled. Configure the Duffel token, verify the test flow and enable DUFFEL_FLIGHTS_ENABLED before checkout. Legacy Amadeus/SerpApi search results are not accepted for new ticket orders.')
    if kind=='hotel' and (not DUFFEL_ACCESS_TOKEN or not DUFFEL_STAYS_ENABLED): raise HTTPException(503,'Duffel Stays reservation creation is disabled. Configure the Duffel token, request Stays access, complete sandbox validation and enable DUFFEL_STAYS_ENABLED.')
    try: validate_data_encryption_key()
    except Exception: raise HTTPException(503,'Configure a valid Fernet DATA_ENCRYPTION_KEY before accepting passenger or guest personal data.')
    if not razorpay_configured(): raise HTTPException(503,'Razorpay key ID, key secret and webhook secret must be configured before checkout.')

def _fulfill_captured_payment(db:Session,payment:Payment):
    from sqlalchemy import update
    from .commerce import create_flight_order, create_hotel_order, create_razorpay_refund, ProviderOutcomeUnknown
    # Atomic compare-and-set: only one webhook/checkout request can claim provider fulfillment.
    # The durable fulfillment_processing state is deliberately NOT auto-retried after a crash;
    # an operator must reconcile provider status before any further provider order request.
    claim = db.execute(update(Payment).where(Payment.id == payment.id, Payment.status == 'captured').values(status='fulfillment_processing'))
    if claim.rowcount != 1:
        db.refresh(payment)
        return
    db.commit()
    db.refresh(payment)
    flight_booking=db.get(FlightBooking,payment.flight_booking_id) if payment.flight_booking_id else None
    hotel_booking=db.get(HotelBooking,payment.hotel_booking_id) if payment.hotel_booking_id else None
    if not flight_booking and not hotel_booking: payment.status='exception'; db.commit(); return
    booking=flight_booking or hotel_booking; kind='flight' if flight_booking else 'hotel'
    if booking.status in {'confirmed','ticketed','reserved','fulfillment_processing','provider_confirmation_unknown'}: return
    _status(db,kind,booking,payment.user_id,'fulfillment_processing','Payment captured; provider booking request claimed atomically.')
    db.commit()
    try:
        if flight_booking:
            offer=json.loads(booking.offer_json); passengers=json.loads(decrypt_sensitive(booking.travelers_json))
            if DUFFEL_ACCESS_TOKEN:
                # Re-fetch the live offer after Razorpay capture, immediately before provider order creation.
                from .commerce import price_flight_offer
                latest=price_flight_offer({'id':offer.get('id')})
                latest_offer=latest.get('data') or {}
                latest_currency=str(latest_offer.get('total_currency') or '')
                latest_amount=_minor_amount(latest_offer.get('total_amount'),latest_currency)
                if latest_currency!=payment.currency or latest_amount!=payment.amount_minor:
                    raise RuntimeError('Duffel flight price changed between checkout and booking. Customer payment is being refunded; choose a fresh offer.')
                offer=latest_offer; booking.offer_json=json.dumps(offer); db.commit()
                provider_result=create_flight_order(offer,passengers,f'itinera-flight-{booking.id}')
            else:
                provider_result=create_flight_order(offer,passengers)
            data=provider_result.get('data',{}); provider_id=str(data.get('id') or '')
            records=data.get('associatedRecords') or []; pnr=str(records[0].get('reference','')) if records else str(data.get('booking_reference') or data.get('bookingReference') or '')
            if not provider_id: raise ProviderOutcomeUnknown('Amadeus response did not include a flight order ID.')
            booking.provider_order_id=provider_id; booking.provider_reference=pnr; booking.provider_details_encrypted=encrypt_sensitive(json.dumps(provider_result))
            _status(db,'flight',booking,payment.user_id,'confirmed' if DUFFEL_ACCESS_TOKEN else 'reservation_created',f'{"Duffel" if DUFFEL_ACCESS_TOKEN else "Amadeus"} returned flight order {provider_id}. Ticket issuance and post-booking handling follow the provider account entitlement.')
        else:
            offer=json.loads(booking.offer_json); guests=json.loads(decrypt_sensitive(booking.guests_json)); details=json.loads(decrypt_sensitive(booking.hotel_details_json))
            if DUFFEL_ACCESS_TOKEN:
                # Re-quote the chosen room rate after payment capture; never book against a stale pre-payment quote.
                from .commerce import price_hotel_offer
                latest=price_hotel_offer(str(offer.get('rate_id') or ''))
                latest_quote=latest.get('data') or {}
                latest_currency=str(latest_quote.get('total_currency') or '')
                latest_amount=_minor_amount(latest_quote.get('total_amount'),latest_currency)
                if latest_currency!=payment.currency or latest_amount!=payment.amount_minor:
                    raise RuntimeError('Duffel room price changed between checkout and reservation. Customer payment is being refunded; select a fresh room rate.')
                offer['offer_id']=str(latest_quote.get('id') or '')
                if not offer['offer_id']: raise RuntimeError('Duffel did not return a fresh room quote ID.')
                offer['priced_offer']=latest_quote; booking.offer_json=json.dumps(offer); db.commit()
                provider_result=create_hotel_order(str(offer.get('offer_id','')),guests,str(details.get('contact_email','')),f'itinera-hotel-{booking.id}',str(details.get('phone','')),str(details.get('client_ip','')),str(details.get('client_user_agent','')))
            else:
                provider_result=create_hotel_order(str(offer.get('offer_id','')),guests,str(details.get('contact_email','')))
            data=provider_result.get('data',{}); provider_id=str(data.get('id') or '')
            if not provider_id: raise ProviderOutcomeUnknown('Amadeus response did not include a hotel order ID.')
            booking.provider_order_id=provider_id; booking.provider_reference=str(data.get('reference','')); booking.provider_details_encrypted=encrypt_sensitive(json.dumps(provider_result))
            _status(db,'hotel',booking,payment.user_id,'reserved',f'Provider confirmed hotel order {provider_id}.')
        payment.status='fulfilled'
        db.add(Notification(user_id=payment.user_id,category='booking',title='Provider reservation created',message=(f'Your flight order was created by {booking.provider}. Verify the provider booking reference and any required ticket documents before travel. Reference: {booking.provider_reference or booking.provider_order_id}' if kind=='flight' else f'Your hotel reservation was created by the provider. Reference: {booking.provider_reference or booking.provider_order_id}')))
        db.commit()
    except Exception as exc:
        db.rollback()
        booking=db.get(FlightBooking if flight_booking else HotelBooking, booking.id); payment=db.get(Payment,payment.id)
        ambiguous=isinstance(exc,(ProviderOutcomeUnknown,requests.Timeout,requests.ConnectionError)) or (isinstance(exc,requests.HTTPError) and getattr(exc.response,'status_code',0)>=500)
        if ambiguous:
            _status(db,kind,booking,payment.user_id,'provider_confirmation_unknown','Provider response was ambiguous after payment capture. Do not retry booking or refund until provider status is reconciled.')
            payment.status='provider_review_required'
            db.add(Notification(user_id=payment.user_id,category='booking',title='Booking confirmation needs review',message='Payment was captured, but the provider response was inconclusive. Itinera has not automatically retried or refunded to avoid duplicate reservations. Support must reconcile provider status.'))
            db.commit(); return
        _status(db,kind,booking,payment.user_id,'provider_failed_refund_pending','Provider definitively rejected the booking after payment capture; refund requested.')
        payment.status='refund_pending'; db.commit()
        refund_row=Refund(payment_id=payment.id,gateway_refund_id=None,status='requesting',amount_minor=payment.amount_minor,reason='Automatic compensation after provider booking failure',idempotency_key=f'itinera-auto-refund-{payment.id}',request_key=f'auto_{payment.id}')
        db.add(refund_row); db.commit(); db.refresh(refund_row)
        try:
            refund_result=create_razorpay_refund(payment.gateway_payment_id,payment.amount_minor,f'itinera-auto-refund-{payment.id}',f'Provider booking failed: {str(exc)[:250]}')
            refund_row.gateway_refund_id=str(refund_result.get('id') or '') or None
            refund_row.status=str(refund_result.get('status','pending'))
            db.add(Notification(user_id=payment.user_id,category='refund',title='Booking could not be confirmed',message='Payment was captured, but the travel provider did not confirm the reservation. A refund request was submitted; check its status.'))
            db.commit()
        except Exception:
            refund_row.status='manual_review_required'
            db.add(Notification(user_id=payment.user_id,category='refund',title='Refund requires attention',message='Provider booking failed after payment capture. Automatic refund submission failed; support reconciliation is required.'))
            db.commit()

def _create_payment_for_booking(db,user,booking,kind,idempotency_key):
    from .commerce import create_razorpay_order
    receipt=f'itn-{kind[:1]}-{booking.id}-{int(time.time())}'[:40]
    order=create_razorpay_order(booking.amount_minor,booking.currency,receipt,{'user_id':str(user.id),'booking_kind':kind,'booking_id':str(booking.id)})
    gateway_order_id=str(order.get('id') or '')
    if not gateway_order_id: raise HTTPException(502,'Razorpay did not return an order ID.')
    payment=Payment(user_id=user.id,flight_booking_id=booking.id if kind=='flight' else None,hotel_booking_id=booking.id if kind=='hotel' else None,gateway_order_id=gateway_order_id,status='created',amount_minor=booking.amount_minor,currency=booking.currency,receipt=receipt)
    db.add(payment); db.commit(); db.refresh(payment)
    return payment

@app.post('/booking/flights/reprice')
def reprice_flight(data:dict,request:Request,user:User=Depends(current_user)):
    rate_limit(request,'flight_reprice',10)
    try:
        from .commerce import price_flight_offer
        return price_flight_offer(data.get('offer') or {})
    except Exception: raise HTTPException(409,'Flight offer could not be revalidated. Search again; no checkout was created.')

@app.post('/booking/flights/checkout')
def flight_checkout(data:FlightCheckoutIn,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    rate_limit(request,'flight_checkout',5); _ensure_checkout_ready('flight')
    if data.trip_id and not db.scalar(select(Trip).where(Trip.id==data.trip_id,Trip.user_id==user.id)): raise HTTPException(404,'Trip not found')
    existing=db.scalar(select(FlightBooking).where(FlightBooking.user_id==user.id,FlightBooking.idempotency_key==data.idempotency_key))
    if existing:
        payment=db.scalar(select(Payment).where(Payment.flight_booking_id==existing.id))
        if payment: return _payment_response(payment,'flight',existing.id)
        raise HTTPException(409,'This booking exists but no local Razorpay order is recorded. Do not create another booking. Use the payment-order reconciliation workflow to check Razorpay before retrying.')
    if len(json.dumps(data.offer))>100000: raise HTTPException(413,'Flight offer payload is too large. Search again.')
    try:
        from .commerce import price_flight_offer
        priced_response=price_flight_offer(data.offer)
        if DUFFEL_ACCESS_TOKEN:
            priced=priced_response.get('data') or {}
            if not priced.get('id'): raise ValueError('No revalidated Duffel offer returned')
            currency=str(priced.get('total_currency') or '')
            amount_minor=_minor_amount(priced.get('total_amount'),currency)
        else:
            priced=(priced_response.get('data',{}).get('flightOffers') or [None])[0]
            if not priced: raise ValueError('No priced flight offer returned')
            price=priced.get('price',{}); currency=price.get('currency','INR'); amount_minor=_minor_amount(price.get('grandTotal') or price.get('total'),currency)
    except HTTPException: raise
    except Exception: raise HTTPException(409,'Flight offer expired or repricing failed. Search again before payment.')
    expected_travellers=data.offer.get('passengers') if DUFFEL_ACCESS_TOKEN else data.offer.get('travelerPricings')
    if isinstance(expected_travellers,list) and len(expected_travellers)!=len(data.passengers): raise HTTPException(422,'Passenger count must match the selected flight offer.')
    travelers=[]; passenger_rows=[]
    for i,p in enumerate(data.passengers,1):
        try: dob=date.fromisoformat(p.date_of_birth)
        except ValueError: raise HTTPException(422,'Passenger date of birth must use YYYY-MM-DD.')
        if dob>=date.today(): raise HTTPException(422,'Passenger date of birth must be in the past.')
        gender='MALE' if p.gender=='MALE' else 'FEMALE' if p.gender=='FEMALE' else 'UNSPECIFIED'
        country_code=p.country_calling_code
        phone_number=p.phone
        if len(phone_number)<4 or len(phone_number)>14: raise HTTPException(422,'Passenger phone number must contain 4 to 14 digits.')
        travelers.append({'id':str(i),'dateOfBirth':p.date_of_birth,'name':{'firstName':p.first_name.upper(),'lastName':p.last_name.upper()},'gender':gender,'contact':{'emailAddress':str(p.email),'phones':[{'deviceType':'MOBILE','countryCallingCode':country_code,'number':phone_number}]}})
        passenger_rows.append(p)
    booking=FlightBooking(user_id=user.id,trip_id=data.trip_id,provider='Duffel' if DUFFEL_ACCESS_TOKEN else 'Amadeus',status='payment_pending',amount_minor=amount_minor,currency=currency,offer_json=json.dumps(priced),travelers_json=encrypt_sensitive(json.dumps(travelers)),idempotency_key=data.idempotency_key)
    db.add(booking); db.flush(); db.add(BookingStatusHistory(booking_kind='flight',booking_id=booking.id,user_id=user.id,old_status='created',new_status='payment_pending',note='Flight offer repriced and pending payment.'))
    for p in passenger_rows: db.add(Passenger(flight_booking_id=booking.id,first_name=encrypt_sensitive(p.first_name),last_name=encrypt_sensitive(p.last_name),date_of_birth=encrypt_sensitive(p.date_of_birth),gender=encrypt_sensitive(p.gender),email=encrypt_sensitive(str(p.email)),phone=encrypt_sensitive('+'+p.country_calling_code+p.phone)))
    db.commit(); db.refresh(booking)
    try: payment=_create_payment_for_booking(db,user,booking,'flight',data.idempotency_key)
    except Exception:
        _status(db,'flight',booking,user.id,'payment_order_failed','Razorpay order creation failed; no payment was taken.'); db.commit()
        raise HTTPException(502,'Could not create a Razorpay payment order. No payment was taken.')
    return _payment_response(payment,'flight',booking.id)

@app.post('/booking/hotels/checkout')
def hotel_checkout(data:HotelCheckoutIn,request:Request,user:User=Depends(current_user),db:Session=Depends(get_db)):
    rate_limit(request,'hotel_checkout',5); _ensure_checkout_ready('hotel')
    if data.trip_id and not db.scalar(select(Trip).where(Trip.id==data.trip_id,Trip.user_id==user.id)): raise HTTPException(404,'Trip not found')
    existing=db.scalar(select(HotelBooking).where(HotelBooking.user_id==user.id,HotelBooking.idempotency_key==data.idempotency_key))
    if existing:
        payment=db.scalar(select(Payment).where(Payment.hotel_booking_id==existing.id))
        if payment: return _payment_response(payment,'hotel',existing.id)
        raise HTTPException(409,'An idempotent hotel booking request already exists without a payment order.')
    if len(json.dumps(data.hotel_details))>4000: raise HTTPException(413,'Hotel details payload is too large.')
    allowed_details={'hotel','check_in','check_out','room_description','board_type','special_request'}
    if set(data.hotel_details)-allowed_details: raise HTTPException(422,'Unsupported hotel details fields.')
    for value in data.hotel_details.values():
        if not isinstance(value,str) or len(value)>500: raise HTTPException(422,'Hotel detail values must be text under 500 characters.')
    try:
        from .commerce import price_hotel_offer
        priced=price_hotel_offer(data.offer_id); raw=priced.get('data',priced)
        if DUFFEL_ACCESS_TOKEN:
            chosen=raw
            quote_id=str(chosen.get('id') or '')
            if not quote_id: raise ValueError('Duffel quote response did not include a quote ID.')
            currency=str(chosen.get('total_currency') or '')
            amount_minor=_minor_amount(chosen.get('total_amount'),currency)
        else:
            offers=raw.get('offers') or [raw]
            chosen=next((x for x in offers if str(x.get('id'))==data.offer_id),None)
            if not chosen: raise ValueError('Repriced hotel offer ID does not match the selected offer.')
            expected_guests=(chosen.get('guests') or {}).get('adults')
            if expected_guests is not None and int(expected_guests)!=len(data.guests): raise ValueError('Guest count does not match the repriced hotel offer.')
            price=chosen.get('price',{}); currency=price.get('currency','INR'); amount_minor=_minor_amount(price.get('total'),currency)
    except Exception: raise HTTPException(409,'Hotel offer could not be revalidated. Search again and select a current offer.')
    guests=[g.model_dump() for g in data.guests]
    booking=HotelBooking(user_id=user.id,trip_id=data.trip_id,provider='Duffel Stays' if DUFFEL_ACCESS_TOKEN else 'Amadeus',status='payment_pending',amount_minor=amount_minor,currency=currency,offer_json=json.dumps({'offer_id':quote_id if DUFFEL_ACCESS_TOKEN else data.offer_id,'rate_id':data.offer_id,'priced_offer':chosen}),guests_json=encrypt_sensitive(json.dumps(guests)),hotel_details_json=encrypt_sensitive(json.dumps({'contact_email':str(data.contact_email),'phone':guests[0].get('phone',''),'client_ip':request.client.host if request.client else '', 'client_user_agent':request.headers.get('user-agent','')[:500],**data.hotel_details})),idempotency_key=data.idempotency_key)
    db.add(booking); db.flush(); db.add(BookingStatusHistory(booking_kind='hotel',booking_id=booking.id,user_id=user.id,old_status='created',new_status='payment_pending',note='Hotel offer repriced and pending payment.')); db.commit(); db.refresh(booking)
    try: payment=_create_payment_for_booking(db,user,booking,'hotel',data.idempotency_key)
    except Exception:
        _status(db,'hotel',booking,user.id,'payment_order_failed','Razorpay order creation failed; no payment was taken.'); db.commit()
        raise HTTPException(502,'Could not create a Razorpay payment order. No payment was taken.')
    return _payment_response(payment,'hotel',booking.id)

@app.post('/payments/verify')
def verify_payment(data:PaymentVerifyIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    from .commerce import verify_checkout_signature
    payment=db.scalar(select(Payment).where(Payment.gateway_order_id==data.razorpay_order_id,Payment.user_id==user.id))
    if not payment: raise HTTPException(404,'Payment order not found')
    if not verify_checkout_signature(data.razorpay_order_id,data.razorpay_payment_id,data.razorpay_signature): raise HTTPException(400,'Payment signature verification failed.')
    from .commerce import fetch_razorpay_payment
    try:
        gateway_payment=fetch_razorpay_payment(data.razorpay_payment_id)
    except Exception: raise HTTPException(502,'Could not verify payment status with Razorpay. The booking will remain unfulfilled until a verified webhook or status check arrives.')
    try: gateway_amount=int(gateway_payment.get('amount',-1))
    except (TypeError,ValueError): gateway_amount=-1
    if gateway_payment.get('order_id') != payment.gateway_order_id or gateway_amount != payment.amount_minor or gateway_payment.get('currency') != payment.currency:
        raise HTTPException(400,'Razorpay payment does not match this order amount/currency.')
    if gateway_payment.get('status') != 'captured':
        raise HTTPException(409,'Razorpay has not marked this payment as captured. No travel booking was submitted.')
    # Conditional transition: verification can never reset an active/finished fulfillment.
    from sqlalchemy import update
    eligible={'created','failed','payment_order_failed'}
    claim=db.execute(update(Payment).where(Payment.id==payment.id,Payment.status.in_(eligible)).values(
        gateway_payment_id=data.razorpay_payment_id,status='captured'))
    db.commit()
    db.refresh(payment)
    if claim.rowcount == 1:
        _fulfill_captured_payment(db,payment)
        db.refresh(payment)
    return {'payment_id':payment.id,'status':payment.status,'message':'Payment signature verified. Booking status is determined separately by the travel provider.'}

@app.post('/webhooks/razorpay')
async def razorpay_webhook(request:Request,db:Session=Depends(get_db)):
    from .commerce import verify_webhook_signature
    raw=await request.body(); signature=request.headers.get('X-Razorpay-Signature','')
    if not verify_webhook_signature(raw,signature): raise HTTPException(400,'Invalid Razorpay webhook signature.')
    try: payload=json.loads(raw); event=payload.get('event','unknown')
    except Exception: raise HTTPException(400,'Invalid webhook JSON.')
    # Razorpay's event-id header is not part of the signed body. Use a canonical
    # hash of the signature-verified body as the deduplication identity instead.
    canonical_payload=json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    canonical_hash=hashlib.sha256(canonical_payload).hexdigest()
    event_id='body-'+canonical_hash
    # Durable lease + atomic claim. A second worker cannot claim an unexpired event.
    from sqlalchemy import update, or_
    now=datetime.now(timezone.utc); lease=now+__import__('datetime').timedelta(seconds=WEBHOOK_LEASE_SECONDS); claim_token=uuid.uuid4().hex
    event_row=db.scalar(select(PaymentWebhookEvent).where(PaymentWebhookEvent.gateway_event_id==event_id))
    if event_row is None:
        event_row=PaymentWebhookEvent(gateway_event_id=event_id,event_type=event,payload_hash=canonical_hash,processed=False,status='pending',attempts=0)
        db.add(event_row)
        try: db.commit()
        except IntegrityError:
            db.rollback()
    current_event=db.scalar(select(PaymentWebhookEvent).where(PaymentWebhookEvent.gateway_event_id==event_id))
    if current_event and current_event.payload_hash != canonical_hash:
        raise HTTPException(409,'Webhook event ID was previously received with a different payload.')
    claim=db.execute(update(PaymentWebhookEvent).where(
        PaymentWebhookEvent.gateway_event_id==event_id,
        PaymentWebhookEvent.processed.is_(False),
        or_(PaymentWebhookEvent.status.in_(['pending','failed']),
            (PaymentWebhookEvent.status=='processing') & ((PaymentWebhookEvent.lease_expires_at.is_(None)) | (PaymentWebhookEvent.lease_expires_at < now)))
    ).values(status='processing',attempts=PaymentWebhookEvent.attempts+1,last_error='',lease_expires_at=lease,lease_token=claim_token))
    db.commit()
    if claim.rowcount != 1:
        row=db.scalar(select(PaymentWebhookEvent).where(PaymentWebhookEvent.gateway_event_id==event_id))
        return {'received':True,'duplicate':True,'status':row.status if row else 'unknown'}
    heartbeat_stop = threading.Event()
    def renew_webhook_lease():
        while not heartbeat_stop.wait(WEBHOOK_HEARTBEAT_SECONDS):
            try:
                with SessionLocal.begin() as lease_db:
                    lease_db.execute(update(PaymentWebhookEvent).where(PaymentWebhookEvent.gateway_event_id==event_id, PaymentWebhookEvent.status=='processing', PaymentWebhookEvent.lease_token==claim_token).values(lease_expires_at=datetime.now(timezone.utc)+__import__('datetime').timedelta(seconds=WEBHOOK_LEASE_SECONDS)))
            except Exception: logger.exception('webhook_lease_renewal_failed event_id=%s', event_id)
    heartbeat_thread=threading.Thread(target=renew_webhook_lease,daemon=True); heartbeat_thread.start()
    try:
        entity=((payload.get('payload') or {}).get('payment') or {}).get('entity') or {}
        order_id=entity.get('order_id'); payment=db.scalar(select(Payment).where(Payment.gateway_order_id==order_id)) if order_id else None
        if payment and event == 'payment.captured':
            if payment.status == 'provider_review_required':
                finished=db.execute(update(PaymentWebhookEvent).where(PaymentWebhookEvent.gateway_event_id==event_id, PaymentWebhookEvent.status=='processing', PaymentWebhookEvent.lease_token==claim_token).values(processed=True,status='processed',processed_at=datetime.now(timezone.utc),lease_expires_at=None,lease_token='',last_error='')); db.commit(); heartbeat_stop.set(); heartbeat_thread.join(timeout=1)
                if finished.rowcount != 1: raise HTTPException(409,'Webhook processing lease was lost; reconciliation is required.')
                return {'received':True,'reconciliation_required':True}
            try: event_amount=int(entity.get('amount',-1))
            except (TypeError,ValueError): event_amount=-1
            if event_amount != payment.amount_minor or entity.get('currency') != payment.currency or entity.get('status') != 'captured':
                raise HTTPException(400,'Webhook payment amount, currency or capture status does not match the local order.')
            from sqlalchemy import update
            capture=db.execute(update(Payment).where(Payment.id==payment.id,Payment.status.in_(['created','failed','payment_order_failed'])).values(
                gateway_payment_id=str(entity.get('id') or payment.gateway_payment_id),status='captured'))
            db.commit()
            if capture.rowcount == 1:
                db.refresh(payment); _fulfill_captured_payment(db,payment)
        elif payment and event=='payment.failed':
            failed_claim=db.execute(update(Payment).where(Payment.id==payment.id,Payment.status.in_(['created','payment_order_failed'])).values(status='failed'))
            if failed_claim.rowcount == 1:
                if payment.flight_booking_id:
                    b=db.get(FlightBooking,payment.flight_booking_id); _status(db,'flight',b,payment.user_id,'payment_failed','Razorpay reported payment failure.')
                if payment.hotel_booking_id:
                    b=db.get(HotelBooking,payment.hotel_booking_id); _status(db,'hotel',b,payment.user_id,'payment_failed','Razorpay reported payment failure.')
                db.add(Notification(user_id=payment.user_id,category='payment',title='Payment failed',message='Razorpay reported that this payment attempt failed. No provider reservation was submitted.'))
                db.commit()
        elif event.startswith('refund.'):
            refund_entity=((payload.get('payload') or {}).get('refund') or {}).get('entity') or {}
            refund=db.scalar(select(Refund).where(Refund.gateway_refund_id==refund_entity.get('id')))
            if refund:
                previous_status=refund.status
                refund.status=str(refund_entity.get('status',event.split('.')[-1])); db.commit()
                if refund.status=='processed':
                    pay=db.get(Payment,refund.payment_id)
                    processed_total=sum(x.amount_minor for x in db.scalars(select(Refund).where(Refund.payment_id==pay.id,Refund.status=='processed')).all())
                    pay.status='refunded' if processed_total>=pay.amount_minor else 'partially_refunded'
                    if previous_status != 'processed':
                        db.add(Notification(user_id=pay.user_id,category='refund',title='Refund processed',message=f'Razorpay processed a refund of INR {refund.amount_minor/100:.2f}.'))
                    db.commit()
        finished=db.execute(update(PaymentWebhookEvent).where(PaymentWebhookEvent.gateway_event_id==event_id, PaymentWebhookEvent.status=='processing', PaymentWebhookEvent.lease_token==claim_token).values(processed=True,status='processed',processed_at=datetime.now(timezone.utc),lease_expires_at=None,lease_token='',last_error='')); db.commit(); heartbeat_stop.set(); heartbeat_thread.join(timeout=1)
        if finished.rowcount != 1: raise HTTPException(409,'Webhook processing lease was lost; manual reconciliation is required.')
        return {'received':True,'processed':True}


    except Exception as exc:
        heartbeat_stop.set()
        if 'heartbeat_thread' in locals(): heartbeat_thread.join(timeout=1)
        db.rollback()
        db.execute(update(PaymentWebhookEvent).where(PaymentWebhookEvent.gateway_event_id==event_id, PaymentWebhookEvent.status=='processing', PaymentWebhookEvent.lease_token==claim_token, PaymentWebhookEvent.processed.is_(False)).values(status='failed',last_error=str(exc)[:1000],lease_expires_at=None,lease_token=''))
        db.commit()
        logger.exception('razorpay_webhook_processing_failed event_id=%s', event_id)
        raise

def _require_payment_admin(user:User):
    raise HTTPException(403,'Customer accounts cannot authorize admin operations. Use the separate admin login.')

@app.post('/admin/auth/login')
def admin_login(data:Credentials,request:Request,db:Session=Depends(get_db)):
    rate_limit(request,'admin_login',5)
    if not _admin_auth_configured():
        raise HTTPException(503,'Admin authentication is not configured.')
    if str(data.email).lower() != ADMIN_EMAIL or not verify_admin_password(data.password,ADMIN_PASSWORD_HASH):
        raise HTTPException(401,'Incorrect admin email or password')
    now=datetime.now(timezone.utc)
    token_id=uuid.uuid4().hex
    expires_at=now+timedelta(minutes=30)
    session=AdminSession(token_id=token_id,email=ADMIN_EMAIL,expires_at=expires_at)
    db.add(session)
    db.commit()
    token=create_admin_token(ADMIN_EMAIL,token_id,ADMIN_JWT_SECRET)
    return {'token':token,'email':ADMIN_EMAIL,'expires_at':expires_at.isoformat()}

@app.get('/admin/auth/me')
def admin_me(admin:AdminSession=Depends(current_admin)):
    return {'email':admin.email,'expires_at':admin.expires_at.isoformat() if admin.expires_at else None}

@app.post('/admin/auth/logout')
def admin_logout(admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    admin.revoked_at=datetime.now(timezone.utc)
    db.commit()
    return {'message':'Admin session ended.'}

@app.get('/admin/payments/reconciliation')
def admin_payment_reconciliation(admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    rows=db.scalars(select(Payment).where(Payment.status.in_(['order_creation_unknown','provider_review_required','fulfillment_processing','refund_pending'])).order_by(Payment.id.desc()).limit(200)).all()
    return [{'payment_id':p.id,'user_id':p.user_id,'order_id':p.gateway_order_id,'payment_id_gateway':p.gateway_payment_id,'status':p.status,'amount_minor':p.amount_minor,'flight_booking_id':p.flight_booking_id,'hotel_booking_id':p.hotel_booking_id} for p in rows]

@app.get('/admin/refunds')
def admin_refund_queue(admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    rows=db.scalars(select(Refund).where(Refund.status.in_(['requesting','pending','manual_review_required','failed'])).order_by(Refund.id.desc()).limit(200)).all()
    return [{'refund_id':r.id,'payment_id':r.payment_id,'provider_refund_id':r.gateway_refund_id,'amount_minor':r.amount_minor,'status':r.status,'request_key':r.request_key} for r in rows]

@app.post('/admin/refunds/{refund_id}/retry')
def admin_retry_refund(refund_id:int,admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    if not RAZORPAY_CHECKOUT_ENABLED:
        raise HTTPException(409,'Razorpay payment and refund operations are disabled; existing records are read-only.')
    from .commerce import create_razorpay_refund
    refund=db.get(Refund,refund_id)
    if not refund: raise HTTPException(404,'Refund not found')
    if refund.status not in {'failed','manual_review_required'} or refund.gateway_refund_id:
        raise HTTPException(409,'Only unresolved refunds without a provider refund ID can be retried after reconciliation.')
    payment=db.get(Payment,refund.payment_id)
    # Same idempotency key is deliberately reused for the same refund request.
    try:
        result=create_razorpay_refund(payment.gateway_payment_id,refund.amount_minor,refund.idempotency_key,refund.reason)
        refund.gateway_refund_id=str(result.get('id') or '') or None
        refund.status=str(result.get('status','pending')); db.commit()
        return {'refund_id':refund.id,'provider_refund_id':refund.gateway_refund_id,'status':refund.status}
    except Exception:
        refund.status='manual_review_required'; db.commit()
        raise HTTPException(502,'Refund retry outcome is unknown. It remains in the admin reconciliation queue.')

@app.post('/admin/operations/recover-webhooks')
def enqueue_webhook_recovery(admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    job=OperationalJob(job_type='recover_expired_webhook_leases',payload_json='{}',status='pending')
    db.add(job); db.commit(); db.refresh(job)
    return {'job_id':job.id,'status':job.status,'message':'Recovery job queued in the database outbox; Redis worker will dispatch it.'}

@app.get('/admin/operations/summary')
def admin_operations_summary(admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    from sqlalchemy import func
    webhook_counts = {status: db.scalar(select(func.count()).select_from(PaymentWebhookEvent).where(PaymentWebhookEvent.status==status)) or 0 for status in ['pending','processing','processed','failed']}
    refund_counts = {status: db.scalar(select(func.count()).select_from(Refund).where(Refund.status==status)) or 0 for status in ['requesting','pending','processed','failed','manual_review_required']}
    job_counts = {status: db.scalar(select(func.count()).select_from(OperationalJob).where(OperationalJob.status==status)) or 0 for status in ['pending','dispatching','retry','completed','failed']}
    from .ops import component_status
    try: runtime={'worker':component_status('worker'),'beat':component_status('beat')}
    except Exception: runtime={'worker':{'healthy':False,'instances':0},'beat':{'healthy':False,'instances':0}}
    return {'webhooks':webhook_counts,'refunds':refund_counts,'jobs':job_counts,'runtime':runtime,'live_switches':{'razorpay_checkout':RAZORPAY_CHECKOUT_ENABLED,'provider_flight_booking':False,'provider_hotel_booking':False}}

@app.get('/admin/bookings/reconciliation')
def admin_booking_reconciliation(admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    flights_rows=db.scalars(select(FlightBooking).where(FlightBooking.status.in_(['provider_review_required','reservation_created','fulfillment_processing','booking_unknown'])).order_by(FlightBooking.id.desc()).limit(100)).all()
    hotels_rows=db.scalars(select(HotelBooking).where(HotelBooking.status.in_(['provider_review_required','reservation_created','fulfillment_processing','booking_unknown'])).order_by(HotelBooking.id.desc()).limit(100)).all()
    return ([{'kind':'flight','booking_id':b.id,'user_id':b.user_id,'provider_order_id':b.provider_order_id,'provider_reference':b.provider_reference,'status':b.status} for b in flights_rows] + [{'kind':'hotel','booking_id':b.id,'user_id':b.user_id,'provider_order_id':b.provider_order_id,'provider_reference':b.provider_reference,'status':b.status} for b in hotels_rows])

@app.post('/admin/bookings/flight/{booking_id}/provider-lookup')
def admin_flight_provider_lookup(booking_id:int,admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    booking=db.get(FlightBooking,booking_id)
    if not booking: raise HTTPException(404,'Flight booking not found')
    if not booking.provider_order_id: raise HTTPException(409,'No provider order reference exists; manual supplier investigation is required.')
    try:
        from .commerce import retrieve_flight_order
        result=retrieve_flight_order(booking.provider_order_id)
        return {'booking_id':booking.id,'local_status':booking.status,'provider_order_id':booking.provider_order_id,'provider_result':result,'note':'Read-only provider lookup. No booking is resubmitted and no ticket issuance is inferred.'}
    except Exception:
        logger.exception('admin_provider_lookup_failed booking_id=%s', booking_id)
        raise HTTPException(502,'Provider lookup failed. Local booking state was not changed.')

def _admin_page(items, total: int, limit: int, offset: int) -> dict:
    return {'items':items,'total':total,'limit':limit,'offset':offset}

def _admin_iso(value) -> str | None:
    return value.isoformat() if value else None

def _literal_search(column, value: str):
    escaped=value.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
    return column.ilike(f'%{escaped}%', escape='\\')

def _decoded_list(value: str) -> list:
    try:
        result=json.loads(value or '[]')
        return result if isinstance(result,list) else []
    except (TypeError,ValueError):
        return []

def _safe_booking_details(*values: str) -> dict:
    allowed={'origin','destination','departure_date','return_date','departure','arrival','hotel','city','check_in','check_out','adults','travellers'}
    details={}
    for raw in values:
        try:
            data=json.loads(raw or '{}')
        except (TypeError,ValueError):
            continue
        if not isinstance(data,dict):
            continue
        for key in allowed:
            value=data.get(key)
            if isinstance(value,(str,int,float,bool)):
                details[key]=value
    return details

@app.get('/admin/dashboard/overview')
def admin_dashboard_overview(admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    user_count=db.scalar(select(func.count(User.id))) or 0
    flight_search_count=db.scalar(select(func.count(FlightSearchHistory.id))) or 0
    hotel_search_count=db.scalar(select(func.count(HotelSearchHistory.id))) or 0
    draft_count=db.scalar(select(func.count(BookingRecord.id))) or 0
    flight_booking_count=db.scalar(select(func.count(FlightBooking.id))) or 0
    hotel_booking_count=db.scalar(select(func.count(HotelBooking.id))) or 0
    confirmed_statuses=('confirmed','ticketed','reserved')
    failed_statuses=('failed','booking_failed','payment_failed','reservation_failed','provider_failed')
    confirmed_count=sum(
        db.scalar(select(func.count(model.id)).where(model.status.in_(confirmed_statuses))) or 0
        for model in (FlightBooking,HotelBooking)
    )
    pending_drafts=db.scalar(select(func.count(BookingRecord.id)).where(BookingRecord.status.in_(('draft','pending')))) or 0
    failed_count=sum(
        db.scalar(select(func.count(model.id)).where(model.status.in_(failed_statuses))) or 0
        for model in (BookingRecord,FlightBooking,HotelBooking)
    )

    activity=[]
    for user, in db.execute(select(User).order_by(User.created_at.desc(),User.id.desc()).limit(10)).all():
        activity.append({'type':'account','summary':'Account registered','user_id':user.id,'user_email':user.email,'created_at':_admin_iso(user.created_at)})
    for trip,user_email in db.execute(select(Trip,User.email).join(User,User.id==Trip.user_id).order_by(Trip.created_at.desc(),Trip.id.desc()).limit(10)).all():
        activity.append({'type':'trip','summary':f'Trip saved: {trip.destination}','user_id':trip.user_id,'user_email':user_email,'created_at':_admin_iso(trip.created_at)})
    for history,user_email in db.execute(select(FlightSearchHistory,User.email).join(User,User.id==FlightSearchHistory.user_id).order_by(FlightSearchHistory.created_at.desc(),FlightSearchHistory.id.desc()).limit(10)).all():
        activity.append({'type':'flight_search','summary':f'Flight search: {history.origin} → {history.destination}','user_id':history.user_id,'user_email':user_email,'created_at':_admin_iso(history.created_at)})
    for history,user_email in db.execute(select(HotelSearchHistory,User.email).join(User,User.id==HotelSearchHistory.user_id).order_by(HotelSearchHistory.created_at.desc(),HotelSearchHistory.id.desc()).limit(10)).all():
        activity.append({'type':'hotel_search','summary':f'Hotel search: {history.city}','user_id':history.user_id,'user_email':user_email,'created_at':_admin_iso(history.created_at)})
    for booking,user_email in db.execute(select(BookingRecord,User.email).join(User,User.id==BookingRecord.user_id).order_by(BookingRecord.created_at.desc(),BookingRecord.id.desc()).limit(10)).all():
        activity.append({'type':'booking_draft','summary':f'{booking.kind.title()} draft · {booking.status}','user_id':booking.user_id,'user_email':user_email,'created_at':_admin_iso(booking.created_at)})
    for model,kind in ((FlightBooking,'Flight'),(HotelBooking,'Hotel')):
        for booking,user_email in db.execute(select(model,User.email).join(User,User.id==model.user_id).order_by(model.created_at.desc(),model.id.desc()).limit(10)).all():
            activity.append({'type':'provider_booking','summary':f'{kind} provider record · {booking.status}','user_id':booking.user_id,'user_email':user_email,'created_at':_admin_iso(booking.created_at)})
    activity.sort(key=lambda item:item['created_at'] or '',reverse=True)
    return {
        'total_registered_users':user_count,
        'total_travel_enquiries':db.scalar(select(func.count(TravelEnquiry.id))) or 0,
        'total_flight_searches':flight_search_count,
        'total_hotel_searches':hotel_search_count,
        'total_booking_records':draft_count+flight_booking_count+hotel_booking_count,
        'confirmed_bookings':confirmed_count,
        'pending_booking_drafts':pending_drafts,
        'failed_booking_attempts':failed_count,
        'search_history_note':'Flight and hotel history is collected from migration 0008 onward; earlier searches were not persisted.',
        'recent_activity':activity[:25],
    }

@app.get('/admin/users')
def admin_list_users(
    admin:AdminSession=Depends(current_admin),
    db:Session=Depends(get_db),
    q:str|None=Query(default=None,max_length=255),
    limit:int=Query(default=50,ge=1,le=100),
    offset:int=Query(default=0,ge=0),
):
    filters=[_literal_search(User.email,q.strip())] if q and q.strip() else []
    total=db.scalar(select(func.count(User.id)).where(*filters)) or 0
    rows=db.scalars(select(User).where(*filters).order_by(User.created_at.desc(),User.id.desc()).offset(offset).limit(limit)).all()
    items=[{'id':u.id,'name':None,'email':u.email,'registered_at':_admin_iso(u.created_at),'account_status':None} for u in rows]
    return _admin_page(items,total,limit,offset)

@app.get('/admin/users/{user_id}')
def admin_user_details(user_id:int,admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    user=db.get(User,user_id)
    if not user:
        raise HTTPException(404,'User not found')
    trips=db.scalars(select(Trip).where(Trip.user_id==user.id).order_by(Trip.created_at.desc(),Trip.id.desc()).limit(50)).all()
    return {
        'id':user.id,
        'name':None,
        'email':user.email,
        'registered_at':_admin_iso(user.created_at),
        'account_status':None,
        'trips':[{'id':trip.id,'title':trip.title,'destination':trip.destination,'start_date':trip.start_date,'end_date':trip.end_date,'created_at':_admin_iso(trip.created_at)} for trip in trips],
        'flight_search_count':db.scalar(select(func.count(FlightSearchHistory.id)).where(FlightSearchHistory.user_id==user.id)) or 0,
        'hotel_search_count':db.scalar(select(func.count(HotelSearchHistory.id)).where(HotelSearchHistory.user_id==user.id)) or 0,
    }

@app.get('/admin/flights/search-history')
def admin_flight_search_history(
    admin:AdminSession=Depends(current_admin),
    db:Session=Depends(get_db),
    q:str|None=Query(default=None,max_length=255),
    origin:str|None=Query(default=None,min_length=3,max_length=3),
    destination:str|None=Query(default=None,min_length=3,max_length=3),
    user_id:int|None=Query(default=None,ge=1),
    limit:int=Query(default=50,ge=1,le=100),
    offset:int=Query(default=0,ge=0),
):
    filters=[]
    if origin: filters.append(FlightSearchHistory.origin==origin.upper())
    if destination: filters.append(FlightSearchHistory.destination==destination.upper())
    if user_id: filters.append(FlightSearchHistory.user_id==user_id)
    if q and q.strip():
        term=q.strip()
        filters.append(or_(_literal_search(User.email,term),_literal_search(FlightSearchHistory.origin,term),_literal_search(FlightSearchHistory.destination,term)))
    base=select(FlightSearchHistory,User.email).join(User,User.id==FlightSearchHistory.user_id).where(*filters)
    total=db.scalar(select(func.count(FlightSearchHistory.id)).join(User,User.id==FlightSearchHistory.user_id).where(*filters)) or 0
    rows=db.execute(base.order_by(FlightSearchHistory.created_at.desc(),FlightSearchHistory.id.desc()).offset(offset).limit(limit)).all()
    items=[{
        'id':row.id,'user_id':row.user_id,'user_name':None,'user_email':email,
        'origin':row.origin,'destination':row.destination,'departure_date':row.departure_date,
        'return_date':row.return_date,'adults':row.adults,'provider':row.provider,
        'search_timestamp':_admin_iso(row.created_at),'result_count':row.results_count,
        'results':_decoded_list(row.results_json),
    } for row,email in rows]
    return _admin_page(items,total,limit,offset)

@app.get('/admin/hotels/search-history')
def admin_hotel_search_history(
    admin:AdminSession=Depends(current_admin),
    db:Session=Depends(get_db),
    q:str|None=Query(default=None,max_length=255),
    city:str|None=Query(default=None,max_length=100),
    user_id:int|None=Query(default=None,ge=1),
    limit:int=Query(default=50,ge=1,le=100),
    offset:int=Query(default=0,ge=0),
):
    filters=[]
    if city and city.strip(): filters.append(_literal_search(HotelSearchHistory.city,city.strip()))
    if user_id: filters.append(HotelSearchHistory.user_id==user_id)
    if q and q.strip():
        term=q.strip()
        filters.append(or_(_literal_search(User.email,term),_literal_search(HotelSearchHistory.city,term)))
    base=select(HotelSearchHistory,User.email).join(User,User.id==HotelSearchHistory.user_id).where(*filters)
    total=db.scalar(select(func.count(HotelSearchHistory.id)).join(User,User.id==HotelSearchHistory.user_id).where(*filters)) or 0
    rows=db.execute(base.order_by(HotelSearchHistory.created_at.desc(),HotelSearchHistory.id.desc()).offset(offset).limit(limit)).all()
    items=[{
        'id':row.id,'user_id':row.user_id,'user_name':None,'user_email':email,
        'city':row.city,'check_in':row.check_in,'check_out':row.check_out,'adults':row.adults,
        'provider':row.provider,'search_timestamp':_admin_iso(row.created_at),
        'result_count':row.results_count,'results':_decoded_list(row.results_json),
    } for row,email in rows]
    return _admin_page(items,total,limit,offset)

@app.get('/admin/bookings')
def admin_booking_records(
    admin:AdminSession=Depends(current_admin),
    db:Session=Depends(get_db),
    kind:Literal['draft','flight','hotel']=Query(default='draft'),
    status:str|None=Query(default=None,max_length=40),
    q:str|None=Query(default=None,max_length=255),
    limit:int=Query(default=50,ge=1,le=100),
    offset:int=Query(default=0,ge=0),
):
    term=q.strip() if q and q.strip() else None
    if kind=='draft':
        filters=[]
        if status: filters.append(BookingRecord.status==status)
        if term: filters.append(or_(_literal_search(User.email,term),_literal_search(BookingRecord.kind,term),_literal_search(Trip.destination,term),_literal_search(Trip.title,term)))
        total=db.scalar(select(func.count(BookingRecord.id)).join(User,User.id==BookingRecord.user_id).outerjoin(Trip,Trip.id==BookingRecord.trip_id).where(*filters)) or 0
        rows=db.execute(select(BookingRecord,User.email,Trip).join(User,User.id==BookingRecord.user_id).outerjoin(Trip,Trip.id==BookingRecord.trip_id).where(*filters).order_by(BookingRecord.created_at.desc(),BookingRecord.id.desc()).offset(offset).limit(limit)).all()
        items=[{
            'id':booking.id,'record_type':'booking_draft','user_id':booking.user_id,'user_email':email,
            'kind':booking.kind,'provider':booking.provider,'status':booking.status,
            'amount':booking.amount,'currency':booking.currency,'created_at':_admin_iso(booking.created_at),
            'travel_details':({'trip_title':trip.title,'destination':trip.destination,'start_date':trip.start_date,'end_date':trip.end_date} if trip else {}),
        } for booking,email,trip in rows]
    else:
        model=FlightBooking if kind=='flight' else HotelBooking
        filters=[]
        if status: filters.append(model.status==status)
        if term:
            filters.append(or_(_literal_search(User.email,term),_literal_search(model.provider,term),_literal_search(model.status,term)))
        total=db.scalar(select(func.count(model.id)).join(User,User.id==model.user_id).where(*filters)) or 0
        rows=db.execute(select(model,User.email).join(User,User.id==model.user_id).where(*filters).order_by(model.created_at.desc(),model.id.desc()).offset(offset).limit(limit)).all()
        items=[{
            'id':booking.id,'record_type':'provider_booking','user_id':booking.user_id,'user_email':email,
            'kind':kind,'provider':booking.provider,'status':booking.status,
            'amount':booking.amount_minor/100,'currency':booking.currency,'created_at':_admin_iso(booking.created_at),
            'travel_details':_safe_booking_details(booking.offer_json,booking.hotel_details_json) if kind=='hotel' else _safe_booking_details(booking.offer_json),
            'confirmed':booking.status in {'confirmed','ticketed','reserved'},
        } for booking,email in rows]
    return _admin_page(items,total,limit,offset)

@app.get('/admin/payments')
def admin_payment_records(
    admin:AdminSession=Depends(current_admin),
    db:Session=Depends(get_db),
    status:str|None=Query(default=None,max_length=40),
    limit:int=Query(default=50,ge=1,le=100),
    offset:int=Query(default=0,ge=0),
):
    filters=[Payment.status==status] if status else []
    total=db.scalar(select(func.count(Payment.id)).where(*filters)) or 0
    rows=db.execute(select(Payment,User.email).join(User,User.id==Payment.user_id).where(*filters).order_by(Payment.created_at.desc(),Payment.id.desc()).offset(offset).limit(limit)).all()
    items=[{'id':payment.id,'user_id':payment.user_id,'user_email':email,'status':payment.status,'amount':payment.amount_minor/100,'currency':payment.currency,'created_at':_admin_iso(payment.created_at),'flight_booking_id':payment.flight_booking_id,'hotel_booking_id':payment.hotel_booking_id} for payment,email in rows]
    return _admin_page(items,total,limit,offset)

@app.get('/admin/refunds/records')
def admin_refund_records(
    admin:AdminSession=Depends(current_admin),
    db:Session=Depends(get_db),
    status:str|None=Query(default=None,max_length=40),
    limit:int=Query(default=50,ge=1,le=100),
    offset:int=Query(default=0,ge=0),
):
    filters=[Refund.status==status] if status else []
    total=db.scalar(select(func.count(Refund.id)).join(Payment,Payment.id==Refund.payment_id).where(*filters)) or 0
    rows=db.execute(select(Refund,Payment,User.email).join(Payment,Payment.id==Refund.payment_id).join(User,User.id==Payment.user_id).where(*filters).order_by(Refund.created_at.desc(),Refund.id.desc()).offset(offset).limit(limit)).all()
    items=[{'id':refund.id,'payment_id':payment.id,'user_id':payment.user_id,'user_email':email,'status':refund.status,'amount':refund.amount_minor/100,'currency':payment.currency,'reason':refund.reason,'created_at':_admin_iso(refund.created_at)} for refund,payment,email in rows]
    return _admin_page(items,total,limit,offset)

@app.get('/admin/system/health')
def admin_system_health(admin:AdminSession=Depends(current_admin),db:Session=Depends(get_db)):
    from sqlalchemy import text as sql_text
    from .ops import component_status, redis_client
    checks={'backend':{'healthy':True,'status':'available'}}
    try:
        db.execute(sql_text('SELECT 1'))
        checks['database']={'healthy':True,'status':'available'}
    except Exception:
        db.rollback()
        checks['database']={'healthy':False,'status':'unavailable'}
    try:
        checks['redis']={'healthy':bool(redis_client().ping()),'status':'available'}
        checks['celery_worker']=component_status('worker')
        checks['celery_beat']=component_status('beat')
    except Exception:
        checks['redis']={'healthy':False,'status':'unavailable'}
        checks['celery_worker']={'healthy':False,'instances':0}
        checks['celery_beat']={'healthy':False,'instances':0}
    checks['ai_provider']=ai_provider_status()
    checks['flight_provider']={'search_configured':bool(SERPAPI_API_KEY),'ticketing_configured':False,'booking_enabled':False,'provider':'SerpApi / Google Flights search; external seller checkout'}
    checks['hotel_provider']={'search_configured':bool(FX_PORT_API_KEY),'reservation_configured':False,'booking_enabled':False,'provider':'FX-Port hotel discovery; external seller reservation'}
    checks['razorpay']={'checkout_enabled':RAZORPAY_CHECKOUT_ENABLED,'read_only_monitoring':True}
    return checks

@app.get('/payments')
def payment_history(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(Payment).where(Payment.user_id==user.id).order_by(Payment.id.desc()).limit(100)).all()
    return [{'id':p.id,'gateway_order_id':p.gateway_order_id,'gateway_payment_id':p.gateway_payment_id,'status':p.status,'amount':p.amount_minor/100,'currency':p.currency,'flight_booking_id':p.flight_booking_id,'hotel_booking_id':p.hotel_booking_id,'created_at':p.created_at.isoformat() if p.created_at else None} for p in rows]

def _safe_provider_booking_details(booking, kind):
    if not getattr(booking,'provider_details_encrypted',None): return {}
    try: raw=json.loads(decrypt_sensitive(booking.provider_details_encrypted)).get('data',{})
    except Exception: return {}
    if kind=='flight':
        docs=raw.get('documents') or []
        return {'booking_reference':raw.get('booking_reference') or booking.provider_reference,
                'documents':[{'type':d.get('type'),'unique_identifier':d.get('unique_identifier'),'passenger_ids':d.get('passenger_ids',[])} for d in docs if isinstance(d,dict)],
                'created_at':raw.get('created_at')}
    accommodation=raw.get('accommodation')
    return {'confirmation_number':raw.get('confirmation_number') or booking.provider_reference,
            'status':raw.get('status'),
            'accommodation':accommodation.get('name') if isinstance(accommodation,dict) else None,
            'cancellation_policy':raw.get('cancellation_policy')}


@app.get('/bookings/all')
def all_confirmed_bookings(user:User=Depends(current_user),db:Session=Depends(get_db)):
    flights_rows=db.scalars(select(FlightBooking).where(FlightBooking.user_id==user.id).order_by(FlightBooking.id.desc())).all()
    hotels_rows=db.scalars(select(HotelBooking).where(HotelBooking.user_id==user.id).order_by(HotelBooking.id.desc())).all()
    result=[]
    for kind,rows in [('flight',flights_rows),('hotel',hotels_rows)]:
        for b in rows: result.append({'id':b.id,'kind':kind,'trip_id':b.trip_id,'provider_order_id':b.provider_order_id,'provider_reference':b.provider_reference,'provider_details':_safe_provider_booking_details(b,kind),'provider_cancellation_id':b.provider_cancellation_id if kind=='flight' else None,'provider_cancellation_refund_amount':b.provider_cancellation_refund_amount if kind=='flight' else None,'provider_cancellation_refund_currency':b.provider_cancellation_refund_currency if kind=='flight' else None,'provider_cancellation_refund_to':b.provider_cancellation_refund_to if kind=='flight' else None,'provider_cancellation_expires_at':b.provider_cancellation_expires_at if kind=='flight' else None,'status':b.status,'amount':b.amount_minor/100,'currency':b.currency,'created_at':b.created_at.isoformat() if b.created_at else None})
    return sorted(result,key=lambda x:x['id'],reverse=True)

@app.get('/bookings/{kind}/{booking_id}/history')
def booking_history(kind:Literal['flight','hotel'],booking_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    model=FlightBooking if kind=='flight' else HotelBooking
    booking=db.scalar(select(model).where(model.id==booking_id,model.user_id==user.id).with_for_update())
    if not booking: raise HTTPException(404,'Booking not found')
    rows=db.scalars(select(BookingStatusHistory).where(BookingStatusHistory.booking_kind==kind,BookingStatusHistory.booking_id==booking_id,BookingStatusHistory.user_id==user.id).order_by(BookingStatusHistory.id)).all()
    return [{'old_status':x.old_status,'new_status':x.new_status,'note':x.note,'created_at':x.created_at.isoformat() if x.created_at else None} for x in rows]

@app.post('/bookings/flight/{booking_id}/refresh')
def refresh_flight_booking(booking_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    booking=db.scalar(select(FlightBooking).where(FlightBooking.id==booking_id,FlightBooking.user_id==user.id).with_for_update())
    if not booking: raise HTTPException(404,'Flight booking not found')
    if not booking.provider_order_id: raise HTTPException(409,'No provider order ID exists for this booking yet.')
    try:
        from .commerce import retrieve_flight_order
        result=retrieve_flight_order(booking.provider_order_id); data=result.get('data',{})
        booking.provider_details_encrypted=encrypt_sensitive(json.dumps(result))
        records=data.get('associatedRecords') or []
        if records and records[0].get('reference'):
            booking.provider_reference=str(records[0]['reference']); db.commit()
        elif data.get('booking_reference'):
            booking.provider_reference=str(data['booking_reference']); db.commit()
        return {'status':booking.status,'provider_order_id':booking.provider_order_id,'provider_reference':booking.provider_reference,'provider_response_received':True,'note':'Provider order retrieved. This endpoint does not assert ticket issuance; check ticket documents/provider confirmation separately.'}
    except Exception: raise HTTPException(503,'Provider order refresh failed. Existing local status has not been changed; contact the provider if the response is ambiguous.')

@app.post('/bookings/hotel/{booking_id}/refresh')
def refresh_hotel_booking(booking_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    booking=db.scalar(select(HotelBooking).where(HotelBooking.id==booking_id,HotelBooking.user_id==user.id).with_for_update())
    if not booking: raise HTTPException(404,'Hotel booking not found')
    if not DUFFEL_ACCESS_TOKEN: raise HTTPException(503,'Hotel provider status lookup requires Duffel Stays.')
    try:
        from .commerce import duffel_retrieve_stay_booking
        result=duffel_retrieve_stay_booking(booking.provider_order_id)
        data=result.get('data',{})
        booking.provider_details_encrypted=encrypt_sensitive(json.dumps(result))
        provider_status=str(data.get('status') or '').lower()
        mapped={'confirmed':'reserved','cancelled':'cancelled','failed':'provider_failed'}.get(provider_status)
        if mapped and booking.status!=mapped:
            _status(db,'hotel',booking,user.id,mapped,f'Duffel Stays status refreshed: {provider_status}.')
        booking.provider_reference=str(data.get('confirmation_number') or data.get('booking_reference') or booking.provider_reference or '')
        db.commit()
        return {'status':booking.status,'provider_status':provider_status,'provider_reference':booking.provider_reference,'provider_response':result}
    except Exception:
        raise HTTPException(502,'Could not retrieve the current Duffel Stays booking status. Existing booking state was not changed.')


@app.post('/bookings/{kind}/{booking_id}/cancel')
def cancel_provider_booking(kind:Literal['flight','hotel'],booking_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    model=FlightBooking if kind=='flight' else HotelBooking
    booking=db.scalar(select(model).where(model.id==booking_id,model.user_id==user.id).with_for_update())
    if not booking: raise HTTPException(404,'Booking not found')
    if booking.status not in {'confirmed','ticketed','reserved','reservation_created','cancellation_pending'}: raise HTTPException(409,'This provider order is not in a cancellation-eligible state.')
    try:
        from .commerce import cancel_flight_order,cancel_hotel_order
        if kind=='flight' and DUFFEL_ACCESS_TOKEN:
            result=cancel_flight_order(booking.provider_order_id)
            quote=result.get('data',{})
            booking.provider_cancellation_id=str(quote.get('id') or '') or None
            booking.provider_cancellation_refund_amount=str(quote.get('refund_amount') or '') or None
            booking.provider_cancellation_refund_currency=str(quote.get('refund_currency') or '') or None
            booking.provider_cancellation_refund_to=str(quote.get('refund_to') or '') or None
            booking.provider_cancellation_expires_at=str(quote.get('expires_at') or '') or None
            if not booking.provider_cancellation_id: raise RuntimeError('Provider cancellation quote did not include an ID.')
            _status(db,kind,booking,user.id,'cancellation_pending','Provider cancellation quote received; awaiting explicit customer approval.')
            db.commit()
            return {'status':booking.status,'cancellation_id':booking.provider_cancellation_id,'refund_amount':quote.get('refund_amount'),'refund_currency':quote.get('refund_currency'),'refund_to':quote.get('refund_to'),'expires_at':quote.get('expires_at'),'requires_customer_approval':True,'message':'Review the provider cancellation quote. The flight is not cancelled until you confirm.'}
        result=cancel_flight_order(booking.provider_order_id) if kind=='flight' else cancel_hotel_order(booking.provider_order_id)
    except Exception: raise HTTPException(502,'Provider cancellation was not confirmed. Contact the provider before assuming this booking is cancelled.')
    _status(db,kind,booking,user.id,'cancelled','Cancellation accepted by provider; refund eligibility is determined separately.')
    db.add(Notification(user_id=user.id,category='booking',title='Cancellation accepted',message=f'The provider accepted cancellation for your {kind} booking. Check the refund status separately.'))
    db.commit(); return {'status':booking.status,'provider_response':result,'message':'Provider accepted cancellation. This response does not guarantee a refund.'}


@app.post('/bookings/flight/{booking_id}/cancel/confirm')
def confirm_flight_cancellation(booking_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    booking=db.scalar(select(FlightBooking).where(FlightBooking.id==booking_id,FlightBooking.user_id==user.id).with_for_update())
    if not booking: raise HTTPException(404,'Booking not found')
    if booking.status!='cancellation_pending' or not booking.provider_cancellation_id:
        raise HTTPException(409,'There is no pending cancellation quote for this booking.')
    try:
        from .commerce import confirm_flight_cancellation as confirm_provider_cancellation
        result=confirm_provider_cancellation(booking.provider_order_id,booking.provider_cancellation_id)
        data=result.get('data',{})
        _status(db,'flight',booking,user.id,'cancelled','Customer approved the provider cancellation quote and Duffel confirmed cancellation.')
        booking.provider_cancellation_id=None
        db.add(Notification(user_id=user.id,category='booking',title='Flight cancellation confirmed',message=f'Provider cancellation confirmed. Provider refund quote: {data.get("refund_currency")} {data.get("refund_amount")}. Customer payment refund must be reconciled separately.'))
        db.commit()
        return {'status':booking.status,'provider_response':result,'refund_amount':data.get('refund_amount'),'refund_currency':data.get('refund_currency'),'message':'Duffel confirmed the flight cancellation. Customer refund must be handled separately.'}
    except Exception:
        raise HTTPException(409,'Cancellation quote could not be confirmed. It may have expired or no longer belong to this order; request a fresh quote.')

@app.post('/refunds')
def request_refund(data:RefundIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    from .commerce import create_razorpay_refund
    payment=db.scalar(select(Payment).where(Payment.id==data.payment_id,Payment.user_id==user.id).with_for_update())
    if not payment: raise HTTPException(404,'Payment not found')
    if payment.status not in {'fulfilled','captured','refund_pending','partially_refunded'} or not payment.gateway_payment_id: raise HTTPException(409,'Only captured payments can be refunded.')
    # PostgreSQL row lock serializes refund balance reservations for this payment.
    # Keep the reservation row in requesting state before calling Razorpay so concurrent
    # requests see the amount as reserved. SQLite tests validate logic but do not emulate row locks.
    prior_refunds=db.scalars(select(Refund).where(Refund.payment_id==payment.id,Refund.status.in_(['requesting','pending','processed','manual_review_required']))).all()
    refundable=payment.amount_minor-sum(x.amount_minor for x in prior_refunds)
    amount=data.amount_minor or refundable
    if amount>refundable or amount<=0: raise HTTPException(422,'Refund amount exceeds the remaining refundable balance.')
    idem=f'itn-rf-{payment.id}-{data.request_key}'
    existing=db.scalar(select(Refund).where(Refund.request_key==data.request_key))
    if existing:
        if existing.payment_id != payment.id or existing.amount_minor != amount:
            raise HTTPException(409,'This refund request key is already bound to a different payment or amount.')
        return {'refund_id':existing.id,'status':existing.status,'message':'Existing refund request returned.'}
    refund=Refund(payment_id=payment.id,gateway_refund_id=None,status='requesting',amount_minor=amount,reason=data.reason,idempotency_key=idem,request_key=data.request_key)
    db.add(refund); payment.status='refund_pending'; db.commit(); db.refresh(refund)
    try:
        result=create_razorpay_refund(payment.gateway_payment_id,amount,idem,data.reason)
        refund.gateway_refund_id=result.get('id'); refund.status=result.get('status','pending'); db.commit()
        return {'refund_id':refund.id,'provider_refund_id':refund.gateway_refund_id,'status':refund.status}
    except Exception:
        refund.status='manual_review_required'; db.commit()
        raise HTTPException(502,'Razorpay refund outcome is not confirmed. The request is held for reconciliation; do not submit another refund.')

@app.get('/refunds')
def list_refunds(user:User=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(Refund).join(Payment,Refund.payment_id==Payment.id).where(Payment.user_id==user.id).order_by(Refund.id.desc())).all()
    return [{'id':r.id,'payment_id':r.payment_id,'provider_refund_id':r.gateway_refund_id,'status':r.status,'amount':r.amount_minor/100,'reason':r.reason,'created_at':r.created_at.isoformat() if r.created_at else None} for r in rows]
