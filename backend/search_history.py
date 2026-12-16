"""Persist privacy-minimized flight and hotel search history."""
import json
import math

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import FlightSearchHistory, HotelSearchHistory


def _snapshot(offers, allowed_fields: tuple[str, ...]) -> list[dict]:
    if isinstance(offers, dict):
        offers = offers.get('offers', [])
    if not isinstance(offers, list):
        return []
    snapshot = []
    for offer in offers:
        if not isinstance(offer, dict):
            continue
        item = {}
        for field in allowed_fields:
            value = offer.get(field)
            if isinstance(value, (str, int, float, bool)) and not (isinstance(value, float) and not math.isfinite(value)):
                item[field] = value
        snapshot.append(item)
    return snapshot


def _record(model, db: Session, user_id: int, idempotency_key: str | None, identity: dict, values: dict):
    if idempotency_key:
        existing = db.scalar(select(model).where(
            model.user_id == user_id,
            model.idempotency_key == idempotency_key,
        ))
        if existing:
            if any(getattr(existing, field) != value for field, value in identity.items()):
                raise ValueError('Idempotency key was reused for different search parameters.')
            return existing
    row = model(user_id=user_id, idempotency_key=idempotency_key, **values)
    db.add(row)
    try:
        db.commit()
        return row
    except IntegrityError:
        db.rollback()
        if idempotency_key:
            existing = db.scalar(select(model).where(
                model.user_id == user_id,
                model.idempotency_key == idempotency_key,
            ))
            if existing and all(getattr(existing, field) == value for field, value in identity.items()):
                return existing
        raise


def record_flight_search(
    db: Session,
    user_id: int,
    idempotency_key: str | None,
    origin: str,
    destination: str,
    departure_date: str,
    return_date: str | None,
    adults: int,
    offers,
) -> FlightSearchHistory:
    identity = {
        'origin': origin.upper(),
        'destination': destination.upper(),
        'departure_date': departure_date,
        'return_date': return_date,
        'adults': adults,
    }
    results = _snapshot(
        offers,
        ('offer_id','airline','departure','arrival','return_departure','return_arrival','stops','duration','price','currency','provider','booking_url'),
    )
    return _record(
        FlightSearchHistory,
        db,
        user_id,
        idempotency_key,
        identity,
        {**identity,'provider':'SerpApi / Google Flights','results_count':len(results),'results_json':json.dumps(results,separators=(',',':'))},
    )


def record_hotel_search(
    db: Session,
    user_id: int,
    idempotency_key: str | None,
    city: str,
    check_in: str,
    check_out: str,
    adults: int,
    offers,
) -> HotelSearchHistory:
    identity = {'city':city.strip(),'check_in':check_in,'check_out':check_out,'adults':adults}
    results = _snapshot(
        offers,
        ('hotel','address','star_rating','price','currency','provider','environment','hotel_id','offer_id','disclaimer'),
    )
    return _record(
        HotelSearchHistory,
        db,
        user_id,
        idempotency_key,
        identity,
        {**identity,'provider':'FX-Port','results_count':len(results),'results_json':json.dumps(results,separators=(',',':'))},
    )
