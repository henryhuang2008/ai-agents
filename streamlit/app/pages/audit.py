import csv
import io
from collections import Counter

import streamlit as st

from app.config import DATABASE_PATH
from app.report import load_report


def render() -> None:
    st.title("Audit and metrics")
    queue, history = load_report(str(DATABASE_PATH))
    counts = Counter(t["priority"] for t in queue)
    reviewed = sum(row["decision"] is not None for row in history)
    a, b, c = st.columns(3)
    a.metric("Tickets", len(queue))
    b.metric("Reviewed proposals", reviewed)
    c.metric("Ready to send", sum(t["status"] == "ready_to_send" for t in queue))
    st.subheader("Ticket priorities")
    st.bar_chart([{"Priority": priority, "Tickets": counts[priority]} for priority in ("low", "medium", "high")], x="Priority", y="Tickets")
    st.subheader("Proposal history")
    if not history:
        st.info("No proposals yet. Generate one on the Review page.")
        return
    st.dataframe(history, width="stretch", hide_index=True)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=history[0].keys())
    writer.writeheader()
    writer.writerows(history)
    st.download_button("Download audit CSV", output.getvalue(), file_name="support_audit.csv", mime="text/csv")


render()
