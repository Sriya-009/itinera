"""Regression coverage for cookie auth, fail-closed provider setup and checkout gates."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.database import Base, get_db
from backend import models  # register ORM tables before creating the isolated schema


@pytest.fixture(autouse=True)
def isolated_schema(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'milestone64.db'}", connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    def override_get_db():
        db = Session()
        try: yield db
        finally: db.close()
    from backend.main import app
    app.dependency_overrides[get_db] = override_get_db
    yield Session
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_react_cookie_login_uses_http_only_session_and_csrf(monkeypatch):
    import backend.main as main
    client = TestClient(main.app)
    email = 'cookie-session-62@example.com'
    password = 'Correct-Horse-Battery-9'
    response = client.post('/auth/register', headers={'X-Session-Mode':'cookie'}, json={'email': email, 'password': password})
    assert response.status_code == 200
    assert 'token' not in response.json()
    assert 'itinera_session' in response.cookies
    cookie = response.cookies.get('itinera_session')
    csrf = response.cookies.get('itinera_csrf')
    assert cookie and csrf
    session_cookie = next(c for c in response.headers.get_list('set-cookie') if c.startswith('itinera_session='))
    assert 'httponly' in session_cookie.lower()
    assert client.get('/auth/me').status_code == 200
    # Mutations require the double-submit CSRF token.
    no_csrf = client.post('/trips', json={'title':'Test','destination':'Goa','itinerary':[]})
    assert no_csrf.status_code == 403
    good = client.post('/trips', headers={'X-CSRF-Token': csrf}, json={'title':'Test','destination':'Goa','itinerary':[]})
    assert good.status_code == 200


def test_bookable_provider_search_fails_closed_without_amadeus_credentials(monkeypatch):
    import backend.main as main
    client = TestClient(main.app)
    token = client.post('/auth/register', json={'email':'amadeus-missing-62@example.com','password':'Correct-Horse-Battery-9'}).json()['token']
    headers = {'Authorization': f'Bearer {token}'}
    monkeypatch.setattr(main, 'AMADEUS_CLIENT_ID', '')
    monkeypatch.setattr(main, 'AMADEUS_CLIENT_SECRET', '')
    flight = client.get('/travel/bookable/flights?origin=HYD&destination=GOI&departure_date=2030-01-01', headers=headers)
    hotel = client.get('/travel/bookable/hotels?city_code=GOI&check_in=2030-01-01&check_out=2030-01-03', headers=headers)
    assert flight.status_code == 503
    assert hotel.status_code == 503


def test_booking_checkout_is_disabled_without_explicit_provider_enablement(monkeypatch):
    import backend.main as main
    from fastapi import HTTPException
    monkeypatch.setattr(main, 'RAZORPAY_CHECKOUT_ENABLED', False)
    with pytest.raises(HTTPException) as exc:
        main._ensure_checkout_ready('flight')
    assert exc.value.status_code == 503


def test_duffel_flight_order_maps_passengers_and_uses_funded_balance(monkeypatch):
    import backend.commerce as commerce
    captured = {}
    monkeypatch.setattr(commerce, 'DUFFEL_ACCESS_TOKEN', 'duffel_test_unit')
    monkeypatch.setattr(commerce, 'DUFFEL_FLIGHTS_ENABLED', True)
    def fake_request(method, path, **kwargs):
        captured.update(method=method, path=path, **kwargs)
        return {'data': {'id': 'ord_test_123', 'booking_reference': 'ABC123'}}
    monkeypatch.setattr(commerce, 'duffel_request', fake_request)
    offer = {'data': {'id':'off_test','total_amount':'12500.00','total_currency':'INR','passengers':[{'id':'pas_1'}]}}
    traveler = {'dateOfBirth':'2000-01-01','gender':'MALE','name':{'firstName':'TEST','lastName':'USER'},'contact':{'emailAddress':'test@example.com','phones':[{'countryCallingCode':'91','number':'9876543210'}]}}
    result = commerce.duffel_create_flight_order(offer, [traveler], 'itn-flight-test')
    assert result['data']['id'] == 'ord_test_123'
    assert captured['path'] == '/air/orders'
    payload = captured['json_body']['data']
    assert payload['selected_offers'] == ['off_test']
    assert payload['payments'] == [{'type':'balance','currency':'INR','amount':'12500.00'}]
    assert payload['passengers'][0]['given_name'] == 'TEST'
    assert captured['idempotency_key'] == 'itn-flight-test'


def test_duffel_stay_booking_uses_quote_and_guest_contact(monkeypatch):
    import backend.commerce as commerce
    captured = {}
    monkeypatch.setattr(commerce, 'DUFFEL_ACCESS_TOKEN', 'duffel_test_unit')
    monkeypatch.setattr(commerce, 'DUFFEL_STAYS_ENABLED', True)
    def fake_request(method, path, **kwargs):
        captured.update(method=method, path=path, **kwargs)
        return {'data': {'id':'bok_test_123','status':'confirmed'}}
    monkeypatch.setattr(commerce, 'duffel_request', fake_request)
    guests = [{'first_name':'TEST','last_name':'GUEST','phone':'+919876543210'}]
    result = commerce.duffel_create_stay_booking('quo_test_123', guests, 'test@example.com', '+919876543210', 'itn-stay-test')
    assert result['data']['status'] == 'confirmed'
    assert captured['path'] == '/stays/bookings'
    assert captured['json_body']['data']['quote_id'] == 'quo_test_123'
    assert captured['json_body']['data']['phone_number'] == '+919876543210'
    assert captured['idempotency_key'] == 'itn-stay-test'


def test_duffel_flight_cancellation_requires_provider_available_action(monkeypatch):
    import backend.commerce as commerce
    from datetime import datetime, timedelta, timezone
    monkeypatch.setattr(commerce, 'DUFFEL_ACCESS_TOKEN', 'duffel_test_unit')
    calls = []
    expires = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    def fake_request(method, path, **kwargs):
        calls.append((method,path))
        if path == '/air/orders/ord_test':
            return {'data': {'id':'ord_test','available_actions':['cancel']}}
        if path == '/air/order_cancellations':
            return {'data': {'id':'ore_test','order_id':'ord_test','refund_amount':'100.00','refund_currency':'INR','expires_at':expires}}
        if path == '/air/order_cancellations/ore_test':
            return {'data': {'id':'ore_test','order_id':'ord_test','expires_at':expires}}
        if path.endswith('/actions/confirm'):
            return {'data': {'id':'ore_test','confirmed_at':'now'}}
        raise AssertionError(path)
    monkeypatch.setattr(commerce, 'duffel_request', fake_request)
    quote = commerce.duffel_cancel_flight_order('ord_test')
    assert quote['requires_customer_approval'] is True
    assert quote['data']['refund_amount'] == '100.00'
    assert calls[-1] == ('POST','/air/order_cancellations')
    confirmed = commerce.duffel_confirm_flight_cancellation('ord_test','ore_test')
    assert confirmed['data']['confirmed_at'] == 'now'
    assert calls[-1] == ('POST','/air/order_cancellations/ore_test/actions/confirm')


def test_duffel_flight_search_creates_one_or_two_slices(monkeypatch):
    from backend import travel_providers as providers
    from backend import commerce
    captured = {}
    monkeypatch.setattr(commerce, 'duffel_request', lambda method, path, **kwargs: captured.update(method=method,path=path,**kwargs) or {'data':{'id':'orq_test','offers':[{'id':'off_test'}]}})
    result = providers.duffel_flight_offers('HYD','GOI','2030-01-01',2,'2030-01-05')
    assert result['offers'][0]['id'] == 'off_test'
    assert captured['path'] == '/air/offer_requests'
    slices = captured['json_body']['data']['slices']
    assert len(slices) == 2
    assert slices[1]['origin'] == 'GOI' and slices[1]['destination'] == 'HYD'
    assert len(captured['json_body']['data']['passengers']) == 2


def test_duffel_stays_search_uses_geocoded_location(monkeypatch):
    from backend import travel_providers as providers
    from backend import commerce
    import requests
    class FakeResponse:
        def raise_for_status(self): pass
        def json(self): return {'results':[{'name':'Goa','country':'India','latitude':15.5,'longitude':73.8}]}
    monkeypatch.setattr(requests, 'get', lambda *args, **kwargs: FakeResponse())
    captured = {}
    monkeypatch.setattr(commerce, 'duffel_request', lambda method,path,**kwargs: captured.update(method=method,path=path,**kwargs) or {'data':{'id':'stays_test','results':[{'id':'sr_test'}]}})
    result = providers.duffel_stays_search('Goa','2030-01-01','2030-01-03',2)
    assert result['results'][0]['id'] == 'sr_test'
    assert captured['path'] == '/stays/search'
    assert captured['json_body']['data']['location']['geographic_coordinates']['latitude'] == 15.5
    assert len(captured['json_body']['data']['guests']) == 2


def test_flight_cancellation_quote_requires_explicit_confirmation(isolated_schema, monkeypatch):
    import uuid
    import backend.main as main
    import backend.commerce as commerce
    from backend.models import User, FlightBooking
    from backend.security import hash_password
    from fastapi.testclient import TestClient
    monkeypatch.setattr(main, 'DUFFEL_ACCESS_TOKEN', 'duffel_test')
    monkeypatch.setattr(commerce, 'DUFFEL_ACCESS_TOKEN', 'duffel_test')
    db = isolated_schema()
    user = User(email='cancel-quote@example.com', password_hash=hash_password('Correct-Horse-Battery-9'))
    db.add(user); db.commit(); db.refresh(user)
    booking = FlightBooking(user_id=user.id, provider='Duffel', provider_order_id='ord_cancel_test', status='confirmed', amount_minor=120000, currency='INR', offer_json='{}', travelers_json='[]', idempotency_key=uuid.uuid4().hex)
    db.add(booking); db.commit(); db.refresh(booking)
    token = main.create_token(user.id)
    client = TestClient(main.app)
    monkeypatch.setattr(commerce, 'duffel_cancel_flight_order', lambda order_id: {'data': {'id':'ore_cancel_test','order_id':order_id,'refund_amount':'900.00','refund_currency':'INR','refund_to':'balance','expires_at':'2035-01-01T00:00:00Z'},'requires_customer_approval':True})
    response = client.post(f'/bookings/flight/{booking.id}/cancel', headers={'Authorization':f'Bearer {token}'})
    assert response.status_code == 200
    assert response.json()['status'] == 'cancellation_pending'
    assert response.json()['requires_customer_approval'] is True
    db.refresh(booking)
    assert booking.status == 'cancellation_pending'
    assert booking.provider_cancellation_refund_amount == '900.00'
    assert booking.provider_cancellation_refund_to == 'balance'
    monkeypatch.setattr(commerce, 'duffel_confirm_flight_cancellation', lambda order_id,cancellation_id: {'data': {'id':cancellation_id,'order_id':order_id,'confirmed_at':'2030-01-01T00:00:00Z','refund_amount':'900.00','refund_currency':'INR'}})
    confirmed = client.post(f'/bookings/flight/{booking.id}/cancel/confirm', headers={'Authorization':f'Bearer {token}'})
    assert confirmed.status_code == 200
    assert confirmed.json()['status'] == 'cancelled'
    db.refresh(booking)
    assert booking.status == 'cancelled'
    db.close()


def test_faiss_rag_index_integrity_signature_is_user_scoped(tmp_path, monkeypatch):
    from pathlib import Path
    import pytest
    from backend import rag
    monkeypatch.setattr(rag,'INDEX_ROOT',Path(tmp_path)/'indexes')
    index_dir=Path(tmp_path)/'indexes'/'101'
    index_dir.mkdir(parents=True)
    (index_dir/'index.faiss').write_bytes(b'faiss-test-index')
    (index_dir/'index.pkl').write_bytes(b'faiss-metadata-test')
    (index_dir/'embedding.provider').write_text('gemini:gemini-embedding-001',encoding='utf-8')
    signature=rag._index_signature(index_dir)
    (index_dir/'index.signature').write_text(signature,encoding='ascii')
    assert rag._index_signature(index_dir)==signature
    (index_dir/'index.pkl').write_bytes(b'tampered-index-metadata')
    assert rag._index_signature(index_dir)!=signature
    with pytest.raises(ValueError,match='Unsafe document index'):
        (index_dir/'index.faiss').unlink()
        rag._index_signature(index_dir)


def test_duffel_hotel_quote_payment_and_booking_lifecycle(monkeypatch):
    import uuid
    from cryptography.fernet import Fernet
    from fastapi.testclient import TestClient
    import backend.main as main
    import backend.commerce as commerce
    import backend.config as config
    import backend.security as security
    client=TestClient(main.app)
    token=client.post('/auth/register',json={'email':'duffel-stay-flow@example.com','password':'Correct-Horse-Battery-9'}).json()['token']
    headers={'Authorization':f'Bearer {token}'}
    monkeypatch.setattr(main,'RAZORPAY_CHECKOUT_ENABLED',True)
    monkeypatch.setattr(main,'DUFFEL_ACCESS_TOKEN','duffel_test')
    monkeypatch.setattr(main,'DUFFEL_STAYS_ENABLED',True)
    monkeypatch.setattr(commerce,'DUFFEL_ACCESS_TOKEN','duffel_test')
    monkeypatch.setattr(commerce,'DUFFEL_STAYS_ENABLED',True)
    key=Fernet.generate_key().decode()
    monkeypatch.setattr(config,'DATA_ENCRYPTION_KEY',key)
    monkeypatch.setattr(security,'DATA_ENCRYPTION_KEY',key)
    monkeypatch.setattr(commerce,'razorpay_configured',lambda:True)
    monkeypatch.setattr(commerce,'price_hotel_offer',lambda rate_id:{'data':{'id':'quo_test','total_amount':'8500.00','total_currency':'INR'}})
    monkeypatch.setattr(commerce,'create_razorpay_order',lambda *args:{'id':'order_stay_test'})
    checkout=client.post('/booking/hotels/checkout',headers=headers,json={'offer_id':'rat_test','guests':[{'title':'MR','first_name':'Asha','last_name':'Test','phone':'+919876543210','email':'asha@example.com'}],'contact_email':'asha@example.com','hotel_details':{'hotel':'Test Goa Stay','check_in':'2030-01-01','check_out':'2030-01-03'},'idempotency_key':uuid.uuid4().hex})
    assert checkout.status_code==200,checkout.text
    assert checkout.json()['amount_minor']==850000
    assert checkout.json()['currency']=='INR'
    monkeypatch.setattr(commerce,'verify_checkout_signature',lambda *args:True)
    monkeypatch.setattr(commerce,'fetch_razorpay_payment',lambda *args:{'order_id':'order_stay_test','amount':850000,'currency':'INR','status':'captured'})
    captured={}
    def fake_create_hotel_order(quote_id,guests,email,idempotency_key=None,phone_number='',device_ip='',device_user_agent=''):
        captured.update(quote_id=quote_id,phone=phone_number,device_ip=device_ip,device_user_agent=device_user_agent)
        return {'data':{'id':'bok_duffel_stay','status':'confirmed'}}
    monkeypatch.setattr(commerce,'create_hotel_order',fake_create_hotel_order)
    verified=client.post('/payments/verify',headers=headers,json={'razorpay_order_id':'order_stay_test','razorpay_payment_id':'pay_stay_test','razorpay_signature':'a'*64})
    assert verified.status_code==200,verified.text
    assert verified.json()['status']=='fulfilled'
    assert captured['quote_id']=='quo_test'
    assert captured['phone']=='+919876543210'
    booking_view=client.get('/bookings/all',headers=headers).json()[0]
    assert booking_view['status']=='reserved'
    assert booking_view['provider_details']['status']=='confirmed'


def test_duffel_stay_status_refresh_maps_provider_confirmation(isolated_schema, monkeypatch):
    import uuid
    import backend.main as main
    import backend.commerce as commerce
    from backend.models import User, HotelBooking
    from backend.security import hash_password
    from fastapi.testclient import TestClient
    monkeypatch.setattr(main,'DUFFEL_ACCESS_TOKEN','duffel_test')
    monkeypatch.setattr(commerce,'DUFFEL_ACCESS_TOKEN','duffel_test')
    from cryptography.fernet import Fernet
    import backend.config as config
    import backend.security as security
    key=Fernet.generate_key().decode()
    monkeypatch.setattr(config,'DATA_ENCRYPTION_KEY',key)
    monkeypatch.setattr(security,'DATA_ENCRYPTION_KEY',key)
    db=isolated_schema()
    user=User(email='stay-refresh@example.com',password_hash=hash_password('Correct-Horse-Battery-9'))
    db.add(user); db.commit(); db.refresh(user)
    booking=HotelBooking(user_id=user.id,provider='Duffel Stays',provider_order_id='bok_stay_refresh',status='provider_confirmation_unknown',amount_minor=100000,currency='INR',offer_json='{}',guests_json='[]',hotel_details_json='{}',idempotency_key=uuid.uuid4().hex)
    db.add(booking); db.commit(); db.refresh(booking)
    monkeypatch.setattr(commerce,'duffel_retrieve_stay_booking',lambda order_id:{'data':{'id':order_id,'status':'confirmed','confirmation_number':'HOTEL123'}})
    token=main.create_token(user.id)
    response=TestClient(main.app).post(f'/bookings/hotel/{booking.id}/refresh',headers={'Authorization':f'Bearer {token}'})
    assert response.status_code==200,response.text
    assert response.json()['status']=='reserved'
    assert response.json()['provider_reference']=='HOTEL123'
    db.refresh(booking); assert booking.status=='reserved'
    db.close()


def test_langgraph_agent_exposes_bookable_provider_tools():
    import pytest
    pytest.importorskip('langchain_core')
    from backend.agent import _tools
    names={tool.name for tool in _tools(user_id=44,search_run_id='test-run')}
    assert 'search_bookable_flights' in names
    assert 'search_reservable_hotels' in names
