from datetime import datetime, timezone

import streamlit as st

from app.config import DATABASE_PATH
from app.repository import connect, tickets


def render() -> None:
    st.title("Support inbox")
    st.caption("Fictional tickets for learning Streamlit and human review.")
    with connect(DATABASE_PATH) as conn:
        rows = tickets(conn)
    status = st.selectbox("Status", ["All", "open", "ready_to_send"])
    priority = st.selectbox("Priority", ["All", "high", "medium", "low"])
    reviewers = sorted({t["reviewer"] for t in rows if t["reviewer"]})
    reviewer = st.selectbox("Reviewer", ["All", "Unassigned", *reviewers])
    search = st.text_input("Search tickets")
    filtered = [t for t in rows if (status == "All" or t["status"] == status)
                and (priority == "All" or t["priority"] == priority)
                and (reviewer == "All" or (reviewer == "Unassigned" and not t["reviewer"]) or t["reviewer"] == reviewer)
                and search.lower() in (t["id"] + t["subject"] + t["customer"]).lower()]
    if not filtered:
        st.info("No tickets match these filters.")
        return
    now = datetime.now(timezone.utc)
    st.dataframe([{"Ticket": t["id"], "Subject": t["subject"], "Customer": t["customer"],
                   "Priority": t["priority"], "Status": t["status"], "Reviewer": t["reviewer"] or "—",
                   "Age (days)": max(0, (now - datetime.fromisoformat(t["created_at"])).days)} for t in filtered],
                 width="stretch", hide_index=True)
    selected = st.selectbox("Open ticket", filtered, format_func=lambda t: f"{t['id']} · {t['subject']}")
    st.session_state["ticket_id"] = selected["id"]
    st.subheader(selected["subject"])
    st.write(f"**{selected['customer']}** · {selected['id']}")
    st.write(selected["message"])
    if selected["history"] != "[]":
        import json
        with st.expander("Ticket history"):
            for entry in json.loads(selected["history"]):
                st.write(entry)
    st.info("Open the Review page from the sidebar to generate and review a proposal.")


render()
