"""Fail-closed adapters for Duffel/Amadeus booking and Razorpay payments.

No adapter reports success unless the upstream provider returns a successful response.
"""
from __future__ import annotations
import base64, hashlib, hmac, json, os, time
from datetime import datetime, timezone
from typing import Any
import requests
from .config import (AMADEUS_BASE_URL, AMADEUS_CLIENT_ID, AMADEUS_CLIENT_SECRET,
                     AMADEUS_BOOKING_ENABLED, HOTEL_BOOKING_ENABLED, DUFFEL_ACCESS_TOKEN, DUFFEL_BASE_URL, DUFFEL_FLIGHTS_ENABLED, DUFFEL_STAYS_ENABLED,
                     RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, RAZORPAY_WEBHOOK_SECRET,
                     RAZORPAY_BASE_URL)

_token_cache: dict[str, Any] = {"access_token": "", "expires_at": 0.0}

class ProviderOutcomeUnknown(RuntimeError):
    """The provider may have created the booking but did not return a usable confirmation."""

def duffel_request(method: str, path: str, *, json_body: dict | None = None, params: dict | None = None, idempotency_key: str | None = None, extra_headers: dict | None = None) -> dict:
    if not DUFFEL_ACCESS_TOKEN:
        raise RuntimeError("DUFFEL_ACCESS_TOKEN is not configured.")
    headers = {"Authorization": f"Bearer {DUFFEL_ACCESS_TOKEN}", "Accept": "application/json", "Content-Type": "application/json", "Duffel-Version": "v2"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    if extra_headers:
        headers.update({k:v for k,v in extra_headers.items() if k.lower() in {'x-duffel-device-ip','x-duffel-device-user-agent'}})
    response = requests.request(method, f"{DUFFEL_BASE_URL}{path}", json=json_body, params=params, headers=headers, timeout=140)
    response.raise_for_status()
    return response.json() if response.content else {}


def duffel_price_flight_offer(offer: dict) -> dict:
    offer_id = str((offer or {}).get("id") or "")
    if not offer_id:
        raise ValueError("A Duffel flight offer ID is required.")
    return duffel_request("GET", f"/air/offers/{offer_id}")


def duffel_create_flight_order(priced_offer: dict, travelers: list[dict], idempotency_key: str | None = None) -> dict:
    if not DUFFEL_FLIGHTS_ENABLED:
        raise RuntimeError("Duffel flight order creation is disabled. Complete test-mode validation and enable DUFFEL_FLIGHTS_ENABLED.")
    data = priced_offer.get("data", priced_offer)
    offer_id = str(data.get("id") or "")
    if not offer_id:
        raise ValueError("Revalidated Duffel offer is missing its ID.")
    provider_passengers = data.get("passengers") or []
    if len(provider_passengers) != len(travelers):
        raise ValueError("Passenger count must match the revalidated Duffel offer.")
    passengers = []
    for source, person in zip(provider_passengers, travelers):
        name = person.get("name") or {}
        contact = person.get("contact") or {}
        phone = (contact.get("phones") or [{}])[0]
        passengers.append({
            "id": source.get("id"), "given_name": name.get("firstName"), "family_name": name.get("lastName"),
            "born_on": person.get("dateOfBirth"), "gender": "m" if person.get("gender") == "MALE" else "f", "title": "mr" if person.get("gender") == "MALE" else "ms",
            "email": contact.get("emailAddress"),
            "phone_number": "+" + str(phone.get("countryCallingCode", "")) + str(phone.get("number", "")),
        })
    total = str(data.get("total_amount") or "")
    currency = str(data.get("total_currency") or "")
    if not total or currency != "INR":
        raise ValueError("Duffel offer must have a valid INR total before checkout.")
    payload = {"data": {"selected_offers": [offer_id], "passengers": passengers,
                         "payments": [{"type": "balance", "currency": currency, "amount": total}]}}
    return duffel_request("POST", "/air/orders", json_body=payload, idempotency_key=idempotency_key)


def duffel_retrieve_flight_order(order_id: str) -> dict:
    return duffel_request("GET", f"/air/orders/{order_id}")


def duffel_cancel_flight_order(order_id: str) -> dict:
    """Create a cancellation quote only; customer approval is required before confirmation."""
    order = duffel_retrieve_flight_order(order_id).get("data", {})
    if "cancel" not in (order.get("available_actions") or []):
        raise RuntimeError("Duffel reports that this order cannot be cancelled through the API.")
    pending = duffel_request("POST", "/air/order_cancellations", json_body={"data": {"order_id": order_id}}).get("data", {})
    if not pending.get("id"):
        raise ProviderOutcomeUnknown("Duffel cancellation quote did not include an ID.")
    if pending.get("order_id") and pending.get("order_id") != order_id:
        raise ProviderOutcomeUnknown("Duffel cancellation quote does not match the requested order.")
    return {"data": pending, "requires_customer_approval": True}


def duffel_confirm_flight_cancellation(order_id: str, cancellation_id: str) -> dict:
    quote = duffel_request("GET", f"/air/order_cancellations/{cancellation_id}").get("data", {})
    if quote.get("order_id") != order_id:
        raise ValueError("Cancellation quote does not belong to this flight order.")
    if quote.get("confirmed_at"):
        return {"data": quote, "already_confirmed": True}
    expires_at = quote.get("expires_at")
    if expires_at:
        from datetime import datetime, timezone
        expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
        if expiry <= datetime.now(timezone.utc):
            raise ValueError("Cancellation quote expired. Request a fresh quote.")
    return duffel_request("POST", f"/air/order_cancellations/{cancellation_id}/actions/confirm")


def duffel_create_stay_quote(rate_id: str) -> dict:
    if not rate_id:
        raise ValueError("Duffel stay rate ID is required.")
    return duffel_request("POST", "/stays/quotes", json_body={"data": {"rate_id": rate_id}})


def duffel_create_stay_booking(quote_id: str, guests: list[dict], contact_email: str, phone_number: str, idempotency_key: str | None = None, device_ip: str = '', device_user_agent: str = '') -> dict:
    if not DUFFEL_STAYS_ENABLED:
        raise RuntimeError("Duffel Stays booking is disabled. Complete Stays access and test-mode validation first.")
    payload = {"data": {"quote_id": quote_id, "email": contact_email, "phone_number": phone_number,
                         "guests": [{"given_name": g["first_name"], "family_name": g["last_name"]} for g in guests]}}
    return duffel_request("POST", "/stays/bookings", json_body=payload, idempotency_key=idempotency_key, extra_headers={'x-duffel-device-ip':device_ip,'x-duffel-device-user-agent':device_user_agent})


def duffel_retrieve_stay_booking(booking_id: str) -> dict:
    return duffel_request("GET", f"/stays/bookings/{booking_id}")


def duffel_cancel_stay_booking(booking_id: str) -> dict:
    return duffel_request("POST", f"/stays/bookings/{booking_id}/actions/cancel", json_body={"data": {}})


def amadeus_access_token() -> str:
    if not AMADEUS_CLIENT_ID or not AMADEUS_CLIENT_SECRET:
        raise RuntimeError("Amadeus API credentials are not configured.")
    if _token_cache["access_token"] and _token_cache["expires_at"] > time.time() + 45:
        return str(_token_cache["access_token"])
    response = requests.post(
        f"{AMADEUS_BASE_URL}/v1/security/oauth2/token",
        data={"grant_type": "client_credentials", "client_id": AMADEUS_CLIENT_ID,
              "client_secret": AMADEUS_CLIENT_SECRET}, timeout=20)
    response.raise_for_status()
    payload = response.json()
    _token_cache["access_token"] = payload["access_token"]
    _token_cache["expires_at"] = time.time() + int(payload.get("expires_in", 1500))
    return str(payload["access_token"])

def amadeus_request(method: str, path: str, *, json_body: dict | None = None, params: dict | None = None):
    token = amadeus_access_token()
    response = requests.request(method, f"{AMADEUS_BASE_URL}{path}", json=json_body,
        params=params, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"}, timeout=35)
    response.raise_for_status()
    return response.json() if response.content else {}

def price_flight_offer(offer: dict) -> dict:
    if DUFFEL_ACCESS_TOKEN:
        return duffel_price_flight_offer(offer)
    if not isinstance(offer, dict) or not offer.get("id"):
        raise ValueError("A complete flight offer returned by Amadeus is required.")
    return amadeus_request("POST", "/v1/shopping/flight-offers/pricing",
        json_body={"data": {"type": "flight-offers-pricing", "flightOffers": [offer]}})

def create_flight_order(priced_offer: dict, travelers: list[dict], idempotency_key: str | None = None) -> dict:
    if DUFFEL_ACCESS_TOKEN:
        return duffel_create_flight_order(priced_offer, travelers, idempotency_key)
    if not AMADEUS_BOOKING_ENABLED:
        raise RuntimeError("Legacy Amadeus flight order creation is disabled. New Itinera ticket orders require enabled Duffel Flights access.")
    if not isinstance(priced_offer, dict) or not priced_offer.get("id"):
        raise ValueError("A repriced Amadeus flight offer is required.")
    payload = {"data": {"type": "flight-order", "flightOffers": [priced_offer], "travelers": travelers}}
    return amadeus_request("POST", "/v1/booking/flight-orders", json_body=payload)

def retrieve_flight_order(order_id: str) -> dict:
    if DUFFEL_ACCESS_TOKEN:
        return duffel_retrieve_flight_order(order_id)
    if not AMADEUS_BOOKING_ENABLED: raise RuntimeError("Amadeus flight order management is disabled.")
    return amadeus_request("GET", f"/v1/booking/flight-orders/{order_id}")

def cancel_flight_order(order_id: str) -> dict:
    if DUFFEL_ACCESS_TOKEN:
        return duffel_cancel_flight_order(order_id)
    if not AMADEUS_BOOKING_ENABLED: raise RuntimeError("Amadeus flight order cancellation is disabled.")
    return amadeus_request("DELETE", f"/v1/booking/flight-orders/{order_id}")

def confirm_flight_cancellation(order_id: str, cancellation_id: str) -> dict:
    if not DUFFEL_ACCESS_TOKEN:
        raise RuntimeError("Flight cancellation confirmation requires Duffel.")
    return duffel_confirm_flight_cancellation(order_id, cancellation_id)


def create_hotel_order(offer_id: str, guests: list[dict], contact_email: str, idempotency_key: str | None = None, phone_number: str = '', device_ip: str = '', device_user_agent: str = '') -> dict:
    if not DUFFEL_ACCESS_TOKEN or not DUFFEL_STAYS_ENABLED:
        raise RuntimeError("Hotel reservation creation requires enabled Duffel Stays access. FX-Port and legacy hotel search results are not bookable.")
    phone = phone_number or (guests[0].get("phone", "") if guests else "")
    return duffel_create_stay_booking(offer_id, guests, contact_email, phone, idempotency_key, device_ip, device_user_agent)

def cancel_hotel_order(order_id: str) -> dict:
    if not DUFFEL_ACCESS_TOKEN:
        raise RuntimeError("Hotel cancellation requires the configured Duffel Stays provider.")
    return duffel_cancel_stay_booking(order_id)

def price_hotel_offer(offer_id: str) -> dict:
    if not DUFFEL_ACCESS_TOKEN or not DUFFEL_STAYS_ENABLED:
        raise RuntimeError("Hotel room-rate revalidation requires enabled Duffel Stays access.")
    return duffel_create_stay_quote(offer_id)

def razorpay_configured() -> bool:
    return bool(RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET and RAZORPAY_WEBHOOK_SECRET)


def razorpay_request(method: str, path: str, payload: dict | None = None, extra_headers: dict | None = None) -> dict:
    if not RAZORPAY_KEY_ID or not RAZORPAY_KEY_SECRET:
        raise RuntimeError("Razorpay API credentials are not configured.")
    response = requests.request(method, f"{RAZORPAY_BASE_URL}{path}", json=payload,
        headers=extra_headers or {}, auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET), timeout=25)
    response.raise_for_status()
    return response.json() if response.content else {}


def create_razorpay_order(amount_minor: int, currency: str, receipt: str, notes: dict | None = None) -> dict:
    if amount_minor <= 0: raise ValueError("Payment amount must be greater than zero.")
    return razorpay_request("POST", "/v1/orders", {"amount": amount_minor, "currency": currency,
        "receipt": receipt, "notes": notes or {}})


def verify_checkout_signature(order_id: str, payment_id: str, signature: str) -> bool:
    if not RAZORPAY_KEY_SECRET: return False
    expected = hmac.new(RAZORPAY_KEY_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def verify_webhook_signature(raw_body: bytes, signature: str) -> bool:
    if not RAZORPAY_WEBHOOK_SECRET: return False
    expected = hmac.new(RAZORPAY_WEBHOOK_SECRET.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def create_razorpay_refund(payment_id: str, amount_minor: int, receipt_key: str, reason: str) -> dict:
    payload = {"amount": amount_minor, "notes": {"idempotency_key": receipt_key, "reason": reason[:200]}}
    return razorpay_request("POST", f"/v1/payments/{payment_id}/refund", payload,
        extra_headers={"X-Refund-Idempotency": receipt_key})


def fetch_razorpay_payment(payment_id: str) -> dict:
    return razorpay_request("GET", f"/v1/payments/{payment_id}")
