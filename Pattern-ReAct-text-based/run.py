"""Run/Debug this ordinary Python script in your IDE; no process arguments."""

import json

from pydantic import ValidationError

from react_support.agent.state import SessionResponse
from react_support.app import create_app
from react_support.config import ConfigurationError, load_settings
from react_support.llm.errors import GatewayError
from react_support.rag.documents import PolicyDocumentError
from react_support.services.errors import ServiceError
from react_support.services.repositories import FixtureDataError

CUSTOMER_ID = "CUST-001"
# To resume a proposal, paste the printed session ID here and replace the list
# with the customer's exact confirm/cancel reply. Never generate a reply from output.
RESUME_SESSION_ID: str | None = None
CUSTOMER_MESSAGES = [
    "Order ORD-1001: my headphones arrived yesterday, but one side does not work. "
    "Can I get a replacement, and when might it arrive?",
]
SHOW_TRACE = True


def print_response(response: SessionResponse, *, show_trace: bool = False) -> None:
    print(response.answer)
    print(
        f"Status: {response.status}; tool calls: {response.tool_steps}; "
        f"repairs: {response.repairs}."
    )
    if response.error is not None:
        print(f"Error [{response.error.code}]: {response.error.message}")
    if show_trace:
        # Deliberately omit tool arguments, raw observations, user messages,
        # credentials, provider bodies and private model output/reasoning.
        summary = {
            "tools": [
                {
                    "name": trace.tool_name,
                    "ok": trace.observation.ok,
                    "error": trace.observation.error.code if trace.observation.error else None,
                    "duration_ms": trace.duration_ms,
                }
                for trace in response.tool_trace
            ],
            "model_calls": [trace.model_dump(exclude_none=True) for trace in response.model_trace],
        }
        print("Trace summary: " + json.dumps(summary, ensure_ascii=False))


def main() -> None:
    """Load settings and run only the customer messages explicitly listed above."""
    try:
        settings = load_settings()
        if SHOW_TRACE:
            settings = settings.model_copy(update={"trace_enabled": True})
        application = create_app(settings)
        session = application.create_session(customer_id=CUSTOMER_ID, session_id=RESUME_SESSION_ID)
        print(f"Support session: {session.state.session_id}")
        print("Synthetic business data; any replacement is simulated.")
        failed = False
        for message in CUSTOMER_MESSAGES:
            response = session.handle_message(message)
            print_response(response, show_trace=SHOW_TRACE)
            if response.status not in {"answered", "clarification"}:
                failed = True
                break
        if failed:
            raise SystemExit(1)
    except ValidationError as exc:
        fields = sorted(
            {
                ".".join(str(part) for part in item["loc"])
                for item in exc.errors(include_input=False)
            }
        )
        print(
            "Invalid configuration or input fields: " + ", ".join(fields) + ". Review .env.example."
        )
        raise SystemExit(1) from None
    except (
        ConfigurationError,
        GatewayError,
        PolicyDocumentError,
        FixtureDataError,
        ServiceError,
    ) as exc:
        print(f"Support setup failed: {exc}")
        raise SystemExit(1) from None
    except Exception:
        print("Support setup or execution failed. Check project files and local configuration.")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
