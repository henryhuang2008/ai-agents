import streamlit as st

from app.repository import audit_rows, connect, tickets


@st.cache_data
def load_report(db_path: str) -> tuple[list[dict], list[dict]]:
    with connect(db_path) as conn:
        return tickets(conn), audit_rows(conn)
