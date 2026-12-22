import os
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = Path(os.environ.get("APP_DATABASE_PATH", ROOT / "support_review.db"))
DEEPSEEK_ENDPOINT = os.environ.get("DEEPSEEK_ENDPOINT", "https://api.deepseek.com/chat/completions")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")


def deepseek_key() -> str | None:
    key = os.environ.get("DEEPSEEK_API_KEY")
    if key:
        return key
    try:
        import streamlit as st

        return st.secrets.get("DEEPSEEK_API_KEY")
    except (FileNotFoundError, KeyError):
        return None
