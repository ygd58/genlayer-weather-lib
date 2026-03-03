# { "Depends": "py-genlayer:test" }
# WeatherAggregator.py - GenLayer Intelligent Contract
# Weighted multi-source weather aggregator with anomaly detection,
# configurable threshold alerts, and rolling snapshot history.
#
# Uses real GenLayer API:
#   gl.nondet.web.get_webpage()   — fetch URLs inside validator sandbox
#   gl.eq_principle.strict_eq()   — deterministic multi-validator consensus

import json
from genlayer import *


class WeatherAggregator(gl.Contract):
    """
    Advanced weather aggregator contract:
    - Weighted consensus per source (configurable 0-100 reliability scores)
    - Automatic anomaly detection (2-sigma outlier removal before merging)
    - Configurable cold / heat / wind threshold alerts
    - Rolling snapshot history (up to max_history snapshots per city)
    """

    owner: str
    snapshots: TreeMap[str, str]        # "city:N" -> JSON snapshot
    snapshot_counts: TreeMap[str, str]  # city -> count (stored as string)
    thresholds: TreeMap[str, str]       # city -> JSON threshold config
    source_weights: TreeMap[str, str]   # source_name -> weight (0-100)
    max_history: u256

    def __init__(self, max_history: u256 = u256(24)) -> None:
        self.owner = gl.message.sender_address
        self.snapshots = TreeMap()
        self.snapshot_counts = TreeMap()
        self.thresholds = TreeMap()
        self.source_weights = TreeMap()
        self.max_history = max_history
        # Default source reliability weights
        self.source_weights["openweathermap"] = "90"
        self.source_weights["weatherapi"] = "85"
        self.source_weights["open-meteo"] = "80"

    # ------------------------------------------------------------------ #
    # Configuration  (owner only)                                         #
    # ------------------------------------------------------------------ #

    @gl.public.write
    def set_source_weight(self, source: str, weight: u256) -> None:
        """Set reliability weight for a data source (0-100)."""
        assert gl.message.sender_address == self.owner, "Only owner"
        assert weight <= u256(100), "Weight must be 0-100"
        self.source_weights[source] = str(int(weight))

    @gl.public.write
    def set_threshold(
        self, city: str, min_temp_c: str, max_temp_c: str, max_wind_mps: str
    ) -> None:
        """
        Configure alert thresholds for a city.
        Pass empty string or "null" to disable a specific threshold.

        Example:
            set_threshold("London", "0", "35", "15")
            set_threshold("Dubai", "15", "50", "null")
        """
        assert gl.message.sender_address == self.owner, "Only owner"
        self.thresholds[city] = json.dumps(
            {"max_temp_c": max_temp_c, "max_wind_mps": max_wind_mps, "min_temp_c": min_temp_c},
            sort_keys=True,
        )

    # ------------------------------------------------------------------ #
    # Main aggregation                                                    #
    # ------------------------------------------------------------------ #

    @gl.public.write
    def aggregate(self, city: str, api_key_url: str) -> None:
        """
        Fetch weather from all sources, apply weighted consensus,
        run anomaly detection, check thresholds, and store snapshot.

        Parameters
        ----------
        city        : City name e.g. "London", "Istanbul"
        api_key_url : HTTPS endpoint returning {"owm_key":"...","wapi_key":"..."}
                      Never stored on-chain.
        """
        weights_snap = {
            k: self.source_weights.get(k, "80")
            for k in ["open-meteo", "openweathermap", "weatherapi"]
        }
        threshold_cfg = self.thresholds.get(city, "")

        result = gl.eq_principle.strict_eq(
            lambda: _run_aggregation(city, api_key_url, weights_snap, threshold_cfg)
        )

        count = int(self.snapshot_counts.get(city, "0"))
        max_h = int(self.max_history)
        old_key = f"{city}:{count - max_h}"
        if count >= max_h and old_key in self.snapshots:
            del self.snapshots[old_key]

        self.snapshots[f"{city}:{count}"] = result
        self.snapshot_counts[city] = str(count + 1)

    # ------------------------------------------------------------------ #
    # Views  (free reads, no consensus needed)                            #
    # ------------------------------------------------------------------ #

    @gl.public.view
    def get_latest(self, city: str) -> str:
        """Return the most recent aggregated snapshot for city."""
        count = int(self.snapshot_counts.get(city, "0"))
        if count == 0:
            return "{}"
        return self.snapshots.get(f"{city}:{count - 1}", "{}")

    @gl.public.view
    def get_history(self, city: str) -> str:
        """Return JSON array of all stored snapshots for city."""
        count = int(self.snapshot_counts.get(city, "0"))
        max_h = int(self.max_history)
        start = max(0, count - max_h)
        items = [
            json.loads(self.snapshots[f"{city}:{i}"])
            for i in range(start, count)
            if f"{city}:{i}" in self.snapshots
        ]
        return json.dumps(items, sort_keys=True)

    @gl.public.view
    def get_owner(self) -> str:
        return self.owner


# ======================================================================
# Non-deterministic helpers  (run inside gl.eq_principle.strict_eq)
# ======================================================================

def _run_aggregation(
    city: str, api_key_url: str, weights: dict, threshold_cfg: str
) -> str:
    """
    Full aggregation pipeline:
      1. Resolve API keys from secrets endpoint
      2. Fetch from all sources
      3. Remove anomalies (2-sigma filter)
      4. Weighted consensus merge
      5. Check thresholds and emit alerts
      6. Return canonical JSON (sort_keys=True for strict_eq)
    """
    keys = {}
    if api_key_url:
        try:
            keys = json.loads(gl.nondet.web.get_webpage(api_key_url, mode="text"))
        except Exception:
            pass

    sources = _fetch_all(city, keys)
    sources = _remove_anomalies(sources)

    if not sources:
        raise Exception(f"No valid weather sources for: {city}")

    consensus = _weighted_merge(sources, weights)
    alerts = _check_thresholds(consensus, threshold_cfg)

    result = {
        "alerts": sorted(alerts),
        "city": city,
        "consensus": consensus,
        "sources_used": sorted(s["source"] for s in sources),
    }
    return json.dumps(result, sort_keys=True)


def _fetch_all(city: str, keys: dict) -> list:
    """Fetch from all three providers. Silently skips failed sources."""
    sources = []

    # --- OpenWeatherMap ---
    owm_key = keys.get("owm_key", "")
    if owm_key:
        try:
            url = (
                f"https://api.openweathermap.org/data/2.5/weather"
                f"?q={city}&appid={owm_key}&units=metric"
            )
            d = json.loads(gl.nondet.web.get_webpage(url, mode="text"))
            sources.append({
                "source":      "openweathermap",
                "temp_c":      round(float(d["main"]["temp"]), 1),
                "feels_like":  round(float(d["main"]["feels_like"]), 1),
                "humidity":    int(d["main"]["humidity"]),
                "wind_mps":    round(float(d["wind"]["speed"]), 1),
                "description": d["weather"][0]["description"].lower().strip(),
            })
        except Exception:
            pass

    # --- WeatherAPI.com ---
    wapi_key = keys.get("wapi_key", "")
    if wapi_key:
        try:
            url = f"https://api.weatherapi.com/v1/current.json?key={wapi_key}&q={city}&aqi=no"
            d = json.loads(gl.nondet.web.get_webpage(url, mode="text"))
            c = d["current"]
            sources.append({
                "source":      "weatherapi",
                "temp_c":      round(float(c["temp_c"]), 1),
                "feels_like":  round(float(c["feelslike_c"]), 1),
                "humidity":    int(c["humidity"]),
                "wind_mps":    round(float(c["wind_kph"]) / 3.6, 1),
                "description": c["condition"]["text"].lower().strip(),
            })
        except Exception:
            pass

    # --- Open-Meteo (free, no key required) ---
    try:
        geo = json.loads(gl.nondet.web.get_webpage(
            f"https://geocoding-api.open-meteo.com/v1/search"
            f"?name={city}&count=1&language=en&format=json",
            mode="text",
        ))
        loc = geo["results"][0]
        wx = json.loads(gl.nondet.web.get_webpage(
            f"https://api.open-meteo.com/v1/forecast"
            f"?latitude={loc['latitude']}&longitude={loc['longitude']}"
            f"&current=temperature_2m,relative_humidity_2m,"
            f"apparent_temperature,wind_speed_10m,weather_code"
            f"&wind_speed_unit=ms",
            mode="text",
        ))
        cur = wx["current"]
        wmo = {
            0: "clear sky", 1: "mainly clear", 2: "partly cloudy", 3: "overcast",
            45: "fog", 48: "rime fog", 51: "light drizzle", 53: "moderate drizzle",
            55: "dense drizzle", 61: "slight rain", 63: "moderate rain", 65: "heavy rain",
            71: "slight snow", 73: "moderate snow", 75: "heavy snow",
            80: "rain showers", 81: "moderate rain showers", 82: "violent rain showers",
            95: "thunderstorm", 96: "thunderstorm with hail",
        }
        sources.append({
            "source":      "open-meteo",
            "temp_c":      round(float(cur["temperature_2m"]), 1),
            "feels_like":  round(float(cur["apparent_temperature"]), 1),
            "humidity":    int(cur["relative_humidity_2m"]),
            "wind_mps":    round(float(cur["wind_speed_10m"]), 1),
            "description": wmo.get(int(cur["weather_code"]), f"code {cur['weather_code']}"),
        })
    except Exception:
        pass

    return sources


def _remove_anomalies(sources: list) -> list:
    """
    Discard readings that deviate more than 2 standard deviations
    from the mean temperature. Requires at least 3 sources to apply.
    """
    if len(sources) < 3:
        return sources
    temps = [s["temp_c"] for s in sources]
    mean = sum(temps) / len(temps)
    std = (sum((t - mean) ** 2 for t in temps) / len(temps)) ** 0.5
    if std < 0.001:
        return sources
    return [s for s in sources if abs(s["temp_c"] - mean) <= 2 * std]


def _weighted_merge(sources: list, weights: dict) -> dict:
    """Merge N sources using per-source reliability weights."""
    total_w = sum(int(weights.get(s["source"], "80")) for s in sources)
    if total_w == 0:
        total_w = len(sources) * 80

    def wavg(key):
        return round(
            sum(s[key] * int(weights.get(s["source"], "80")) for s in sources) / total_w,
            1,
        )

    from collections import Counter
    desc = Counter(s["description"] for s in sources).most_common(1)[0][0]

    return {
        "description":  desc,
        "feels_like_c": wavg("feels_like"),
        "humidity_pct": round(
            sum(s["humidity"] * int(weights.get(s["source"], "80")) for s in sources) / total_w
        ),
        "temp_c":       wavg("temp_c"),
        "wind_mps":     wavg("wind_mps"),
    }


def _check_thresholds(consensus: dict, threshold_json: str) -> list:
    """Return list of alert strings for any breached thresholds."""
    if not threshold_json:
        return []
    try:
        cfg = json.loads(threshold_json)
    except Exception:
        return []

    alerts = []
    t = consensus["temp_c"]
    w = consensus["wind_mps"]
    mn = cfg.get("min_temp_c", "")
    mx = cfg.get("max_temp_c", "")
    mw = cfg.get("max_wind_mps", "")

    if mn and mn not in ("", "null") and t < float(mn):
        alerts.append(f"COLD_ALERT: {t}C below minimum {mn}C")
    if mx and mx not in ("", "null") and t > float(mx):
        alerts.append(f"HEAT_ALERT: {t}C above maximum {mx}C")
    if mw and mw not in ("", "null") and w > float(mw):
        alerts.append(f"WIND_ALERT: {w}m/s above maximum {mw}m/s")

    return alerts
```

---
