from pathlib import Path

import pytest

from app.models import ProposalDraft, StaleProposalError
from app.repository import (audit_rows, connect, decision_for, initialize, latest_proposal,
                            save_decision, save_proposal, ticket, tickets)


DATA = Path(__file__).resolve().parent.parent / "data"


def test_seed_and_decision_survive_reopen(tmp_path):
    path = tmp_path / "app.db"
    with connect(path) as conn:
        initialize(conn, DATA)
        initialize(conn, DATA)
        assert len(tickets(conn)) == 4
        draft = ProposalDraft("high", "We will review the charges.", "Billing question", ["KB-01"])
        saved = save_proposal(conn, "T-1001", draft, "offline-example")
        save_decision(conn, saved["id"], "approved", "medium", "We will investigate.", "Reviewer A", "Edited tone")
    with connect(path) as conn:
        assert ticket(conn, "T-1001")["status"] == "ready_to_send"
        assert ticket(conn, "T-1001")["priority"] == "medium"
        assert decision_for(conn, saved["id"])["final_reply"] == "We will investigate."
        assert len(audit_rows(conn)) == 1


def test_reject_and_stale_version(tmp_path):
    with connect(tmp_path / "app.db") as conn:
        initialize(conn, DATA)
        draft = ProposalDraft("low", "Draft", "Reason", [])
        old = save_proposal(conn, "T-1002", draft, "offline-example")
        current = save_proposal(conn, "T-1002", draft, "offline-example")
        assert latest_proposal(conn, "T-1002")["id"] == current["id"]
        with pytest.raises(StaleProposalError):
            save_decision(conn, old["id"], "approved", "low", "Draft", "Reviewer", "")
        with pytest.raises(ValueError):
            save_decision(conn, current["id"], "approved", "low", " ", "Reviewer", "")
        save_decision(conn, current["id"], "rejected", "low", "", "Reviewer", "Needs more information")
        assert ticket(conn, "T-1002")["status"] == "open"
        with pytest.raises(StaleProposalError):
            save_decision(conn, current["id"], "approved", "low", "Draft", "Reviewer", "")
