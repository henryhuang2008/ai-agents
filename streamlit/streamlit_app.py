import streamlit as st

from app.config import DATABASE_PATH, ROOT
from app.repository import connect, initialize


st.set_page_config(page_title="Streamlit Support Review", page_icon="💬", layout="wide")
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
with connect(DATABASE_PATH) as conn:
    initialize(conn, ROOT / "data")

st.navigation([
    st.Page("app/pages/inbox.py", title="Inbox", icon="📥", url_path="inbox"),
    st.Page("app/pages/review.py", title="Review", icon="✅", url_path="review"),
    st.Page("app/pages/audit.py", title="Audit", icon="📊", url_path="audit"),
]).run()
