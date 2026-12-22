from pathlib import Path

import pytest


streamlit = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest
from app import config
from app.repository import connect, ticket


def test_app_opens_offline(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DATABASE_PATH", str(tmp_path / "app.db"))
    monkeypatch.setattr(config, "DATABASE_PATH", tmp_path / "app.db")
    entry = Path(__file__).resolve().parent.parent / "streamlit_app.py"
    app = AppTest.from_file(str(entry), default_timeout=15).run()
    assert not app.exception
    app.switch_page("app/pages/review.py").run()
    assert not app.exception
    app.button[0].click().run()
    assert not app.exception
    app.text_input[0].set_value("Test reviewer")
    app.button[1].click().run()
    assert not app.exception
    with connect(tmp_path / "app.db") as conn:
        assert ticket(conn, "T-1004")["status"] == "ready_to_send"
    app.switch_page("app/pages/audit.py").run()
    assert not app.exception


def test_deepseek_mode_without_key_shows_error(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(config, "DATABASE_PATH", tmp_path / "app.db")
    entry = Path(__file__).resolve().parent.parent / "streamlit_app.py"
    app = AppTest.from_file(str(entry), default_timeout=15).run()
    app.switch_page("app/pages/review.py").run()
    app.radio[0].set_value("DeepSeek").run()
    app.button[0].click().run()
    assert not app.exception
    assert any("DEEPSEEK_API_KEY" in error.value for error in app.error)
