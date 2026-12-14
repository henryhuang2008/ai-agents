"""Real SSE transport, adapter calls and run-scoped evidence registration."""

import asyncio
import copy
import json

import pytest
from langchain_mcp_adapters.interceptors import MCPToolCallRequest
from mcp.types import CallToolResult

from business_skill_runner.mcp_client import (
    MCPClientError, MCPConnectionError, TOOL_NAMES, connect_business_data,
)


def test_all_tools_work_without_a_model(running_service, monkeypatch):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)

    async def scenario():
        async with connect_business_data(running_service.url, "DEMO-CO") as connection:
            assert {item.name for item in connection.tools} == TOOL_NAMES
            page = await connection.call("list_invoices", {"company_id": "DEMO-CO", "limit": 2})
            assert len(page["items"]) == 2 and page["next_offset"] == 2
            found = await connection.call("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-2005"})
            assert found["evidence"]["quantity"] == 80
            snapshot = connection.resolve_evidence(found["evidence_ref"])
            assert snapshot["default_review_on"] == "2026-12-09"
            assert snapshot["evidence"]["source_refs"] == found["evidence"]["source_refs"]
            application = await connection.call("get_supplier_application", {"company_id": "DEMO-CO", "application_id": "APP-2002"})
            assert application["evidence"]["tax_document_status"] == "missing"
            purchase = await connection.call("get_purchase_request", {"company_id": "DEMO-CO", "request_id": "PR-3002"})
            assert purchase["evidence"]["requested_total"] == "12500.00"

    asyncio.run(scenario())


def test_lookup_outcomes_and_bad_arguments_are_distinct(running_service):
    async def scenario():
        async with connect_business_data(running_service.url, "DEMO-CO") as connection:
            missing = await connection.call("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "NO-SUCH-INVOICE"})
            assert missing["lookup_status"] == "not_found" and "evidence" not in missing
            ambiguous = await connection.call("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-1042"})
            assert ambiguous["lookup_status"] == "ambiguous"
            assert {item["supplier_id"] for item in ambiguous["candidates"]} == {"SUP-018", "SUP-019"}
            for name, args in [
                ("get_purchase_request", {"company_id": "DEMO-OTHER", "request_id": "PR-3001"}),
                ("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-2005", "data_dir": "elsewhere"}),
                ("list_invoices", {"company_id": "DEMO-CO", "limit": 101}),
                ("unknown", {"company_id": "DEMO-CO"}),
            ]:
                with pytest.raises(MCPClientError):
                    await connection.call(name, args)
            resolved = await connection.call("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-1042", "supplier_id": "SUP-018"})
            assert resolved["evidence"]["received_quantity"] == 80

    asyncio.run(scenario())


def test_registry_is_detached_run_scoped_and_invalid_after_close(running_service):
    async def scenario():
        async with connect_business_data(running_service.url, "DEMO-CO") as first:
            found = await first.call("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-2005"})
            ref = found["evidence_ref"]
            found["evidence"]["quantity"] = 999
            first.resolve_evidence(ref)["evidence"]["quantity"] = 888
            assert first.resolve_evidence(ref)["evidence"]["quantity"] == 80
            async with connect_business_data(running_service.url, "DEMO-CO") as second:
                assert first.run_id != second.run_id
                with pytest.raises(MCPClientError, match="this run/company"):
                    second.resolve_evidence(ref)
                assert (await second.call("list_invoices", {"company_id": "DEMO-CO"}))["total"] == 5
            # A second client disconnecting must not terminate the shared service.
            assert (await first.call("list_invoices", {"company_id": "DEMO-CO"}))["total"] == 5
        with pytest.raises(MCPClientError, match="closed"):
            first.resolve_evidence(ref)
        async with connect_business_data(running_service.url, "DEMO-CO") as third:
            assert (await third.call("list_invoices", {"company_id": "DEMO-CO"}))["total"] == 5

    asyncio.run(scenario())


def test_unavailable_service_and_wrong_url_fail(running_service):
    async def scenario():
        for url in (running_service.url + "-wrong", "http://127.0.0.1:1/sse"):
            with pytest.raises(MCPConnectionError, match="start the separate"):
                async with connect_business_data(url, "DEMO-CO", connect_timeout=.3, request_timeout=.5, sse_read_timeout=.5):
                    pytest.fail("An unavailable endpoint must not yield a session.")

    asyncio.run(scenario())


def test_server_exit_invalidates_run(service_factory):
    service = service_factory()

    async def scenario():
        async with connect_business_data(service.url, "DEMO-CO", request_timeout=.5, sse_read_timeout=1) as connection:
            found = await connection.call("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-2005"})
            service.stop()
            with pytest.raises(MCPClientError):
                await connection.call("list_invoices", {"company_id": "DEMO-CO"})
            with pytest.raises(MCPClientError, match="closed"):
                connection.resolve_evidence(found["evidence_ref"])

    asyncio.run(scenario())


def test_corrupt_data_stops_process_before_readiness(service_factory, tmp_path):
    data = tmp_path / "invalid-data"
    data.mkdir()
    (data / "manifest.json").write_text("{invalid", encoding="utf-8")
    service = service_factory(ready=False, data_dir=data)
    assert service.process.wait(timeout=15) != 0
    assert "Cannot load valid evidence from manifest.json" in service.log_path.read_text(encoding="utf-8")


@pytest.mark.parametrize("corruption", ["company", "hash", "record", "structure"])
def test_untrusted_response_cannot_register_a_snapshot(running_service, corruption):
    async def scenario():
        async with connect_business_data(running_service.url, "DEMO-CO") as connection:
            original = await connection.call("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-2005"})
            payload = copy.deepcopy(original)
            if corruption == "company":
                payload["identity"]["company_id"] = "DEMO-OTHER"
            elif corruption == "hash":
                payload["evidence"]["quantity"] = 999
            elif corruption == "record":
                payload["identity"]["record_id"] = "ANOTHER-ID"
            else:
                payload = {"unexpected": "not evidence"}

            async def handler(_):
                return CallToolResult(content=[], structuredContent=payload)

            request = MCPToolCallRequest(name="get_invoice_review_evidence", args={"company_id": "DEMO-CO", "invoice_id": "INV-2005"}, server_name="business_data")
            with pytest.raises(MCPClientError, match="inconsistent"):
                await connection._intercept(request, handler)
            with pytest.raises(MCPClientError, match="closed"):
                connection.resolve_evidence(original["evidence_ref"])

    asyncio.run(scenario())


def test_request_timeout_is_bounded_and_invalidates_run(running_service):
    async def scenario():
        async with connect_business_data(running_service.url, "DEMO-CO") as connection:
            connection.request_timeout = .02
            async def handler(_):
                await asyncio.sleep(10)

            request = MCPToolCallRequest(name="list_invoices", args={"company_id": "DEMO-CO"}, server_name="business_data")
            with pytest.raises(MCPClientError, match="timed out"):
                await connection._intercept(request, handler)

    asyncio.run(scenario())


def test_agent_cannot_substitute_an_unmentioned_record(running_service):
    async def scenario():
        async with connect_business_data(running_service.url, "DEMO-CO") as connection:
            connection.request_text = "Review invoice INV-1042 from supplier SUP-018."
            with pytest.raises(MCPClientError, match="mentioned"):
                await connection.call("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-2005"})
            assert not connection.events
            result = await connection.call("get_invoice_review_evidence", {"company_id": "DEMO-CO", "invoice_id": "INV-1042", "supplier_id": "SUP-018"})
            assert result["identity"]["record_id"] == "INV-1042"

    asyncio.run(scenario())
