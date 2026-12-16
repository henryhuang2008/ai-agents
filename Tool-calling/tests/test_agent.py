from unittest.mock import Mock

from agent_app.agent import build_agent
from agent_app.config import Settings
from agent_app.services.weather import WeatherService


def test_build_agent_registers_tools_without_network_access():
    settings = Settings(deepseek_api_key="test-key")
    service = WeatherService(client=Mock(), settings=settings)

    agent = build_agent(settings, service)

    assert {"model", "tools"}.issubset(agent.get_graph().nodes)
