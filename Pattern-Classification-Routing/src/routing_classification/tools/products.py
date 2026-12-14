"""Read-only mock product tool."""

from copy import deepcopy

from langchain_core.tools import tool
from pydantic import Field

from routing_classification.core.schemas import Contract
from routing_classification.tools.mock_data import PRODUCTS


class ProductArguments(Contract):
    product_id: str = Field(pattern=r"^PROD-[0-9]{3,6}$", strict=True)


@tool(args_schema=ProductArguments)
def get_product(product_id: str) -> dict:
    """Read synthetic price, stock and specifications using an exact PROD- identifier."""
    product = PRODUCTS.get(product_id)
    if product is None:
        return {"status": "not_found", "message": "Product not found in the mock catalog."}
    return {"status": "ok", "data": deepcopy(product)}
