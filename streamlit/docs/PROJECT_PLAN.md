# Streamlit Mastery Project: AI Support Review Workspace

## Goal

Build a realistic customer support review workspace while learning how to structure, build, test, and deploy a Streamlit app. A DeepSeek-powered agent reads a ticket and relevant knowledge-base articles, then proposes a priority, draft reply, and reason. A person reviews the proposal before the app records any approved outcome.

The first version uses fictional tickets and articles. DeepSeek is the real LLM used for proposals; the application can also load saved example proposals for offline UI development and tests. An offline example must be clearly labeled and never silently substituted for a failed DeepSeek call.

## User workflow

1. **Inbox:** filter and select a ticket; see its customer message, status, age, and assigned reviewer.
2. **Generate proposal:** the agent may call read-only tools to search the local knowledge base and inspect that ticket's history. It returns a priority, suggested reply, explanation, and article references. The UI shows progress and any API error.
3. **Review:** compare the proposal with the original ticket and cited articles. Edit the reply or priority, then approve or reject it with an optional note.
4. **Record decision:** save the original proposal, the reviewed version, reviewer decision, timestamp, and note in SQLite. An approved reply becomes **ready to send**; this version does not send messages to customers.
5. **Audit:** revisit past proposals and decisions, including rejected and superseded proposals.

The agent cannot approve its own work, change a ticket's final state, or send a reply. A newly generated proposal does not replace the history of an earlier one. A review action must target the current proposal version, so a stale page cannot accidentally approve a newer draft.

## Streamlit concepts covered

| Feature | Use in this project |
| --- | --- |
| Multipage navigation | Inbox, Review, and Audit views |
| Widgets and forms | Filters, proposal generation, edits, approval/rejection |
| `st.session_state` | Selected ticket and temporary form state across reruns |
| `st.status` and feedback | Show agent progress, validation, and API errors |
| Dataframes and charts | Ticket queue, priority mix, and review metrics |
| `st.cache_data` | Cache safe, read-only summaries where useful; invalidate after writes |
| `st.cache_resource` | Reuse a long-lived client only if its lifecycle warrants it |
| `st.secrets` or environment variables | Supply the DeepSeek API key outside source control |
| Streamlit AppTest | Exercise navigation and approval UI without a network call |

SQLite is the durable source of truth. `st.session_state` only holds temporary UI state and must not be used as the review history.

## Architecture and files

The app runs in one Python process. Streamlit pages call Python workflow functions; there is no separate HTTP backend for the first version. This keeps the agent, persistence, and UI easy to understand independently.

```text
streamlit/
├── pyproject.toml             # uv dependencies
├── uv.lock                    # Locked dependency versions
├── .env.example               # Safe key template
├── streamlit_app.py            # Streamlit entry point and navigation
├── app/
│   ├── __init__.py
│   ├── config.py               # Settings and secret loading
│   ├── models.py               # Proposal type and errors
│   ├── repository.py           # SQLite schema, queries, and review rules
│   ├── report.py               # Cached audit reporting
│   ├── deepseek_client.py      # Provider API calls and response validation
│   ├── support_agent.py        # Bounded tool loop and proposal generation
│   └── pages/
│       ├── __init__.py
│       ├── inbox.py            # Ticket list and filters
│       ├── review.py           # Agent proposal and human decision
│       └── audit.py            # Decision history and metrics
├── data/
│   ├── sample_tickets.json     # Fictional seed data
│   └── sample_kb.json          # Fictional knowledge base
├── tests/
│   ├── test_workflow.py        # Approval and version rules
│   ├── test_agent.py           # Tool and response handling with fake LLM
│   ├── test_deepseek_client.py # Provider boundary with fake responses
│   └── test_app.py             # Streamlit AppTest smoke flow
└── docs/
    ├── PROJECT_PLAN.md
    └── todo.md
```

Runtime and test dependencies are listed in `pyproject.toml` and locked in `uv.lock`. SQLite uses Python's standard library. The agent does not need a separate agent framework for this bounded workflow.

## Agent contract

- **Input:** one ticket, its stored history, and knowledge-base search results. No live customer system is connected.
- **Tools:** `search_kb(query)` and `get_ticket_history(ticket_id)` only. Both are read-only. Limit the number of tool calls and enforce request timeouts.
- **Output:** a validated proposal containing `priority` (`low`, `medium`, `high`), `reply_draft`, `reason`, and referenced article IDs. Reject malformed or unsupported output and show a retryable error.
- **Evidence:** show each cited article's title and excerpt beside the draft. A missing article ID is a validation error.
- **Provider:** use DeepSeek's API through a provider-specific client. Keep model name and endpoint configurable; start with a chat model that supports the chosen tool workflow. Store `DEEPSEEK_API_KEY` in secrets or an environment variable, never in code or sample files.
- **Safety boundary:** ticket text and articles are untrusted input. Tool access is fixed in code, and instructions found inside a ticket cannot grant the agent write or send permissions.

## Data and review rules

SQLite tables will represent tickets, knowledge-base articles, proposals, and review decisions. Each proposal records its ticket ID, version, model identifier, generated content, citations, and creation time. Each decision records the proposal ID, decision (`approved` or `rejected`), any human edits, note, reviewer label, and time.

For the single-user learning version, the reviewer label can be entered in the UI. It is an audit label, not authentication. If this app later handles real support data or multiple users, add authentication and authorization before deployment for those users.

Validation rules: the reviewer must see the proposal before deciding; approval requires a nonempty final reply; rejection keeps the ticket open; only an approved current proposal can mark a reply ready to send. Database writes use a transaction so a decision and ticket state change either both succeed or both fail.

## Milestones and review points

1. **Foundation:** sample data, SQLite schema, Inbox and ticket detail. Verify that data survives Streamlit reruns and process restarts.
2. **Agent:** DeepSeek client, read-only tools, bounded proposal generation, validation, visible source references, and explicit API errors. Verify the agent with a fake client. Use a live call only within the testing budget below and when a key is available.
3. **Human review:** editable draft and priority, approve/reject controls, version checks, transactional decision save, and Audit page. Verify that no proposal can finalize itself and stale approvals fail.
4. **Project finish:** metrics, CSV export, UX polish, setup instructions, focused tests, and deployment guidance. Verify a complete ticket-to-audit flow.

## LLM testing budget

- Automated tests and routine development checks use a fake DeepSeek client or saved example responses. They make **zero** live LLM requests.
- Build the offline app and tests first. Before the first live DeepSeek check, tell the user that `DEEPSEEK_API_KEY` must be set in their local environment or Streamlit secrets. Do not ask them to paste the key into chat or commit it to the repository.
- If a live integration check is needed, make at most **two DeepSeek API requests total** during implementation and testing. Count each HTTP request, including tool-loop continuations; do not automatically retry failed requests.
- If the two-request limit cannot cover the full agent flow, verify the remaining behavior offline and document what was not checked live. Keep the API key out of test fixtures and logs.

## Definition of done

- A new user can start the app with documented setup and fictional seed data.
- A ticket can receive a DeepSeek proposal with visible article references.
- A human can edit, approve, or reject the proposal; the decision survives restart.
- The app never sends a customer message or marks a proposal approved without a human action.
- The main workflow has offline tests, and the docs explain secrets, API cost, and deployment configuration.
