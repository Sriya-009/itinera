import httpx
from datetime import date, datetime, timezone
from .config import *

async def geocode(city:str):
    async with httpx.AsyncClient(timeout=15) as c:
        r=await c.get("https://geocoding-api.open-meteo.com/v1/search",params={"name":city,"count":1,"language":"en","format":"json"}); r.raise_for_status()
        items=r.json().get("results",[])
        if not items: raise ValueError(f"Could not find destination: {city}")
        x=items[0]; return {"name":x["name"],"country":x.get("country",""),"latitude":x["latitude"],"longitude":x["longitude"]}
async def weather(city:str):
    place=await geocode(city)
    async with httpx.AsyncClient(timeout=15) as c:
        r=await c.get("https://api.open-meteo.com/v1/forecast",params={"latitude":place["latitude"],"longitude":place["longitude"],"daily":"weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max","timezone":"auto","forecast_days":7}); r.raise_for_status()
    return {"location":place,"forecast":r.json().get("daily",{})}
async def flights(origin:str,destination:str,departure_date:str,adults:int=1,return_date:str|None=None):
    from .travel_providers import serpapi_flights
    return await serpapi_flights(origin,destination,departure_date,adults,return_date)
async def hotels(city:str,check_in:str,check_out:str,adults:int=1):
    from .travel_providers import fxport_hotels
    from .config import FX_PORT_HOTEL_RESIDENCY, FX_PORT_HOTEL_RADIUS_METERS
    return await fxport_hotels(city,check_in,check_out,adults,FX_PORT_HOTEL_RADIUS_METERS,FX_PORT_HOTEL_RESIDENCY)

# Synchronous wrappers are used by LangGraph's synchronous tool executor.
def weather_sync(city: str):
    import requests
    geo = requests.get('https://geocoding-api.open-meteo.com/v1/search', params={'name': city, 'count': 1, 'language': 'en', 'format': 'json'}, timeout=15)
    geo.raise_for_status(); results = geo.json().get('results', [])
    if not results: return {'error': f'No destination found for {city}'}
    p = results[0]
    res = requests.get('https://api.open-meteo.com/v1/forecast', params={'latitude': p['latitude'], 'longitude': p['longitude'], 'daily': 'weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max', 'timezone': 'auto', 'forecast_days': 7}, timeout=15)
    res.raise_for_status()
    return {'source': 'Open-Meteo', 'location': p.get('name'), 'country': p.get('country'), 'daily': res.json().get('daily', {})}

def flight_search_sync(origin: str, destination: str, departure_date: str, adults: int = 1, return_date: str | None = None):
    """SerpApi Google Flights search for the LangGraph tool executor."""
    from .travel_providers import serpapi_flights_sync
    date.fromisoformat(departure_date)
    if return_date and date.fromisoformat(return_date) <= date.fromisoformat(departure_date):
        raise ValueError('Return date must be after departure date.')
    if not 1 <= adults <= 9: raise ValueError('Adults must be between 1 and 9.')
    return serpapi_flights_sync(origin, destination, departure_date, adults, return_date)

def hotel_search_sync(city: str, check_in: str, check_out: str, adults: int = 1):
    """FX-Port hotel availability search for the LangGraph tool executor."""
    from .travel_providers import fxport_hotels_sync
    if not 1 <= adults <= 9: raise ValueError('Adults must be between 1 and 9.')
    return fxport_hotels_sync(city, check_in, check_out, adults)


def places_sync(city: str, category: str = 'attraction'):
    """Discover mapped places via OpenStreetMap Overpass; results are community data."""
    import requests
    from .config import OVERPASS_URL
    category = category.lower().strip()
    tags = {'attraction': ('tourism', 'attraction'), 'restaurant': ('amenity', 'restaurant'), 'hotel': ('tourism', 'hotel')}
    if category not in tags:
        raise ValueError('Category must be attraction, restaurant or hotel.')
    geo = requests.get('https://geocoding-api.open-meteo.com/v1/search', params={'name': city, 'count': 1, 'language': 'en', 'format': 'json'}, timeout=15)
    geo.raise_for_status()
    results = geo.json().get('results', [])
    if not results:
        return {'source': 'OpenStreetMap', 'location': city, 'places': []}
    place = results[0]
    key, value = tags[category]
    query = f'[out:json][timeout:20];(node["{key}"="{value}"](around:12000,{place["latitude"]},{place["longitude"]});way["{key}"="{value}"](around:12000,{place["latitude"]},{place["longitude"]}););out center tags 30;'
    response = requests.post(OVERPASS_URL, data={'data': query}, headers={'User-Agent': 'ItineraTravelPlanner/1.0'}, timeout=25)
    response.raise_for_status()
    items = []
    for row in response.json().get('elements', [])[:30]:
        tags_data = row.get('tags', {})
        lat = row.get('lat', (row.get('center') or {}).get('lat'))
        lon = row.get('lon', (row.get('center') or {}).get('lon'))
        if lat is None or lon is None: continue
        items.append({'name': tags_data.get('name', 'Unnamed place'), 'category': category, 'latitude': lat, 'longitude': lon, 'address': ', '.join(x for x in [tags_data.get('addr:street'), tags_data.get('addr:city')] if x), 'website': tags_data.get('website'), 'source': 'OpenStreetMap'})
    return {'source': 'OpenStreetMap', 'attribution': '© OpenStreetMap contributors', 'location': {'name': place.get('name'), 'country': place.get('country'), 'latitude': place['latitude'], 'longitude': place['longitude']}, 'places': items}


def route_sync(start_lat: float, start_lon: float, end_lat: float, end_lon: float):
    """Configurable OSRM-compatible routing with bounded timeout and optional fallback."""
    import requests
    from .config import ROUTING_BASE_URL, ROUTING_TIMEOUT_SECONDS, ROUTING_PROVIDER, ROUTING_FALLBACK_URL
    if ROUTING_PROVIDER != 'osrm':
        raise RuntimeError(f'Unsupported ROUTING_PROVIDER={ROUTING_PROVIDER!r}; configure a supported adapter before enabling routes.')
    urls=[(ROUTING_PROVIDER,ROUTING_BASE_URL)]
    if ROUTING_FALLBACK_URL and ROUTING_FALLBACK_URL != ROUTING_BASE_URL:
        urls.append(('fallback',ROUTING_FALLBACK_URL))
    last_error=None
    for label,base_url in urls:
        try:
            response=requests.get(f'{base_url}/route/v1/driving/{start_lon},{start_lat};{end_lon},{end_lat}',
                params={'overview':'full','geometries':'geojson','steps':'false'},
                timeout=max(2.0,min(30.0,ROUTING_TIMEOUT_SECONDS)))
            response.raise_for_status(); payload=response.json()
            if payload.get('code')!='Ok' or not payload.get('routes'): raise ValueError('No driving route returned.')
            route=payload['routes'][0]
            return {'provider':f'{label}:{ROUTING_PROVIDER}','distance_km':round(route['distance']/1000,2),
                'duration_minutes':round(route['duration']/60),'geometry':route['geometry'],
                'traffic_included':False,'is_fallback':label=='fallback'}
        except Exception as exc:
            last_error=exc
    raise RuntimeError('All configured routing providers failed.') from last_error
