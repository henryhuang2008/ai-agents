# Streamlit Mastery Project: development checklist

This checklist turns the [project plan](PROJECT_PLAN.md) into build stages. Check an item only after its behavior has been verified. The app starts with fictional data and an offline agent substitute; live DeepSeek verification comes near the end.

**Current status:** The app, offline workflow, DeepSeek client, and SQLite persistence are implemented. Eleven offline tests pass, including Streamlit AppTests for Inbox → proposal → approval → Audit and for the missing-key message. A live DeepSeek proposal check succeeded with two API requests; the development testing budget is now exhausted.

## Stage 0 — Project setup

- [x] Choose a Python version and uv project manifest; add only the packages needed for Streamlit, the DeepSeek client, and offline tests.
- [x] Add `streamlit_app.py` and the planned modules under `app/` without creating a separate web backend.
- [x] Add a local run command and setup instructions to `README.md`.
- [x] Centralize configuration in `app/config.py`; support `DEEPSEEK_API_KEY` from the environment or Streamlit secrets without requiring it for offline work.
- [x] Check that local databases, `.env`, and `.streamlit/secrets.toml` stay outside source control. Provide `.env.example` and an ignored `.env` with a blank key entry.

**Stage complete when:** a new developer can start a simple Streamlit page without a DeepSeek key.

## Stage 1 — Fictional data and persistence

- [x] Create varied fictional tickets and knowledge-base articles in `data/` (different priorities, topics, and ticket histories).
- [x] Define ticket, article, proposal, and decision data types in `app/models.py`.
- [x] Create the SQLite schema and repository operations in `app/repository.py`.
- [x] Seed sample data on first run without duplicating it on later runs.
- [x] Add focused tests for seed behavior, reading tickets, and persistence after reopening the database.

**Stage complete when:** sample tickets load consistently and survive app reruns and restarts.

## Stage 2 — Streamlit inbox

- [x] Add multipage navigation for Inbox, Review, and Audit.
- [x] Build an Inbox table with status, priority, age, and reviewer filters.
- [x] Show a selected ticket's message and history in a detail view.
- [x] Use `st.session_state` for the selected ticket and temporary widget state; keep SQLite as the durable source of truth.
- [x] Provide useful empty, loading, and error states.
- [x] Add a Streamlit AppTest for navigation and the review workflow.

**Stage complete when:** a reviewer can find a ticket and open its details without calling DeepSeek.

## Stage 3 — Agent workflow, tested offline

- [x] Implement the read-only `search_kb(query)` and `get_ticket_history(ticket_id)` tools.
- [x] Implement the bounded agent loop in `app/support_agent.py` with a fake DeepSeek client for offline development.
- [x] Define and validate the proposal fields: priority, reply draft, reason, and article IDs.
- [x] Reject malformed output and citations that do not match stored articles.
- [x] Limit tool calls; display a clear error when the agent cannot produce a valid proposal.
- [x] Show the proposed reply, reason, and cited article excerpts in the Review page. Label offline examples clearly.
- [x] Test valid output, invalid output, missing citations, and tool-call limits with **zero live API requests**.

**Stage complete when:** a reviewer can inspect a complete offline proposal with visible evidence.

## Stage 4 — Human review and audit

- [x] Save each generated proposal with a version; preserve older proposals.
- [x] Add editable reply and priority fields plus Approve and Reject actions.
- [x] Require a nonempty final reply for approval and permit a review note.
- [x] Save the original draft, human edits, decision, reviewer label, and timestamp.
- [x] Update the ticket state and save its decision in one SQLite transaction.
- [x] Refuse a decision on a stale proposal version; never let the agent approve or send a reply.
- [x] Build the Audit page to inspect proposals, edits, rejections, and approvals.
- [x] Test approval, rejection, edits, stale-version refusal, and persistence after restart.

**Stage complete when:** a human can approve or reject a draft and later see exactly what happened. Approved replies are only **ready to send**.

## Stage 5 — Reporting and Streamlit polish

- [x] Add ticket and review metrics, a priority chart, and a CSV export.
- [x] Cache read-only summaries where useful and invalidate them after writes.
- [ ] Verify form feedback, disabled states, accessibility labels, and narrow-screen layout in a running app.
- [x] Run the offline end-to-end flow from Inbox through Audit with Streamlit AppTest.

**Stage complete when:** the main workflow is clear and the displayed counts reflect saved decisions.

## Stage 6 — DeepSeek integration and key handoff

- [x] Implement `app/deepseek_client.py` with configurable endpoint/model, timeouts, and response validation.
- [x] Test client behavior with fake responses and no network calls.
- [x] **Tell the user before a live check** that `DEEPSEEK_API_KEY` must be set in their local environment or Streamlit secrets. Never ask them to paste the key into chat.
- [x] If a live check is needed, make **at most two DeepSeek API requests total** across implementation and testing. Count every HTTP request, including tool-loop continuations; do not automatically retry.
- [x] Record what was verified live and what remains verified only by offline tests. Do not log or commit the key.

Live verification: ticket `T-1001` generated a valid proposal with `medium` priority and citation `KB-01`. The agent completed in two API requests. Human approval and audit behavior remain covered by offline tests; no additional live API checks are planned under this budget.

**Stage complete when:** the provider is wired into the app and the live-request limit has been respected. A live check may be skipped if the key is unavailable.

## Stage 7 — Finish and document

- [x] Document setup, run commands, sample data reset, configuration, and deployment secrets.
- [x] Explain API usage costs and the two-request live testing limit.
- [x] Document that the first version uses a reviewer label rather than authentication and does not send customer messages.
- [x] Run the configured checks: compile all Python files and run the offline tests. No formatter or linter is configured.
- [x] Review the full ticket → proposal → human decision → audit flow against the [definition of done](PROJECT_PLAN.md#definition-of-done) with Streamlit AppTest.

**Stage complete when:** someone can run the project from the README and reproduce the workflow without a live LLM call.

