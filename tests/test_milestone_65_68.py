"""Tests for conversational travel planning, preference memory and enquiry CRM."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.database import Base, get_db
from backend import models

@pytest.fixture
def client_db(tmp_path):
    engine=create_engine(f"sqlite:///{tmp_path/'m65.db'}",connect_args={'check_same_thread':False})
    Base.metadata.create_all(engine)
    Session=sessionmaker(bind=engine,autoflush=False,autocommit=False)
    def override():
        db=Session()
        try: yield db
        finally: db.close()
    from backend.main import app
    import backend.main as main
    main._rate.clear()
    app.dependency_overrides[get_db]=override
    client=TestClient(app)
    yield client
    app.dependency_overrides.clear(); Base.metadata.drop_all(engine); engine.dispose()

def register(client,email='m65@example.com'):
    r=client.post('/auth/register',json={'email':email,'password':'Correct-Horse-Battery-9'})
    assert r.status_code==200
    return {'Authorization':f"Bearer {r.json()['token']}"}

def test_preferences_roundtrip_and_validation(client_db):
    h=register(client_db)
    payload={'pace':'Relaxed','currency':'INR','interests':['beaches','food'],'preferred_destinations':['Goa','Kerala'],'hotel_category':'Boutique','food_preferences':['Vegetarian'],'departure_airport':'hyd','travel_group':'Family','typical_budget_inr':50000}
    r=client_db.put('/profile/preferences',headers=h,json=payload)
    assert r.status_code==200
    assert r.json()['departure_airport']=='HYD'
    assert r.json()['preferred_destinations']==['Goa','Kerala']
    assert client_db.get('/profile/preferences?extended=true',headers=h).json()['food_preferences']==['Vegetarian']

def test_customer_enquiry_is_user_scoped(client_db):
    h=register(client_db,'lead-one@example.com')
    r=client_db.post('/enquiries',headers=h,json={'title':'Family Goa holiday','destination':'Goa','departure_city':'Hyderabad','start_date':'2030-01-01','end_date':'2030-01-05','travellers':4,'budget_inr':50000,'interests':['beach','sightseeing'],'package_interest':'comfort'})
    assert r.status_code==200 and r.json()['status']=='new'
    rows=client_db.get('/enquiries',headers=h).json()
    assert len(rows)==1 and rows[0]['destination']=='Goa'
    other=register(client_db,'lead-two@example.com')
    assert client_db.get('/enquiries',headers=other).json()==[]

def test_conversational_plan_uses_server_history_and_search_provider_metadata(client_db,monkeypatch):
    import backend.main as main
    h=register(client_db,'plan@example.com')
    monkeypatch.setattr(main,'answer',lambda prompt,context,history,user_id:{'answer':'Which city are you travelling from?','execution_mode':'unit-test','provider':'gemini','model':'test','tools_used':['search_flights']})
    r=client_db.post('/agent/plan',headers=h,json={'message':'I want a 5 day beach holiday under ₹50000','conversation_id':'testplan','use_documents':False})
    assert r.status_code==200
    assert r.json()['active_search_providers']==['SerpApi / Google Flights','FX-Port']
    assert r.json()['tools_used']==['search_flights']
    assert client_db.get('/agent/history?conversation_id=testplan',headers=h).status_code==200

def test_package_builder_uses_live_search_adapter_outputs(client_db,monkeypatch):
    import backend.main as main
    h=register(client_db,'package@example.com')
    async def fake_flights(origin,destination,departure,adults,return_date):
        return [{'airline':'Test Air','price':12000,'currency':'INR','booking_url':'https://seller.example/flight','provider':'SerpApi'}]
    async def fake_hotels(city,checkin,checkout,adults):
        return [{'hotel':'Test Hotel','price':15000,'currency':'INR','provider':'FX-Port'}]
    monkeypatch.setattr(main,'flights',fake_flights)
    monkeypatch.setattr(main,'hotels',fake_hotels)
    r=client_db.post('/agent/package?origin=HYD&destination=GOI&departure_date=2030-01-01&return_date=2030-01-05&adults=2&budget_inr=50000',headers=h)
    assert r.status_code==200, r.text
    data=r.json()
    assert data['providers']['flights']=='SerpApi / Google Flights'
    assert data['providers']['hotels']=='FX-Port'
    assert len(data['packages'])==3
    assert data['packages'][0]['flight_price_inr']==12000
    assert 'do not create a booking' in data['disclaimer']

def test_saved_package_is_user_scoped_and_deletable(client_db):
    h=register(client_db,'saved-package@example.com')
    r=client_db.post('/packages/saved',headers=h,json={'destination':'Goa','package_tier':'comfort','package':{'known_and_estimated_total_inr':42000,'booking_note':'Search only'}})
    assert r.status_code==200
    saved=client_db.get('/packages/saved',headers=h).json()
    assert saved[0]['package']['known_and_estimated_total_inr']==42000
    other=register(client_db,'other-saved-package@example.com')
    assert client_db.get('/packages/saved',headers=other).json()==[]
    assert client_db.delete(f"/packages/saved/{saved[0]['id']}",headers=other).status_code==404
    assert client_db.delete(f"/packages/saved/{saved[0]['id']}",headers=h).status_code==200
