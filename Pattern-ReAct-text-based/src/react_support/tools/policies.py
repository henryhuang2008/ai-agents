"""Trusted order/item resolution followed by read-only policy evidence retrieval."""

from pydantic import ValidationError

from react_support.rag.documents import PolicyDocumentError
from react_support.rag.retrieval import PolicyRetriever
from react_support.rag.schemas import PolicyEvidence
from react_support.services.errors import ServiceError
from react_support.services.orders import OrderService
from react_support.tools._common import observe
from react_support.tools.schemas import GetReturnPolicyArguments, ToolResult


class PolicyTools:
    def __init__(self, orders: OrderService, retriever: PolicyRetriever) -> None:
        self._orders = orders
        self._retriever = retriever

    def get_return_policy(
        self, order_id: str, item_id: str, question: str
    ) -> ToolResult[PolicyEvidence]:
        return observe(lambda: self._lookup(order_id, item_id, question))

    def _lookup(self, order_id: str, item_id: str, question: str) -> PolicyEvidence:
        try:
            arguments = GetReturnPolicyArguments(
                order_id=order_id, item_id=item_id, question=question
            )
        except ValidationError:
            raise ServiceError(
                "invalid_arguments", "Supply an order ID, item ID, and policy question."
            ) from None
        selection = self._orders.resolve_item(arguments.order_id, arguments.item_id)
        try:
            return self._retriever.retrieve(selection, arguments.question)
        except PolicyDocumentError as exc:
            raise ServiceError("policy_source_error", str(exc)) from None
