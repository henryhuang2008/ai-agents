"""DeepSeek agent construction."""

from langchain.agents import create_agent
from langchain_deepseek import ChatDeepSeek

from agent_app.config import Settings
from agent_app.services.weather import WeatherService
from agent_app.tools.weather import create_weather_tools

SYSTEM_PROMPT = """\
You are a careful weather assistant. Use the weather tools for all current or
forecast weather facts; never guess or invent weather data. Find the location
first and use its returned timezone and local_date to resolve relative dates.
If multiple locations match, ask the user to clarify rather than choosing one.
If the user asks for an unsupported date, explain the supported range. If a
tool returns an error or unavailable values, explain that limitation honestly.
Include forecast dates, units, and precipitation probability when available.
Attribute forecast information to Open-Meteo. Never expose API keys or internal
tool arguments.
"""


def build_agent(settings: Settings, service: WeatherService):
    model = ChatDeepSeek(
        model=settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        temperature=0,
        timeout=(
            settings.http_connect_timeout_seconds,
            settings.http_read_timeout_seconds,
        ),
        max_retries=settings.deepseek_max_retries,
        streaming=True,
    )
    return create_agent(
        model=model,
        tools=create_weather_tools(service),
        system_prompt=SYSTEM_PROMPT,
    )
