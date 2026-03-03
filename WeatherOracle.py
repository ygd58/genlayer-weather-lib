# { "Depends": "py-genlayer:test" }
# WeatherOracle.py - GenLayer Intelligent Contract
# Uses real GenLayer API: gl.nondet.web.get_webpage + gl.eq_principle.strict_eq

import json
from genlayer import *


class WeatherOracle(gl.Contract):
    owner: str
    weather_cache: TreeMap[str, str]
    request_count: u256

    def __init__(self) -> None:
        self.owner = gl.message.sender_address
        self.weather_cache = TreeMap()
        self.request_count = u256(0)

    @gl.public.write
    def fetch_weather(self, city: str, api_key_url: str) -> None:
        result = gl.eq_principle.strict_eq(
            lambda: _build_consensus(city, api_key_url)
        )
        self.weather_cache[city] = result
        self.request_count = u256(int(self.request_count) + 1)

    @gl.public.write
    def clear_cache(self, city: str) -> None:
        assert gl.message.sender_address == self.owner, "Only owner"
        if city in self.weather_cache:
            del self.weather_cache[city]

    @gl.public.view
    def get_weather(self, city: str) -> str:
        return self.weather_cache.get(city, "{}")

    @gl.public.view
    def get_request_count(self) -> u256:
        return self.request_count


def _build_consensus(city: str, api_key_url: str) -> str:
    keys = {}
    if api_key_url:
        try:
            keys = json.loads(gl.nondet.web.get_webpage(api_key_url, mode="text"))
        except Exception:
            pass

    sources = []
    owm_key = keys.get("owm_key", "")
    if owm_key:
        try:
            url = f"https://api.openweathermap.org/data/2.5/weather?q={city}&appid={owm_key}&units=metric"
            d = json.loads(gl.nondet.web.get_webpage(url, mode="text"))
            sources.append({
                "source": "openweathermap",
                "city": d["name"], "country": d["sys"]["country"],
                "temp_c": round(float(d["main"]["temp"]), 1),
                "feels_like": round(float(d["main"]["feels_like"]), 1),
                "humidity": int(d["main"]["humidity"]),
                "wind_mps": round(float(d["wind"]["speed"]), 1),
                "description": d["weather"][0]["description"].lower().strip(),
            })
        except Exception:
            pass

    wapi_key = keys.get("wapi_key", "")
    if wapi_key:
        try:
            url = f"https://api.weatherapi.com/v1/current.json?key={wapi_key}&q={city}&aqi=no"
            d = json.loads(gl.nondet.web.get_webpage(url, mode="text"))
            c = d["current"]
            sources.append({
                "source": "weatherapi",
                "city": d["location"]["name"], "country": d["location"]["country"],
                "temp_c": round(float(c["temp_c"]), 1),
                "feels_like": round(float(c["feelslike_c"]), 1),
                "humidity": int(c["humidity"]),
                "wind_mps": round(float(c["wind_kph"]) / 3.6, 1),
                "description": c["condition"]["text"].lower().strip(),
            })
        except Exception:
            pass

    try:
        geo = json.loads(gl.nondet.web.get_webpage(
            f"https://geocoding-api.open-meteo.com/v1/search?name={city}&count=1&language=en&format=json",
            mode="text"
        ))
        loc = geo["results"][0]
        wx = json.loads(gl.nondet.web.get_webpage(
            f"https://api.open-meteo.com/v1/forecast?latitude={loc['latitude']}&longitude={loc['longitude']}"
            f"&current=temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m,weather_code"
            f"&wind_speed_unit=ms",
            mode="text"
        ))
        cur = wx["current"]
        wmo = {0:"clear sky",1:"mainly clear",2:"partly cloudy",3:"overcast",45:"fog",
               51:"light drizzle",61:"slight rain",63:"moderate rain",65:"heavy rain",
               71:"slight snow",80:"rain showers",95:"thunderstorm"}
        sources.append({
            "source": "open-meteo",
            "city": loc["name"], "country": loc.get("country", ""),
            "temp_c": round(float(cur["temperature_2m"]), 1),
            "feels_like": round(float(cur["apparent_temperature"]), 1),
            "humidity": int(cur["relative_humidity_2m"]),
            "wind_mps": round(float(cur["wind_speed_10m"]), 1),
            "description": wmo.get(int(cur["weather_code"]), f"code {cur['weather_code']}"),
        })
    except Exception:
        pass

    if not sources:
        raise Exception(f"All weather sources failed for: {city}")

    n = len(sources)
    from collections import Counter
    desc = Counter(s["description"] for s in sources).most_common(1)[0][0]
    result = {
        "city": sources[0]["city"],
        "consensus_count": n,
        "country": sources[0]["country"],
        "description": desc,
        "feels_like_c": round(sum(s["feels_like"] for s in sources) / n, 1),
        "humidity_pct": round(sum(s["humidity"] for s in sources) / n),
        "sources_used": sorted(s["source"] for s in sources),
        "temp_c": round(sum(s["temp_c"] for s in sources) / n, 1),
        "wind_mps": round(sum(s["wind_mps"] for s in sources) / n, 1),
    }
    return json.dumps(result, sort_keys=True)
