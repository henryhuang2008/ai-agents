"""Read-only business evidence tools served through the SDK's HTTP+SSE transport."""

import argparse
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field, ValidationError

from business_data_mcp.config import load_service_settings
from business_data_mcp.repository import EvidenceRepository, RepositoryLoadError
from business_data_mcp.schemas import Contract, Count, Identifier, PositiveCount


class CompanyArguments(Contract):
    company_id: Identifier


class InvoiceArguments(CompanyArguments):
    invoice_id: Identifier
    supplier_id: Identifier | None = None


class ListArguments(CompanyArguments):
    supplier_id: Identifier | None = None
    offset: Count = 0
    limit: Annotated[PositiveCount, Field(le=100)] = 20


class ApplicationArguments(CompanyArguments):
    application_id: Identifier


class PurchaseArguments(CompanyArguments):
    request_id: Identifier


ARGUMENTS = {
    "list_invoices": ListArguments,
    "get_invoice_review_evidence": InvoiceArguments,
    "get_supplier_application": ApplicationArguments,
    "get_purchase_request": PurchaseArguments,
}


class EvidenceServer(FastMCP):
    async def list_tools(self):
        tools = await super().list_tools()
        for tool in tools:
            tool.inputSchema = ARGUMENTS[tool.name].model_json_schema()
        return tools

    async def call_tool(self, name: str, arguments: dict[str, Any]):
        # FastMCP's default argument model ignores extra keys. Enforce the
        # advertised strict contract before its normal dispatch/serialization.
        if name not in ARGUMENTS:
            raise ValueError("Unknown business evidence tool.")
        try:
            validated = ARGUMENTS[name].model_validate(arguments)
            return await super().call_tool(name, validated.model_dump())
        except (ValidationError, ValueError):
            raise ValueError("Invalid business tool arguments.") from None


def create_server(data_dir, *, host="127.0.0.1", port=8000) -> EvidenceServer:
    repository = EvidenceRepository(data_dir)  # Fail before opening a listening socket.
    server = EvidenceServer("Business evidence", host=host, port=port, log_level="WARNING")
    annotations = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

    @server.tool(annotations=annotations)
    def list_invoices(company_id: str, supplier_id: str | None = None, offset: int = 0, limit: int = 20) -> dict[str, Any]:
        """List stored invoice identifiers, scoped by company; pagination does not establish posted history completeness."""
        return repository.list_invoices(company_id, supplier_id, offset=offset, limit=limit).model_dump(mode="json")

    @server.tool(annotations=annotations)
    def get_invoice_review_evidence(company_id: str, invoice_id: str, supplier_id: str | None = None) -> dict[str, Any]:
        """Retrieve invoice, PO, receipts and history evidence; ask for supplier context on an ambiguous invoice number."""
        return repository.get_invoice_review_evidence(company_id, invoice_id, supplier_id).model_dump(mode="json")

    @server.tool(annotations=annotations)
    def get_supplier_application(company_id: str, application_id: str) -> dict[str, Any]:
        """Retrieve an identified supplier application and its onboarding checks, without making an approval decision."""
        return repository.get_supplier_application(company_id, application_id).model_dump(mode="json")

    @server.tool(annotations=annotations)
    def get_purchase_request(company_id: str, request_id: str) -> dict[str, Any]:
        """Retrieve an identified purchase request with supplier and budget evidence, without approving spending."""
        return repository.get_purchase_request(company_id, request_id).model_dump(mode="json")

    return server


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--data-dir")
    args = parser.parse_args()
    try:
        settings = load_service_settings(host=args.host, port=args.port, data_dir=args.data_dir)
        server = create_server(settings.data_dir, host=settings.host, port=settings.port)
    except RepositoryLoadError as error:
        parser.exit(1, f"{error}\n")
    except (ValueError, OSError):
        parser.exit(1, "Invalid MCP service configuration; check host, port and data directory.\n")
    server.run(transport="sse")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
