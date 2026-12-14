"""Common success/error envelopes for tool observations."""

from typing import Self

from pydantic import ConfigDict, Field, JsonValue, field_validator, model_validator

from react_support.models.schemas import ContractModel, NonEmptyStr


class ToolError(ContractModel):
    """A stable machine-readable code plus a sanitized customer-safe message."""

    code: NonEmptyStr
    message: NonEmptyStr
    retryable: bool = False


class GetOrderArguments(ContractModel):
    order_id: NonEmptyStr = Field(description="The customer's order ID, for example ORD-1001.")


class CreateReplacementArguments(ContractModel):
    order_id: NonEmptyStr
    item_id: NonEmptyStr
    confirmation_id: NonEmptyStr


class CheckInventoryArguments(ContractModel):
    product_id: NonEmptyStr = Field(
        description="A product ID returned by get_order, such as HP-001."
    )


class GetReturnPolicyArguments(ContractModel):
    order_id: NonEmptyStr = Field(description="The customer's order ID from get_order.")
    item_id: NonEmptyStr = Field(description="The specific item ID returned by get_order.")
    question: NonEmptyStr = Field(
        max_length=2000, description="The policy question to retrieve evidence for."
    )


class EstimateDeliveryArguments(ContractModel):
    product_id: NonEmptyStr = Field(description="The replacement product ID, such as HP-001.")
    region: NonEmptyStr = Field(description="The order's region code, for example CN or SG.")

    @field_validator("region")
    @classmethod
    def normalize_region(cls, value: str) -> str:
        return value.upper()


class ToolDescription(ContractModel):
    name: NonEmptyStr
    description: NonEmptyStr
    arguments: dict[str, JsonValue]


class ToolResult[T](ContractModel):
    # Payloads may contain verbatim evidence inside JsonValue containers.
    model_config = ConfigDict(str_strip_whitespace=False)

    ok: bool
    data: T | None = None
    error: ToolError | None = None

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        if self.ok and (self.data is None or self.error is not None):
            raise ValueError("Successful tool results require data and no error.")
        if not self.ok and (self.error is None or self.data is not None):
            raise ValueError("Failed tool results require an error and no data.")
        return self

    @classmethod
    def success(cls, data: T) -> Self:
        return cls(ok=True, data=data)

    @classmethod
    def failure(cls, error: ToolError) -> Self:
        return cls(ok=False, error=error)
