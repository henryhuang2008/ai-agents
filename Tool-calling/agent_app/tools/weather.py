"""Typed LangChain tools backed by the shared weather service."""

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

from agent_app.services.weather import WeatherService, WeatherServiceError


class FindLocationInput(BaseModel):
    name: str = Field(
        description="City or place name to search for.", min_length=1, max_length=100
    )
    country_hint: str | None = Field(
        default=None,
        description="Optional ISO 3166-1 alpha-2 country code, such as CN or US.",
        min_length=2,
        max_length=2,
    )


class GetForecastInput(BaseModel):
    latitude: float = Field(description="Latitude returned by find_location.", ge=-90, le=90)
    longitude: float = Field(
        description="Longitude returned by find_location.", ge=-180, le=180
    )
    timezone: str = Field(description="IANA timezone returned by find_location.")
    start_date: str = Field(
        description="Start date as YYYY-MM-DD, 'today', or 'tomorrow'."
    )
    end_date: str = Field(
        description="End date as YYYY-MM-DD, 'today', or 'tomorrow'."
    )


def create_weather_tools(service: WeatherService) -> list[StructuredTool]:
    def find_location(name: str, country_hint: str | None = None) -> dict[str, object]:
        """Find matching locations and return coordinates, timezone, and local date."""
        try:
            locations = service.find_location(name, country_hint)
        except WeatherServiceError as exc:
            return {"error": str(exc)}
        if not locations:
            return {"locations": [], "message": "No matching locations were found."}
        return {"locations": [location.as_dict() for location in locations]}

    def get_forecast(
        latitude: float,
        longitude: float,
        timezone: str,
        start_date: str,
        end_date: str,
    ) -> dict[str, object]:
        """Get a daily forecast for coordinates and dates returned or selected for a location."""
        try:
            return service.get_forecast(
                latitude, longitude, timezone, start_date, end_date
            )
        except WeatherServiceError as exc:
            return {"error": str(exc)}

    return [
        StructuredTool.from_function(
            func=find_location,
            name="find_location",
            description=(
                "Search for a city and return up to five plausible matches, including "
                "coordinates, country, timezone, and that location's current local date. "
                "If multiple places match, ask the user which one they mean."
            ),
            args_schema=FindLocationInput,
        ),
        StructuredTool.from_function(
            func=get_forecast,
            name="get_forecast",
            description=(
                "Get Open-Meteo daily weather for a selected location. Use coordinates "
                "and timezone from find_location. Dates may be ISO dates, 'today', or "
                "'tomorrow'; resolve other relative dates from the location's local_date. "
                "The supported range is 92 days in the past through 16 days ahead, with "
                "at most 16 dates per request."
            ),
            args_schema=GetForecastInput,
        ),
    ]
