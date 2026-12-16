"""Open-Meteo weather lookups and domain-data validation."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
from typing import Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from agent_app.config import Settings
from agent_app.clients.http import ApiRequestError, JsonApiClient


class WeatherServiceError(ValueError):
    """A user input or provider-data problem that can be explained to the agent."""


@dataclass(frozen=True)
class LocationCandidate:
    name: str
    country: str
    latitude: float
    longitude: float
    timezone: str
    local_date: str

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "country": self.country,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "timezone": self.timezone,
            "local_date": self.local_date,
        }


@dataclass(frozen=True)
class ForecastDay:
    date: str
    temperature_min: float | None
    temperature_max: float | None
    precipitation_probability_max: int | None
    weather_code: int | None
    description: str | None

    def as_dict(self) -> dict[str, object]:
        return {
            "date": self.date,
            "temperature_min": self.temperature_min,
            "temperature_max": self.temperature_max,
            "temperature_unit": "°C",
            "precipitation_probability_max": self.precipitation_probability_max,
            "precipitation_probability_unit": "%",
            "weather_code": self.weather_code,
            "description": self.description,
        }


_WEATHER_DESCRIPTIONS = {
    0: "clear sky",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "fog",
    48: "depositing rime fog",
    51: "light drizzle",
    53: "moderate drizzle",
    55: "dense drizzle",
    56: "light freezing drizzle",
    57: "dense freezing drizzle",
    61: "slight rain",
    63: "moderate rain",
    65: "heavy rain",
    66: "light freezing rain",
    67: "heavy freezing rain",
    71: "slight snowfall",
    73: "moderate snowfall",
    75: "heavy snowfall",
    77: "snow grains",
    80: "slight rain showers",
    81: "moderate rain showers",
    82: "violent rain showers",
    85: "slight snow showers",
    86: "heavy snow showers",
    95: "thunderstorm",
    96: "thunderstorm with slight hail",
    99: "thunderstorm with heavy hail",
}


class WeatherService:
    def __init__(self, client: JsonApiClient, settings: Settings):
        self._client = client
        self._settings = settings

    def find_location(
        self, name: str, country_hint: str | None = None
    ) -> list[LocationCandidate]:
        if not isinstance(name, str):
            raise WeatherServiceError("Enter a valid location name.")
        clean_name = name.strip()
        if not clean_name or len(clean_name) > 100:
            raise WeatherServiceError("Enter a location name of 1 to 100 characters.")

        params: dict[str, object] = {
            "name": clean_name,
            "count": 5,
            "language": "en",
            "format": "json",
        }
        if country_hint is not None:
            if not isinstance(country_hint, str):
                raise WeatherServiceError(
                    "The country hint must be a two-letter country code."
                )
            country_code = country_hint.strip().upper()
            if len(country_code) != 2 or not country_code.isalpha():
                raise WeatherServiceError(
                    "The country hint must be a two-letter country code."
                )
            params["countryCode"] = country_code

        try:
            payload = self._client.get_json(self._settings.geocoding_url, params)
        except ApiRequestError as exc:
            raise WeatherServiceError(str(exc)) from exc

        raw_results = payload.get("results", [])
        if raw_results is None:
            return []
        if not isinstance(raw_results, list):
            raise WeatherServiceError(
                "The location provider returned an invalid results field."
            )

        candidates = []
        for result in raw_results[:5]:
            if not isinstance(result, dict):
                raise WeatherServiceError(
                    "The location provider returned an invalid location."
                )
            candidates.append(self._normalize_location(result))
        return candidates

    def get_forecast(
        self,
        latitude: float,
        longitude: float,
        timezone: str,
        start_date: str,
        end_date: str,
    ) -> dict[str, object]:
        self._validate_coordinates(latitude, longitude)
        tz = self._timezone(timezone)
        today = datetime.now(tz).date()
        start = self._resolve_date(start_date, today)
        end = self._resolve_date(end_date, today)
        if end < start:
            raise WeatherServiceError("The end date must not be before the start date.")
        if (end - start).days >= 16:
            raise WeatherServiceError("A forecast request can cover at most 16 days.")
        if start < today - timedelta(days=92) or end > today + timedelta(days=16):
            raise WeatherServiceError(
                "Supported dates are from 92 days ago through 16 days ahead "
                "in the selected location's timezone."
            )

        params = {
            "latitude": latitude,
            "longitude": longitude,
            "daily": (
                "temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max,weather_code"
            ),
            "temperature_unit": "celsius",
            "timezone": timezone,
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        try:
            payload = self._client.get_json(self._settings.forecast_url, params)
        except ApiRequestError as exc:
            raise WeatherServiceError(str(exc)) from exc

        days = self._normalize_forecast(payload, start, end)
        return {
            "timezone": timezone,
            "date_range": {"start": start.isoformat(), "end": end.isoformat()},
            "days": [day.as_dict() for day in days],
        }

    @staticmethod
    def _normalize_location(result: Mapping[str, object]) -> LocationCandidate:
        name = result.get("name")
        country = result.get("country")
        timezone = result.get("timezone")
        latitude = result.get("latitude")
        longitude = result.get("longitude")
        if (
            not isinstance(name, str)
            or not isinstance(country, str)
            or not isinstance(timezone, str)
            or not isinstance(latitude, (int, float))
            or isinstance(latitude, bool)
            or not isinstance(longitude, (int, float))
            or isinstance(longitude, bool)
        ):
            raise WeatherServiceError(
                "The location provider returned incomplete location data."
            )
        WeatherService._validate_coordinates(latitude, longitude)
        tz = WeatherService._timezone(timezone)
        return LocationCandidate(
            name=name,
            country=country,
            latitude=float(latitude),
            longitude=float(longitude),
            timezone=timezone,
            local_date=datetime.now(tz).date().isoformat(),
        )

    @staticmethod
    def _validate_coordinates(latitude: float, longitude: float) -> None:
        if (
            isinstance(latitude, bool)
            or not isinstance(latitude, (int, float))
            or not math.isfinite(latitude)
            or not -90 <= latitude <= 90
        ):
            raise WeatherServiceError("Latitude must be between -90 and 90.")
        if (
            isinstance(longitude, bool)
            or not isinstance(longitude, (int, float))
            or not math.isfinite(longitude)
            or not -180 <= longitude <= 180
        ):
            raise WeatherServiceError("Longitude must be between -180 and 180.")

    @staticmethod
    def _timezone(name: str) -> ZoneInfo:
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, TypeError) as exc:
            raise WeatherServiceError("Select a valid IANA timezone.") from exc

    @staticmethod
    def _resolve_date(value: str, today: date) -> date:
        if not isinstance(value, str):
            raise WeatherServiceError(
                "Use an ISO date (YYYY-MM-DD), 'today', or 'tomorrow'."
            )
        normalized = value.strip().lower()
        if normalized == "today":
            return today
        if normalized == "tomorrow":
            return today + timedelta(days=1)
        try:
            return date.fromisoformat(value.strip())
        except (TypeError, ValueError) as exc:
            raise WeatherServiceError(
                "Use an ISO date (YYYY-MM-DD), 'today', or 'tomorrow'."
            ) from exc

    @staticmethod
    def _normalize_forecast(
        payload: Mapping[str, object], start: date, end: date
    ) -> list[ForecastDay]:
        daily = payload.get("daily")
        units = payload.get("daily_units")
        if not isinstance(daily, dict) or not isinstance(units, dict):
            raise WeatherServiceError(
                "The forecast provider returned incomplete daily data."
            )
        arrays = {
            "time": daily.get("time"),
            "temperature_2m_min": daily.get("temperature_2m_min"),
            "temperature_2m_max": daily.get("temperature_2m_max"),
            "precipitation_probability_max": daily.get(
                "precipitation_probability_max"
            ),
            "weather_code": daily.get("weather_code"),
        }
        if any(not isinstance(values, list) for values in arrays.values()):
            raise WeatherServiceError(
                "The forecast provider returned incomplete daily values."
            )
        if (
            units.get("temperature_2m_min") != "°C"
            or units.get("temperature_2m_max") != "°C"
            or units.get("precipitation_probability_max") != "%"
        ):
            raise WeatherServiceError(
                "The forecast provider returned unexpected measurement units."
            )

        lengths = {len(values) for values in arrays.values() if isinstance(values, list)}
        if len(lengths) != 1:
            raise WeatherServiceError(
                "The forecast provider returned mismatched daily values."
            )

        days = []
        for values in zip(*arrays.values()):
            raw_date, raw_min, raw_max, raw_probability, raw_code = values
            if not isinstance(raw_date, str):
                raise WeatherServiceError(
                    "The forecast provider returned an invalid date."
                )
            try:
                parsed_date = date.fromisoformat(raw_date)
            except ValueError as exc:
                raise WeatherServiceError(
                    "The forecast provider returned an invalid date."
                ) from exc
            if not start <= parsed_date <= end:
                raise WeatherServiceError(
                    "The forecast provider returned dates outside the requested range."
                )

            temperature_min = WeatherService._optional_number(raw_min)
            temperature_max = WeatherService._optional_number(raw_max)
            probability = WeatherService._optional_int(raw_probability, 0, 100)
            code = WeatherService._optional_int(raw_code, 0, 99)
            days.append(
                ForecastDay(
                    date=raw_date,
                    temperature_min=temperature_min,
                    temperature_max=temperature_max,
                    precipitation_probability_max=probability,
                    weather_code=code,
                    description=_WEATHER_DESCRIPTIONS.get(code)
                    if code is not None
                    else None,
                )
            )
        expected_dates = [
            (start + timedelta(days=offset)).isoformat()
            for offset in range((end - start).days + 1)
        ]
        if [day.date for day in days] != expected_dates:
            raise WeatherServiceError(
                "The forecast provider returned incomplete daily data."
            )
        return days

    @staticmethod
    def _optional_number(value: object) -> float | None:
        if value is None:
            return None
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            raise WeatherServiceError(
                "The forecast provider returned an invalid temperature."
            )
        return float(value)

    @staticmethod
    def _optional_int(value: object, minimum: int, maximum: int) -> int | None:
        if value is None:
            return None
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or not minimum <= value <= maximum
        ):
            raise WeatherServiceError(
                "The forecast provider returned an invalid daily value."
            )
        return value
