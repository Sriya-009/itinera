
import os
import requests
from dotenv import load_dotenv

load_dotenv()

key = os.getenv("SERPAPI_API_KEY")

if not key:
    print("SerpApi key missing")
    raise SystemExit(1)

params = {
    "engine": "google_flights",
    "departure_id": "HYD",
    "arrival_id": "GOI",
    "outbound_date": "2027-01-12",
    "return_date": "2027-01-16",
    "type": "1",
    "adults": 2,
    "currency": "INR",
    "gl": "in",
    "hl": "en",
    "api_key": key
}

response = requests.get(
    "https://serpapi.com/search.json",
    params=params,
    timeout=60
)

print("HTTP STATUS:", response.status_code)

data = response.json()

print("RESPONSE ERROR:", data.get("error"))
print("RESPONSE KEYS:", list(data.keys()))
print("BEST FLIGHTS:", len(data.get("best_flights", [])))
print("OTHER FLIGHTS:", len(data.get("other_flights", [])))
print("SEARCH STATUS:", data.get("search_metadata", {}).get("status"))
print("SEARCH INFORMATION:", data.get("search_information"))
for flight in data.get("best_flights", []):
    print("\n--- OUTBOUND FLIGHT ---")
    print("Airline:", [
        x.get("airline") for x in flight.get("flights", [])
    ])
    print("Price:", flight.get("price"))
    print("Departure token:", bool(flight.get("departure_token")))
    print("Booking token:", bool(flight.get("booking_token")))

import requests

first_flight = data["best_flights"][0]
token = first_flight.get("departure_token")

print("\nTESTING RETURN FLIGHT LOOKUP")

return_response = requests.get(
    "https://serpapi.com/search.json",
    params={
        "engine": "google_flights",
        "departure_token": token,
        "currency": "INR",
        "gl": "in",
        "hl": "en",
        "api_key": key
    },
    timeout=60
)

return_data = return_response.json()

print("HTTP:", return_response.status_code)
print("ERROR:", return_data.get("error"))
print("KEYS:", list(return_data.keys()))
print("BEST:", len(return_data.get("best_flights", [])))
print("OTHER:", len(return_data.get("other_flights", [])))