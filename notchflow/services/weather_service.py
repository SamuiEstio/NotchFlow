"""Lightweight Open-Meteo weather service with IP-based city detection and offline fallback."""

from __future__ import annotations

import json
import threading
import urllib.parse
import urllib.request
from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer, Signal

_WMO_CODES = {
    0: "Clear",
    1: "Mostly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    80: "Showers",
    81: "Rain showers",
    95: "Thunderstorm",
}


@dataclass
class WeatherInfo:
    available: bool = False
    city: str = "Local"
    temp: float = 0.0
    high: float = 0.0
    low: float = 0.0
    condition: str = "Offline"
    unit: str = "C"

    def formatted_temp(self) -> str:
        if not self.available:
            return "--°"
        return f"{round(self.temp)}°{self.unit}"

    def formatted_range(self) -> str:
        if not self.available:
            return "H: --°  L: --°"
        return f"H: {round(self.high)}°  L: {round(self.low)}°"


def _fetch_json(url: str, timeout: float = 4.5) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "NotchFlow/1.2"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class WeatherService(QObject):
    weather_updated = Signal(object)  # WeatherInfo

    def __init__(self, city: str = "", unit: str = "C", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._city_query = city.strip()
        self._unit = "F" if unit == "F" else "C"
        self._latest = WeatherInfo(unit=self._unit)
        self._fetching = False

        self._timer = QTimer(self)
        self._timer.setInterval(20 * 60 * 1000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        QTimer.singleShot(500, self.refresh)

    @property
    def latest(self) -> WeatherInfo:
        return self._latest

    def set_preferences(self, city: str, unit: str) -> None:
        new_city = city.strip()
        new_unit = "F" if unit == "F" else "C"
        if new_city != self._city_query or new_unit != self._unit:
            self._city_query = new_city
            self._unit = new_unit
            self.refresh()

    def refresh(self) -> None:
        if self._fetching:
            return
        self._fetching = True
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self) -> None:
        try:
            lat = lon = None
            city_name = self._city_query or "Local"

            if self._city_query:
                q = urllib.parse.quote(self._city_query)
                geo = _fetch_json(
                    f"https://geocoding-api.open-meteo.com/v1/search?name={q}&count=1&format=json"
                )
                results = geo.get("results") or []
                if results:
                    lat = results[0].get("latitude")
                    lon = results[0].get("longitude")
                    city_name = results[0].get("name") or self._city_query
            else:
                ip_geo = _fetch_json("http://ip-api.com/json/?fields=status,city,lat,lon")
                if ip_geo.get("status") == "success":
                    lat = ip_geo.get("lat")
                    lon = ip_geo.get("lon")
                    city_name = ip_geo.get("city") or "Local"

            if lat is None or lon is None:
                return

            unit_param = "fahrenheit" if self._unit == "F" else "celsius"
            url = (
                f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                f"&current=temperature_2m,weather_code&daily=temperature_2m_max,temperature_2m_min"
                f"&temperature_unit={unit_param}&timezone=auto&forecast_days=1"
            )
            data = _fetch_json(url)
            cur = data.get("current") or {}
            daily = data.get("daily") or {}
            temp = float(cur.get("temperature_2m", 0.0))
            code = int(cur.get("weather_code", 0))
            highs = daily.get("temperature_2m_max") or [temp]
            lows = daily.get("temperature_2m_min") or [temp]

            info = WeatherInfo(
                available=True,
                city=str(city_name),
                temp=temp,
                high=float(highs[0]),
                low=float(lows[0]),
                condition=_WMO_CODES.get(code, "Clear"),
                unit=self._unit,
            )
            self._latest = info
            self.weather_updated.emit(info)
        except Exception:
            pass
        finally:
            self._fetching = False
