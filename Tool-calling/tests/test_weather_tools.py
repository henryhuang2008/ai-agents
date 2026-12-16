from datetime import datetime, timezone

import pytest

import agent_app.services.weather as weather_service_module
from agent_app.config import Settings
from agent_app.clients.http import ApiConnectionError
from agent_app.services.weather import WeatherService, WeatherServiceError
from agent_app.tools.weather import create_weather_tools


class FakeClient:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def get_json(self, endpoint, params):
        self.calls.append((endpoint, params))
        value = self.responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def settings():
    return Settings(deepseek_api_key="test-key")


def test_preserves_ambiguous_locations_and_country_hint():
    client = FakeClient(
        {
            "results": [
                {
                    "name": "Shanghai",
                    "country": "China",
                    "latitude": 31.2,
                    "longitude": 121.4,
                    "timezone": "Asia/Shanghai",
                },
                {
                    "name": "Shanghai",
                    "country": "United States",
                    "latitude": 34.8,
                    "longitude": -87.1,
                    "timezone": "America/Chicago",
                },
            ]
        }
    )
    service = WeatherService(client, settings())

    results = service.find_location(" Shanghai ", "cn")

    assert [item.country for item in results] == ["China", "United States"]
    assert all(item.local_date for item in results)
    assert client.calls[0][1]["countryCode"] == "CN"
    assert client.calls[0][1]["count"] == 5


def test_empty_location_response_is_reported_without_selecting_a_place():
    service = WeatherService(FakeClient({"results": []}), settings())

    assert service.find_location("Atlantis") == []


def test_expected_service_failure_becomes_a_clear_tool_result():
    service = WeatherService(
        FakeClient(ApiConnectionError("Could not connect to the weather provider.")),
        settings(),
    )
    location_tool, forecast_tool = create_weather_tools(service)

    result = location_tool.invoke({"name": "Shanghai"})

    assert result == {"error": "Could not connect to the weather provider."}
    assert location_tool.name == "find_location"
    assert forecast_tool.name == "get_forecast"


def test_both_tools_use_the_same_shared_client():
    today = datetime.now(timezone.utc).date().isoformat()
    client = FakeClient(
        {
            "results": [
                {
                    "name": "Shanghai",
                    "country": "China",
                    "latitude": 31.2,
                    "longitude": 121.4,
                    "timezone": "UTC",
                }
            ]
        },
        {
            "daily_units": {
                "temperature_2m_min": "°C",
                "temperature_2m_max": "°C",
                "precipitation_probability_max": "%",
            },
            "daily": {
                "time": [today],
                "temperature_2m_min": [1],
                "temperature_2m_max": [4],
                "precipitation_probability_max": [0],
                "weather_code": [0],
            },
        },
    )
    location_tool, forecast_tool = create_weather_tools(
        WeatherService(client, settings())
    )

    location = location_tool.invoke({"name": "Shanghai"})["locations"][0]
    forecast = forecast_tool.invoke(
        {
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "timezone": location["timezone"],
            "start_date": "today",
            "end_date": "today",
        }
    )

    assert len(client.calls) == 2
    assert forecast["days"][0]["date"] == today


def test_resolves_relative_dates_in_selected_location_timezone(monkeypatch):
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            instant = datetime(2026, 1, 1, 23, 30, tzinfo=timezone.utc)
            return instant.astimezone(tz) if tz is not None else instant

    monkeypatch.setattr(weather_service_module, "datetime", FixedDateTime)
    client = FakeClient(
        {
            "daily_units": {
                "temperature_2m_min": "°C",
                "temperature_2m_max": "°C",
                "precipitation_probability_max": "%",
            },
            "daily": {
                "time": ["2026-01-02", "2026-01-03"],
                "temperature_2m_min": [-1.0, None],
                "temperature_2m_max": [4.5, None],
                "precipitation_probability_max": [50, None],
                "weather_code": [61, None],
            },
        }
    )
    service = WeatherService(client, settings())

    result = service.get_forecast(
        31.2, 121.4, "Asia/Shanghai", "today", "tomorrow"
    )

    params = client.calls[0][1]
    assert params["start_date"] == "2026-01-02"
    assert params["end_date"] == "2026-01-03"
    assert params["temperature_unit"] == "celsius"
    assert params["timezone"] == "Asia/Shanghai"
    assert result["days"][0]["description"] == "slight rain"
    assert result["days"][1]["temperature_max"] is None
    assert result["days"][1]["precipitation_probability_max"] is None


def test_rejects_invalid_coordinates_before_request():
    client = FakeClient()
    service = WeatherService(client, settings())

    with pytest.raises(WeatherServiceError, match="Latitude"):
        service.get_forecast(91, 0, "UTC", "today", "today")

    assert client.calls == []


def test_rejects_incomplete_provider_daily_data():
    requested_date = datetime.now(timezone.utc).date().isoformat()
    client = FakeClient({"daily": {"time": [requested_date]}})
    service = WeatherService(client, settings())

    with pytest.raises(WeatherServiceError, match="incomplete daily data"):
        service.get_forecast(0, 0, "UTC", requested_date, requested_date)


def test_rejects_unsupported_dates():
    client = FakeClient()
    service = WeatherService(client, settings())

    with pytest.raises(WeatherServiceError, match="Supported dates"):
        service.get_forecast(0, 0, "UTC", "2000-01-01", "2000-01-01")

    assert client.calls == []
