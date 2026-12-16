import uuid
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.models import BookingRecord, FlightSearchHistory, HotelSearchHistory, Payment, Refund, User


ADMIN_EMAIL = 'chapasriya08@gmail.com'
ADMIN_PASSWORD = secrets.token_urlsafe(24)


@pytest.fixture
def admin_client(tmp_path):
    import backend.main as main_module

    engine = create_engine(f"sqlite:///{tmp_path / 'admin-test.db'}", connect_args={'check_same_thread': False})
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    main_module._rate.clear()
    main_module.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main_module.app) as client:
        yield client, main_module, test_session
    main_module.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _configure_admin(monkeypatch, main_module, password=ADMIN_PASSWORD):
    monkeypatch.setattr(main_module, 'ADMIN_EMAIL', ADMIN_EMAIL)
    monkeypatch.setattr(main_module, 'ADMIN_PASSWORD_HASH', PasswordHasher().hash(password))
    monkeypatch.setattr(main_module, 'ADMIN_JWT_SECRET', 'test-admin-signing-secret-that-is-long-enough')
    monkeypatch.setattr(main_module, 'ADMIN_BOOTSTRAP_ENABLED', True)


def _admin_token(client):
    response = client.post('/admin/auth/login', json={'email': ADMIN_EMAIL, 'password': ADMIN_PASSWORD})
    assert response.status_code == 200
    return response.json()['token']


def _customer_token(client, email=None):
    email = email or f'user-{uuid.uuid4().hex[:12]}@example.com'
    response = client.post('/auth/register', json={'email': email, 'password': 'CustomerPassword123!'})
    assert response.status_code == 200
    return email, response.json()['token']


def test_admin_login_rejects_wrong_password_and_wrong_email(admin_client, monkeypatch):
    client, main_module, _ = admin_client
    _configure_admin(monkeypatch, main_module)

    wrong_password = client.post('/admin/auth/login', json={'email': ADMIN_EMAIL, 'password': secrets.token_urlsafe(24)})
    wrong_email = client.post('/admin/auth/login', json={'email': 'other-admin@example.com', 'password': ADMIN_PASSWORD})

    assert wrong_password.status_code == 401
    assert wrong_email.status_code == 401
    assert ADMIN_PASSWORD not in wrong_password.text


def test_admin_login_is_separate_expiring_and_revocable(admin_client, monkeypatch):
    client, main_module, test_session = admin_client
    _configure_admin(monkeypatch, main_module)
    token = _admin_token(client)
    admin_headers = {'Authorization': f'Bearer {token}'}

    identity = client.get('/admin/auth/me', headers=admin_headers)
    assert identity.status_code == 200
    assert identity.json()['email'] == ADMIN_EMAIL
    assert client.get('/auth/me', headers=admin_headers).status_code == 401

    with test_session() as db:
        session = db.scalar(select(main_module.AdminSession))
        session.expires_at = datetime.now(timezone.utc)-timedelta(minutes=1)
        db.commit()
    assert client.get('/admin/auth/me', headers=admin_headers).status_code == 401

    new_token = _admin_token(client)
    new_headers = {'Authorization': f'Bearer {new_token}'}
    assert client.post('/admin/auth/logout', headers=new_headers).status_code == 200
    assert client.get('/admin/auth/me', headers=new_headers).status_code == 401


def test_admin_endpoints_require_separate_admin_credentials(admin_client, monkeypatch):
    client, main_module, _ = admin_client
    _configure_admin(monkeypatch, main_module)
    protected_paths = (
        '/admin/dashboard/overview',
        '/admin/users',
        '/admin/flights/search-history',
        '/admin/hotels/search-history',
        '/admin/bookings',
        '/admin/payments',
        '/admin/refunds/records',
        '/admin/system/health',
        '/admin/operations/summary',
    )
    assert all(client.get(path).status_code == 401 for path in protected_paths)

    _, customer_token = _customer_token(client, ADMIN_EMAIL)
    headers = {'Authorization': f'Bearer {customer_token}'}
    assert all(client.get(path, headers=headers).status_code == 401 for path in protected_paths)

    admin_headers = {'Authorization': f'Bearer {_admin_token(client)}'}
    assert client.get('/admin/dashboard/overview', headers=admin_headers).status_code == 200


def test_admin_user_listing_is_paginated_and_never_returns_credentials(admin_client, monkeypatch):
    client, main_module, _ = admin_client
    _configure_admin(monkeypatch, main_module)
    first_email, _ = _customer_token(client)
    second_email, _ = _customer_token(client)
    third_email, _ = _customer_token(client)
    headers = {'Authorization': f'Bearer {_admin_token(client)}'}

    first_page = client.get('/admin/users', params={'limit': 2, 'offset': 0}, headers=headers)
    second_page = client.get('/admin/users', params={'limit': 2, 'offset': 2}, headers=headers)
    filtered = client.get('/admin/users', params={'q': second_email}, headers=headers)

    assert first_page.status_code == second_page.status_code == filtered.status_code == 200
    assert first_page.json()['total'] == 3
    assert len(first_page.json()['items']) == 2
    assert len(second_page.json()['items']) == 1
    assert filtered.json()['items'][0]['email'] == second_email
    assert set(first_page.json()['items'][0]).isdisjoint({'password_hash', 'token', 'password'})
    user_id = filtered.json()['items'][0]['id']
    details = client.get(f'/admin/users/{user_id}', headers=headers)
    assert details.status_code == 200
    assert details.json()['email'] == second_email
    assert 'password_hash' not in details.json()
    assert {first_email, second_email, third_email} == {
        row['email'] for page in (first_page.json(), second_page.json()) for row in page['items']
    }


def test_flight_and_hotel_searches_persist_per_user_and_are_idempotent(admin_client, monkeypatch):
    client, main_module, test_session = admin_client
    _configure_admin(monkeypatch, main_module)
    email_a, token_a = _customer_token(client)
    email_b, token_b = _customer_token(client)

    async def fake_flights(origin, destination, departure_date, adults, return_date):
        return [{'offer_id': f'{origin}-{destination}', 'airline': 'Test Airline', 'booking_url': 'https://example.test', 'private_field': 'must not be stored'}]

    async def fake_hotels(city, check_in, check_out, adults):
        return [{'hotel': 'Test Stay', 'price': 123.0, 'currency': 'INR', 'private_field': 'must not be stored'}]

    monkeypatch.setattr(main_module, 'flights', fake_flights)
    monkeypatch.setattr(main_module, 'hotels', fake_hotels)
    headers_a = {'Authorization': f'Bearer {token_a}', 'Idempotency-Key': 'flight-search-attempt-1'}
    flight_params = {'origin': 'DEL', 'destination': 'GOI', 'departure_date': '2030-01-10', 'adults': 2}
    assert client.get('/travel/flights', params=flight_params, headers=headers_a).status_code == 200
    assert client.get('/travel/flights', params=flight_params, headers=headers_a).status_code == 200
    assert client.get('/travel/flights', params={**flight_params, 'destination': 'BOM'}, headers=headers_a).status_code == 409

    hotel_headers = {'Authorization': f'Bearer {token_b}'}
    hotel_params = {'city': 'Goa', 'check_in': '2030-02-01', 'check_out': '2030-02-03', 'adults': 2}
    frozen_time=main_module.time.time()
    with monkeypatch.context() as context:
        context.setattr(main_module.time,'time',lambda:frozen_time)
        assert client.get('/travel/hotels', params=hotel_params, headers=hotel_headers).status_code == 200
        assert client.get('/travel/hotels', params=hotel_params, headers=hotel_headers).status_code == 200

    with test_session() as db:
        assert db.scalar(select(func.count(FlightSearchHistory.id))) == 1
        assert db.scalar(select(func.count(HotelSearchHistory.id))) == 1
        saved_flight = db.scalar(select(FlightSearchHistory))
        saved_hotel = db.scalar(select(HotelSearchHistory))
        assert 'private_field' not in saved_flight.results_json
        assert 'private_field' not in saved_hotel.results_json

    admin_headers = {'Authorization': f'Bearer {_admin_token(client)}'}
    flights_page = client.get('/admin/flights/search-history', params={'limit': 1}, headers=admin_headers)
    hotels_page = client.get('/admin/hotels/search-history', params={'q': email_b}, headers=admin_headers)
    overview = client.get('/admin/dashboard/overview', headers=admin_headers)
    assert flights_page.json()['total'] == 1
    assert flights_page.json()['items'][0]['user_email'] == email_a
    assert flights_page.json()['items'][0]['results'][0]['offer_id'] == 'DEL-GOI'
    assert hotels_page.json()['items'][0]['user_email'] == email_b
    assert overview.json()['total_flight_searches'] == 1
    assert overview.json()['total_hotel_searches'] == 1


def test_admin_booking_records_are_cross_user_but_customer_records_stay_private(admin_client, monkeypatch):
    client, main_module, test_session = admin_client
    _configure_admin(monkeypatch, main_module)
    email_a, token_a = _customer_token(client)
    email_b, _ = _customer_token(client)
    with test_session() as db:
        user_a = db.scalar(select(User).where(User.email == email_a))
        user_b = db.scalar(select(User).where(User.email == email_b))
        db.add_all([
            BookingRecord(user_id=user_a.id,kind='flight',provider='SerpApi',status='draft',amount=100.0,currency='INR',notes=''),
            BookingRecord(user_id=user_b.id,kind='hotel',provider='FX-Port',status='draft',amount=200.0,currency='INR',notes=''),
        ])
        db.commit()

    admin_headers = {'Authorization': f'Bearer {_admin_token(client)}'}
    response = client.get('/admin/bookings', params={'kind':'draft','limit':1,'offset':0}, headers=admin_headers)
    next_page = client.get('/admin/bookings', params={'kind':'draft','limit':1,'offset':1}, headers=admin_headers)
    customer_headers = {'Authorization': f'Bearer {token_a}'}
    assert response.status_code == next_page.status_code == 200
    assert response.json()['total'] == 2
    assert response.json()['items'][0]['record_type'] == 'booking_draft'
    assert next_page.json()['items'][0]['user_email'] != response.json()['items'][0]['user_email']
    assert client.get('/admin/bookings', headers=customer_headers).status_code == 401


def test_admin_setup_writes_only_hash_and_generated_signing_secret(tmp_path, monkeypatch):
    import backend.admin_setup as setup

    password = secrets.token_urlsafe(24)
    prompts = iter([password,password])
    env_file = tmp_path / '.env'
    env_file.write_text('KEEP_EXISTING_SETTING=value\nITINERA_ADMIN_EMAILS=legacy@example.com\n',encoding='utf-8')
    monkeypatch.setattr(setup,'ROOT',tmp_path)
    monkeypatch.setattr(setup.getpass,'getpass',lambda _prompt:next(prompts))
    monkeypatch.setattr('sys.argv',['admin_setup'])

    setup.main()
    contents=env_file.read_text(encoding='utf-8')

    assert 'KEEP_EXISTING_SETTING=value' in contents
    assert 'ITINERA_ADMIN_EMAILS=legacy@example.com' in contents
    assert 'ADMIN_EMAIL=admin@example.com' in contents
    assert 'ADMIN_PASSWORD_HASH=$argon2id$' in contents
    assert 'ADMIN_JWT_SECRET=' in contents
    assert 'ADMIN_BOOTSTRAP_ENABLED=true' in contents
    assert password not in contents


def test_admin_payment_refund_monitor_and_health_are_read_only(admin_client, monkeypatch):
    client, main_module, test_session = admin_client
    _configure_admin(monkeypatch, main_module)
    email, _ = _customer_token(client)
    with test_session() as db:
        user=db.scalar(select(User).where(User.email==email))
        payment=Payment(
            user_id=user.id,gateway_order_id=f'order-{uuid.uuid4().hex}',
            gateway_payment_id='provider-reference',status='captured',
            amount_minor=2500,currency='INR',receipt=f'receipt-{uuid.uuid4().hex}',
        )
        db.add(payment)
        db.flush()
        db.add(Refund(
            payment_id=payment.id,status='failed',amount_minor=2500,
            reason='test record',idempotency_key=uuid.uuid4().hex,request_key=uuid.uuid4().hex,
        ))
        db.commit()
    import backend.ops as ops

    monkeypatch.setattr(main_module,'RAZORPAY_CHECKOUT_ENABLED',False)
    import backend.commerce as commerce
    monkeypatch.setattr(
        commerce,'create_razorpay_refund',
        lambda *args: pytest.fail('A disabled Razorpay refund must not contact the provider.'),
    )
    class HealthyRedis:
        def ping(self):
            return True

    monkeypatch.setattr(ops,'redis_client',lambda:HealthyRedis())
    monkeypatch.setattr(ops,'component_status',lambda component:{'healthy':True,'instances':1})
    headers={'Authorization':f'Bearer {_admin_token(client)}'}
    payments=client.get('/admin/payments',headers=headers)
    refunds=client.get('/admin/refunds/records',headers=headers)
    health=client.get('/admin/system/health',headers=headers)
    with test_session() as db:
        refund_id=db.scalar(select(Refund.id))
    retry=client.post(f'/admin/refunds/{refund_id}/retry',headers=headers)

    assert payments.status_code==refunds.status_code==health.status_code==200
    assert retry.status_code==409
    assert payments.json()['items'][0]['user_email']==email
    assert refunds.json()['items'][0]['status']=='failed'
    assert 'gateway_payment_id' not in payments.json()['items'][0]
    assert health.json()['database']['healthy'] is True
    assert health.json()['redis']['healthy'] is True
    assert health.json()['celery_worker']['healthy'] is True
    assert health.json()['celery_beat']['healthy'] is True


def test_langgraph_provider_search_history_is_user_scoped_and_retry_safe(admin_client, monkeypatch):
    _, _, test_session = admin_client
    import backend.database as database
    from backend.agent import _record_agent_flight_search, _record_agent_hotel_search

    monkeypatch.setattr(database,'SessionLocal',test_session)
    with test_session() as db:
        user=User(email=f'agent-{uuid.uuid4().hex[:12]}@example.com',password_hash='test-only')
        db.add(user)
        db.commit()
        user_id=user.id

    flight_result={'offers':[{'offer_id':'agent-offer','airline':'Airline','private_field':'omit'}]}
    hotel_result={'offers':[{'hotel':'Agent Hotel','price':200,'private_field':'omit'}]}
    _record_agent_flight_search(user_id,'same-run','DEL','GOI','2030-01-10',1,None,flight_result)
    _record_agent_flight_search(user_id,'same-run','DEL','GOI','2030-01-10',1,None,flight_result)
    _record_agent_hotel_search(user_id,'same-run','Goa','2030-02-01','2030-02-03',2,hotel_result)

    with test_session() as db:
        flight=db.scalar(select(FlightSearchHistory))
        hotel=db.scalar(select(HotelSearchHistory))
        assert db.scalar(select(func.count(FlightSearchHistory.id)))==1
        assert flight.user_id==user_id and 'private_field' not in flight.results_json
        assert hotel.user_id==user_id and 'private_field' not in hotel.results_json

