import json

import streamlit as st

from app.report import load_report
from app.config import DATABASE_PATH, deepseek_key
from app.deepseek_client import DeepSeekClient
from app.models import ProposalError, StaleProposalError
from app.repository import articles, connect, decision_for, latest_proposal, save_decision, save_proposal, ticket, tickets
from app.support_agent import OfflineClient, generate


def render() -> None:
    st.title("Human review")
    with connect(DATABASE_PATH) as conn:
        available = tickets(conn)
        if not available:
            st.info("No tickets are available.")
            return
        ids = [t["id"] for t in available]
        selected = st.selectbox("Ticket", ids, index=ids.index(st.session_state.get("ticket_id")) if st.session_state.get("ticket_id") in ids else 0)
        st.session_state["ticket_id"] = selected
        current_ticket = ticket(conn, selected)
        st.write(f"**{current_ticket['subject']}** · {current_ticket['customer']}")
        st.write(current_ticket["message"])
        mode = st.radio("Proposal source", ["Offline example", "DeepSeek"], horizontal=True)
        if mode == "Offline example":
            st.caption("Offline example: no LLM request is made.")
        if st.button("Generate proposal", disabled=current_ticket["status"] == "ready_to_send"):
            key = deepseek_key() if mode == "DeepSeek" else None
            if mode == "DeepSeek" and not key:
                st.error("Set DEEPSEEK_API_KEY in your environment or Streamlit secrets before using DeepSeek.")
            else:
                with st.status("Preparing proposal"):
                    try:
                        client = DeepSeekClient(key) if key else OfflineClient()
                        draft = generate(conn, selected, client)
                        save_proposal(conn, selected, draft, client.model)
                        load_report.clear()
                        st.success("Proposal saved for review.")
                    except ProposalError as exc:
                        st.error(str(exc))
        proposal = latest_proposal(conn, selected)
        if proposal is None:
            st.info("Generate a proposal to begin review.")
            return
        st.subheader(f"Proposal v{proposal['version']}")
        st.caption(f"Source: {proposal['model']} · Created: {proposal['created_at']}")
        st.write(f"**Reason:** {proposal['reason']}")
        cited = set(json.loads(proposal["article_ids"]))
        for article in articles(conn):
            if article["id"] in cited:
                with st.expander(f"{article['id']} · {article['title']}", expanded=True):
                    st.write(article["body"])
        existing = decision_for(conn, proposal["id"])
        if existing:
            st.info(f"Reviewed by {existing['reviewer']}: {existing['decision']}")
            return
        with st.form(f"review-{proposal['id']}"):
            final_priority = st.selectbox("Final priority", ["low", "medium", "high"], index=["low", "medium", "high"].index(proposal["priority"]))
            final_reply = st.text_area("Final reply", value=proposal["reply_draft"], height=180)
            reviewer = st.text_input("Reviewer label")
            note = st.text_area("Review note (optional)")
            approve = st.form_submit_button("Approve · ready to send", type="primary")
            reject = st.form_submit_button("Reject")
        if approve or reject:
            try:
                save_decision(conn, proposal["id"], "approved" if approve else "rejected", final_priority, final_reply, reviewer, note)
                load_report.clear()
                st.success("Decision saved. Open Audit to view its history.")
                st.rerun()
            except (ValueError, StaleProposalError) as exc:
                st.error(str(exc))


render()
