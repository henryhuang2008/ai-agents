"""Write tool invoked by trusted confirmation routing, never model authorization."""

from pydantic import ValidationError

from react_support.agent.state import Replacement
from react_support.services.transactions import ReplacementService
from react_support.tools._common import observe
from react_support.tools.schemas import CreateReplacementArguments, ToolError, ToolResult


class ReplacementTools:
    def __init__(self, service: ReplacementService) -> None:
        self.service = service

    def create_replacement(
        self, order_id: str, item_id: str, confirmation_id: str
    ) -> ToolResult[Replacement]:
        try:
            args = CreateReplacementArguments(
                order_id=order_id, item_id=item_id, confirmation_id=confirmation_id
            )
        except ValidationError:
            return ToolResult.failure(
                ToolError(code="invalid_arguments", message="Replacement arguments are invalid.")
            )
        return observe(
            lambda: self.service.create_replacement(
                args.order_id, args.item_id, args.confirmation_id
            )
        )
