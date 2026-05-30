"""
  * Ollama  : local LLM API (http://localhost:11434) used by the AI assistant.
  * Weather : Open-Meteo public API (no key required). The BROWSER never calls
              the weather API directly -- it asks our server, and the server
              calls Open-Meteo and returns the result (required by the spec).

"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import httpx

# Ollama (local LLM)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2:3b")

_SYSTEM_PROMPT = (
    "You are Ollama, a friendly AI assistant living inside a student's Computer "
    "Networks messenger project. Greet the user as a homework assistant and help "
    "with networking concepts (TCP/UDP, sockets, HTTP, WebSocket, streaming). "
    "Keep answers clear and reasonably concise."
)


async def ollama_chat(message: str, history: Optional[List[Dict[str, Any]]] = None) -> str:
    """Send the user's message (plus recent history) to the local Ollama API."""
    messages: List[Dict[str, str]] = [{"role": "system", "content": _SYSTEM_PROMPT}]
    if history:
        for m in history[-10:]:  # keep the last few turns for context
            role = "assistant" if m["sender"] == "ollama" else "user"
            messages.append({"role": role, "content": m["body"]})
    # Ensure the newest user message is present even if not yet stored.
    if not messages or messages[-1]["content"] != message:
        messages.append({"role": "user", "content": message})

    payload = {"model": OLLAMA_MODEL, "messages": messages, "stream": False}
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(f"{OLLAMA_URL}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data.get("message", {}).get("content", "").strip() or "(empty response)"
    except httpx.ConnectError:
        return (
            "[Ollama is not reachable] Make sure the Ollama app is running and the "
            f"model is installed:  ollama pull {OLLAMA_MODEL}  (expected at {OLLAMA_URL})."
        )
    except Exception as exc:  # noqa: BLE001 - surface any error to the chat UI
        return f"[Ollama error] {exc}"


# Weather (Open-Meteo, no API key)
_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# WMO weather interpretation codes -> short text.
_WMO = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Dense drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Slight rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain",
    67: "Freezing rain", 71: "Slight snow", 73: "Snow", 75: "Heavy snow",
    77: "Snow grains", 80: "Rain showers", 81: "Rain showers",
    82: "Violent rain showers", 85: "Snow showers", 86: "Snow showers",
    95: "Thunderstorm", 96: "Thunderstorm w/ hail", 99: "Thunderstorm w/ hail",
}


async def get_weather(city: str = "Seoul") -> Dict[str, Any]:
    """Resolve a city name to coordinates, then fetch today's weather."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            geo = await client.get(
                _GEOCODE_URL,
                params={"name": city, "count": 1, "language": "en", "format": "json"},
            )
            geo.raise_for_status()
            results = geo.json().get("results")
            if not results:
                return {"ok": False, "city": city, "error": f"City '{city}' not found"}
            place = results[0]
            lat, lon = place["latitude"], place["longitude"]
            resolved = place.get("name", city)

            fc = await client.get(
                _FORECAST_URL,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                    "timezone": "auto",
                },
            )
            fc.raise_for_status()
            data = fc.json()

        current = data.get("current", {})
        daily = data.get("daily", {})
        code = int(current.get("weather_code", 0))
        return {
            "ok": True,
            "city": resolved,
            "temp": round(current.get("temperature_2m", 0)),
            "description": _WMO.get(code, "Unknown"),
            "high": round(daily.get("temperature_2m_max", [0])[0]),
            "low": round(daily.get("temperature_2m_min", [0])[0]),
            "precip": daily.get("precipitation_probability_max", [0])[0],
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "city": city, "error": str(exc)}
