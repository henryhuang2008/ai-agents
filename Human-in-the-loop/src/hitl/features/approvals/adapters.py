from typing import Any, Protocol


class ContinuationAdapter(Protocol):
    """Boundary between shared approvals and framework/script-specific resumption."""

    def resume(self, resume_reference: dict[str, Any], action_payload: dict[str, Any]) -> Any:
        """Resume or schedule the approved action."""

