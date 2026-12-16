"""Search-only travel provider adapters.

Flights: SerpApi Google Flights results (links out to Google Flights / sellers).
Hotels: FX-Port hotel search (sandbox/live selected by fxp_test_/fxp_live_ key).
This module never creates a flight or hotel reservation.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import urlencode
import httpx
from . import config

SERPAPI_URL = "https://serpapi.com/search.json"
FX_PORT_BASE = "https://api.fx-port.com/api/v1"


def _require_serpapi_key() -> str:
    key = config.SERPAPI_API_KEY.strip()
    if not key:
        raise RuntimeError("Flight search is not configured. Add SERPAPI_API_KEY to .env.")
    return key


def _require_fx_port_key() -> str:
    key = config.FX_PORT_API_KEY.strip()
    if not key:
        raise RuntimeError("Hotel search is not configured. Add FX_PORT_API_KEY (fxp_test_... sandbox key) to .env.")
    if not key.startswith(("fxp_test_", "fxp_live_")):
        raise RuntimeError("FX_PORT_API_KEY must start with fxp_test_ (sandbox) or fxp_live_ (live).")
    return key


def _flight_link(params: dict[str, Any], metadata: dict[str, Any]) -> str:
    url = metadata.get("google_flights_url")
    if isinstance(url, str) and url.startswith("https://www.google.com/travel/flights"):
        return url
    # Safe fallback: link to the public Google Flights search, not a fabricated seller URL.
    query = urlencode({"q": f"Flights from {params['departure_id']} to {params['arrival_id']} on {params['outbound_date']}"})
    return f"https://www.google.com/travel/flights?{query}"


async def serpapi_flights(origin: str, destination: str, departure_date: str,
                          adults: int = 1, return_date: str | None = None) -> list[dict[str, Any]]:
    date.fromisoformat(departure_date)
    if return_date and date.fromisoformat(return_date) <= date.fromisoformat(departure_date):
        raise ValueError("Return date must be after departure date.")
    if not 1 <= adults <= 9:
        raise ValueError("Adults must be between 1 and 9.")
    base_params: dict[str, Any] = {
        "engine": "google_flights", "api_key": _require_serpapi_key(),
        "departure_id": origin.upper(), "arrival_id": destination.upper(),
        "outbound_date": departure_date, "adults": adults,
        "currency": "INR", "gl": "in", "hl": "en",
        "type": "1" if return_date else "2",
    }
    if return_date:
        base_params["return_date"] = return_date
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.get(SERPAPI_URL, params=base_params)
        response.raise_for_status()
        body = response.json()
        if body.get("error"):
            raise RuntimeError(str(body["error"])[:300])
        rows = (body.get("best_flights") or []) + (body.get("other_flights") or [])
        metadata = body.get("search_metadata") or {}
        link = _flight_link(base_params, metadata)
        results: list[dict[str, Any]] = []
        if return_date:
            # Google Flights requires a second departure_token request to retrieve
            # return-leg choices. Limit this to five ranked outbound candidates to
            # control latency and API-credit use.
            for outbound in rows[:5]:
                token = outbound.get("departure_token")
                outbound_segments = outbound.get("flights") or []
                if not token or not outbound_segments:
                    continue
                
                return_params = {
                    **base_params,
                    "departure_token": token,
                }

                try:
                    return_response = await client.get(SERPAPI_URL, params=return_params)
                    return_response.raise_for_status()
                    return_body = return_response.json()
                    if return_body.get("error"):
                        continue
                    return_rows = (return_body.get("best_flights") or []) + (return_body.get("other_flights") or [])
                    if not return_rows:
                        continue
                    inbound = return_rows[0]
                    inbound_segments = inbound.get("flights") or []
                    if not inbound_segments:
                        continue
                    results.append(_normalise_flight(outbound, base_params, metadata, return_row=inbound))
                except httpx.HTTPError:
                    # Keep other outbound choices available if one return lookup fails.
                    continue
        else:
            for item in rows[:30]:
                if item.get("flights"):
                    results.append(_normalise_flight(item, base_params, metadata))
        return results[:30]


def _normalise_flight(item: dict[str, Any], params: dict[str, Any],
                      metadata: dict[str, Any], return_row: dict[str, Any] | None = None) -> dict[str, Any]:
    outbound_segments = item.get("flights") or []
    inbound_segments = (return_row or {}).get("flights") or []
    first, last = outbound_segments[0], outbound_segments[-1]
    dep, arr = first.get("departure_airport") or {}, last.get("arrival_airport") or {}
    airlines = list(dict.fromkeys(str(s.get("airline")) for s in outbound_segments + inbound_segments if s.get("airline")))
    return_dep = (inbound_segments[0].get("departure_airport") or {}).get("time", "") if inbound_segments else ""
    return_arr = (inbound_segments[-1].get("arrival_airport") or {}).get("time", "") if inbound_segments else ""
    price = (return_row or {}).get("price", item.get("price"))
    total_duration = int(item.get("total_duration") or 0) + int((return_row or {}).get("total_duration") or 0)
    stops = max(0, len(outbound_segments) - 1) + max(0, len(inbound_segments) - 1)
    link = _flight_link(params, metadata)
    return {
        "offer_id": (return_row or {}).get("booking_token") or item.get("booking_token") or item.get("departure_token") or f"{dep.get('id','')}-{arr.get('id','')}-{dep.get('time','')}",
        "price": price, "currency": "INR", "airline": ", ".join(airlines) or "Airline information unavailable",
        "departure": dep.get("time", ""), "arrival": arr.get("time", ""),
        "return_departure": return_dep, "return_arrival": return_arr,
        "origin_airport": dep.get("id", params["departure_id"]),
        "destination_airport": arr.get("id", params["arrival_id"]),
        "stops": stops, "duration": total_duration or item.get("total_duration"),
        "booking_url": link, "google_flights_url": link,
        "booking_token": (return_row or {}).get("booking_token") or item.get("booking_token"),
        "provider": "SerpApi / Google Flights", "result_type": "round_trip" if return_row else "one_way",
        "is_live_search_result": True,
        "disclaimer": "Indicative search result. Verify current fare and availability with the airline or seller before purchase. Itinera does not issue tickets.",
    }


async def fxport_hotels(city: str, check_in: str, check_out: str,
                        adults: int = 1, radius: int = 5000,
                        residency: str = "in") -> list[dict[str, Any]]:
    ci, co = date.fromisoformat(check_in), date.fromisoformat(check_out)
    if co <= ci:
        raise ValueError("Check-out must be after check-in.")
    if not 1 <= adults <= 9:
        raise ValueError("Adults must be between 1 and 9.")
    if not 100 <= radius <= 70000:
        raise ValueError("Hotel search radius must be between 100 and 70000 meters.")
    key = _require_fx_port_key()
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=50, headers=headers) as client:
        loc_response = await client.get(f"{FX_PORT_BASE}/hotels/locations/search", params={"query": city})
        loc_response.raise_for_status()
        loc_body = loc_response.json()
        nested = loc_body.get("data") if isinstance(loc_body.get("data"), dict) else {}
        locations = loc_body.get("locations") or nested.get("locations") or []
        if not locations:
            raise RuntimeError(f"FX-Port did not return a matching location for {city!r}.")
        place = locations[0]
        latitude = place.get("latitude")
        longitude = place.get("longitude")
        if latitude is None or longitude is None:
            raise RuntimeError("FX-Port location result did not include coordinates.")
        payload = {
            "latitude": float(latitude), "longitude": float(longitude), "radius": radius,
            "checkin": check_in, "checkout": check_out, "residency": residency.lower(),
            "language": "en", "guests": [{"adults": adults, "children": []}],
        }
        search_response = await client.post(f"{FX_PORT_BASE}/hotels/search_advanced", json=payload)
        search_response.raise_for_status()
        body = search_response.json()
    details = body.get("hotels_details") or []
    pricing = body.get("hotels_pricing") or {}
    offers: list[dict[str, Any]] = []
    for hotel in details:
        hotel_id = str(hotel.get("id", ""))
        price = pricing.get(hotel_id) or {}
        if not hotel_id:
            continue
        offers.append({
            "hotel": hotel.get("name") or "Hotel", "hotel_id": hotel_id,
            "address": hotel.get("address", ""), "star_rating": hotel.get("star_rating"),
            "latitude": hotel.get("latitude"), "longitude": hotel.get("longitude"),
            "images": hotel.get("images") or [], "amenities": hotel.get("amenity_groups") or [],
            "price": price.get("final_price"), "currency": price.get("agency_currency") or "—",
            "check_in": check_in, "check_out": check_out,
            "offer_id": f"{hotel_id}:{body.get('search_id','')}",
            "provider": "FX-Port", "environment": body.get("environment", "unknown"),
            "search_status": body.get("status", "unknown"),
            "booking_enabled": False,
            "disclaimer": "Search price for the whole stay. Not a room-level quote or reservation; check room rates and cancellation terms before booking.",
        })
    return offers


def serpapi_flights_sync(origin: str, destination: str, departure_date: str,
                         adults: int = 1, return_date: str | None = None):
    import asyncio
    return {"source": "SerpApi / Google Flights", "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "journey_type": "round_trip" if return_date else "one_way",
            "offers": asyncio.run(serpapi_flights(origin, destination, departure_date, adults, return_date))}


def fxport_hotels_sync(city: str, check_in: str, check_out: str, adults: int = 1, residency: str | None = None):
    import asyncio
    residency = residency or config.FX_PORT_HOTEL_RESIDENCY
    return {"source": "FX-Port", "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "offers": asyncio.run(fxport_hotels(city, check_in, check_out, adults,
                                                config.FX_PORT_HOTEL_RADIUS_METERS, residency))}


def amadeus_flight_offers(origin: str, destination: str, departure_date: str, adults: int = 1, return_date: str | None = None) -> dict[str, Any]:
    """Return actual Amadeus Flight Offers suitable for later provider revalidation."""
    from .commerce import amadeus_request
    date.fromisoformat(departure_date)
    if return_date and date.fromisoformat(return_date) <= date.fromisoformat(departure_date):
        raise ValueError("Return date must be after departure date.")
    if not 1 <= adults <= 9:
        raise ValueError("Adults must be between 1 and 9.")
    params = {"originLocationCode": origin.upper(), "destinationLocationCode": destination.upper(),
              "departureDate": departure_date, "adults": adults, "currencyCode": "INR", "max": 20}
    if return_date: params["returnDate"] = return_date
    result = amadeus_request("GET", "/v2/shopping/flight-offers", params=params)
    return {"source": "Amadeus Flight Offers", "offers": result.get("data", []),
            "dictionaries": result.get("dictionaries", {}), "retrieved_at": datetime.now(timezone.utc).isoformat()}


def amadeus_hotel_offers(city_code: str, check_in: str, check_out: str, adults: int = 1) -> dict[str, Any]:
    """Return room-level Amadeus Hotel Offers; never substitutes FX-Port search-only prices."""
    from .commerce import amadeus_request
    ci, co = date.fromisoformat(check_in), date.fromisoformat(check_out)
    if co <= ci: raise ValueError("Check-out must be after check-in.")
    if not 1 <= adults <= 9: raise ValueError("Adults must be between 1 and 9.")
    hotels = amadeus_request("GET", "/v1/reference-data/locations/hotels/by-city",
        params={"cityCode": city_code.upper(), "radius": 20, "radiusUnit": "KM", "hotelSource": "ALL"})
    hotel_ids = [str(x.get("hotelId")) for x in hotels.get("data", []) if x.get("hotelId")][:20]
    if not hotel_ids:
        return {"source": "Amadeus Hotel Offers", "offers": [], "retrieved_at": datetime.now(timezone.utc).isoformat()}
    offers = amadeus_request("GET", "/v3/shopping/hotel-offers", params={
        "hotelIds": ",".join(hotel_ids), "adults": adults, "checkInDate": check_in,
        "checkOutDate": check_out, "currency": "INR", "bestRateOnly": True})
    return {"source": "Amadeus Hotel Offers", "offers": offers.get("data", []),
            "retrieved_at": datetime.now(timezone.utc).isoformat()}


def duffel_flight_offers(origin: str, destination: str, departure_date: str, adults: int = 1, return_date: str | None = None) -> dict[str, Any]:
    from .commerce import duffel_request
    date.fromisoformat(departure_date)
    if return_date and date.fromisoformat(return_date) <= date.fromisoformat(departure_date): raise ValueError("Return date must be after departure date.")
    if not 1 <= adults <= 9: raise ValueError("Adults must be between 1 and 9.")
    slices = [{"origin": origin.upper(), "destination": destination.upper(), "departure_date": departure_date}]
    if return_date: slices.append({"origin": destination.upper(), "destination": origin.upper(), "departure_date": return_date})
    payload = {"data": {"slices": slices, "passengers": [{"type": "adult"} for _ in range(adults)], "cabin_class": "economy"}}
    result = duffel_request("POST", "/air/offer_requests", json_body=payload, params={"return_offers": "true"})
    data = result.get("data", {})
    return {"source": "Duffel Flights", "offer_request_id": data.get("id"), "offers": data.get("offers", []),
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "booking_enabled": config.DUFFEL_FLIGHTS_ENABLED}


def duffel_stays_search(city: str, check_in: str, check_out: str, adults: int = 1, radius_km: float = 5) -> dict[str, Any]:
    from .commerce import duffel_request
    ci, co = date.fromisoformat(check_in), date.fromisoformat(check_out)
    if co <= ci: raise ValueError("Check-out must be after check-in.")
    if not 1 <= adults <= 9: raise ValueError("Adults must be between 1 and 9.")
    import requests
    geo = requests.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1, "language": "en", "format": "json"}, timeout=20)
    geo.raise_for_status(); rows = geo.json().get("results", [])
    if not rows: raise ValueError(f"Could not geocode destination {city!r}.")
    place = rows[0]
    payload = {"data": {"location": {"radius": radius_km, "geographic_coordinates": {"latitude": place["latitude"], "longitude": place["longitude"]}},
                         "check_in_date": check_in, "check_out_date": check_out,
                         "guests": [{"type": "adult"} for _ in range(adults)], "rooms": 1}}
    result = duffel_request("POST", "/stays/search", json_body=payload)
    data = result.get("data", {})
    return {"source": "Duffel Stays", "search_id": data.get("id"), "results": data.get("results", []),
            "location": {"name": place.get("name"), "country": place.get("country")},
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "booking_enabled": config.DUFFEL_STAYS_ENABLED}


def duffel_stays_rates(search_result_id: str) -> dict[str, Any]:
    from .commerce import duffel_request
    if not search_result_id: raise ValueError("Duffel Stays search result ID is required.")
    return duffel_request("POST", f"/stays/search_results/{search_result_id}/actions/fetch_all_rates", json_body={"data": {}})
