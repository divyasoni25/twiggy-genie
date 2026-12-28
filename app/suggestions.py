"""Suggestions from the time of day and the current weather in the user's city (Open-Meteo, no key needed)."""
import logging
import time
from datetime import datetime, timedelta, timezone

import httpx

from .auth import CITY_CENTERS

log = logging.getLogger("twiggy")
CACHE_SECONDS = 900
_cache: dict[str, tuple[float, dict | None]] = {}

MEALS = [(4, "a late-night bite", "A dessert under ₹150"), (11, "breakfast", "A light breakfast under ₹200"), (16, "lunch", "Something filling for lunch under ₹350"),
         (19, "an evening snack", "A street food snack under ₹200"), (23, "dinner", "Something spicy for dinner under ₹300"),
         (24, "a late-night bite", "A dessert under ₹150")]
MOODS = {"rainy": ("It's raining", "Something hot and spicy under ₹300"),
         "hot": ("It's hot out", "Something light and not spicy under ₹300"),
         "cold": ("It's chilly", "Something spicy under ₹300")}


def fetch_weather(city: str) -> dict | None:
    hit = _cache.get(city)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    c, out = CITY_CENTERS[city], None
    try:
        r = httpx.get("https://api.open-meteo.com/v1/forecast", timeout=2,
                      params={"latitude": c["lat"], "longitude": c["lng"], "current": "temperature_2m,precipitation"})
        r.raise_for_status()
        now = r.json()["current"]
        out = {"temperature": round(now["temperature_2m"]), "raining": now["precipitation"] > 0}
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
        log.warning("weather unavailable: %s", type(e).__name__)
    _cache[city] = (time.monotonic(), out)
    return out


def mood(weather: dict | None) -> str | None:
    if not weather:
        return None
    if weather["raining"]:
        return "rainy"
    return "hot" if weather["temperature"] >= 32 else "cold" if weather["temperature"] <= 18 else None


def suggest(city: str) -> dict:
    hour = (datetime.now(timezone.utc) + timedelta(minutes=330)).hour
    _, meal, chip = next(m for m in MEALS if hour < m[0])
    weather = fetch_weather(city)
    m = mood(weather)
    line = f"{MOODS[m][0] if m else 'It is ' + str(weather['temperature']) + '°C'} in {city}. " if weather else ""
    chips = ([MOODS[m][1]] if m else []) + [chip, "My usual", "Kuch teekha chahiye 300 ke andar"]
    return {"meal": meal, "weather": weather, "line": line, "chips": chips}
