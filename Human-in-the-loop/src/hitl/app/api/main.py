import html
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from hitl.app.config import get_settings
from hitl.features.approvals.service import (
    ApprovalAlreadyDecided,
    ApprovalError,
    ApprovalNotFound,
    ApprovalService,
)
from hitl.features.support.langchain.agent import DeepSeekSupportAgent
from hitl.features.support.langgraph.workflow import SimulatedDelivery, SupportWorkflow
from hitl.shared.deepseek.client import DeepSeekClient, DeepSeekConfigurationError
from hitl.shared.persistence.database import Database
from hitl.shared.recovery import RecoveryService

ORDER_ID_PATTERN = re.compile(r"\bORDER-[A-Z0-9-]+\b", re.IGNORECASE)


class WorkflowRequest(BaseModel):
    request_data: dict[str, Any]
    execution_type: str = Field(min_length=1)


class ApprovalRequest(BaseModel):
    workflow_id: str
    checkpoint: str
    proposal_version: str
    action_type: str
    action_payload: dict[str, Any]
    resume_reference: dict[str, Any] | None = None


class DecisionRequest(BaseModel):
    decision: str
    reviewer_id: str = Field(min_length=1)
    decision_note: str | None = None


def create_app(
    service: ApprovalService | None = None,
    support_workflow_factory: Callable[[], SupportWorkflow] | None = None,
) -> FastAPI:
    service = service or ApprovalService(Database(get_settings().database_url))
    app = FastAPI(title="Human-in-the-loop approvals")
    app.state.approval_service = service
    app.state.recovery = RecoveryService(service)

    def get_support_workflow() -> SupportWorkflow:
        if support_workflow_factory is not None:
            return support_workflow_factory()
        settings = get_settings()
        return SupportWorkflow(
            service,
            settings.database_url,
            DeepSeekSupportAgent(DeepSeekClient(settings)),
            SimulatedDelivery(service),
        )

    def page_shell(content: str) -> str:
        return (
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>Order support</title><style>"
            "body{margin:0;background:#f3f6fb;color:#172033;font:16px/1.5 system-ui,sans-serif}"
            ".container{max-width:760px;margin:40px auto;padding:0 20px}"
            ".card{background:#fff;border:1px solid #dce3ee;border-radius:12px;"
            "padding:24px;margin:20px 0;box-shadow:0 4px 16px #1720330b}"
            "h1,h2{line-height:1.2}.muted{color:#596579}"
            "label{display:block;font-weight:600;margin:16px 0 8px}"
            "textarea{box-sizing:border-box;width:100%;min-height:110px;padding:12px;"
            "border:1px solid #aeb9ca;border-radius:8px;font:inherit;resize:vertical}"
            "button{margin-top:14px;padding:10px 16px;border:0;border-radius:8px;"
            "background:#1457c5;color:#fff;font:inherit;font-weight:600;cursor:pointer}"
            "button:hover{background:#10469e}button:disabled{opacity:.65;cursor:wait}"
            ".answer{border-left:4px solid #22845a}.answer-text{white-space:pre-wrap}"
            ".pending li{margin:8px 0}.alert{color:#a12727}"
            ".loading{display:flex;align-items:center;gap:10px;margin-top:16px;color:#45536a}"
            ".loading[hidden]{display:none}.spinner{width:18px;height:18px;border:3px solid #c9d5e7;"
            "border-top-color:#1457c5;border-radius:50%;animation:spin .8s linear infinite}"
            "@keyframes spin{to{transform:rotate(360deg)}}"
            "@media(prefers-reduced-motion:reduce){.spinner{animation-duration:2s}}"
            "</style></head><body><main class='container'>"
            f"{content}"
            "</main><script>"
            "document.addEventListener('submit',function(event){"
            "var form=event.target;"
            "if(!(form instanceof HTMLFormElement)||!form.matches('[data-loading-form]'))return;"
            "if(form.dataset.submitting==='true'){event.preventDefault();return;}"
            "form.dataset.submitting='true';"
            "var loading=form.querySelector('.loading');if(loading)loading.hidden=false;"
            "if(event.submitter instanceof HTMLButtonElement){"
            "var submitted=document.createElement('input');submitted.type='hidden';"
            "submitted.name=event.submitter.name;submitted.value=event.submitter.value;"
            "form.appendChild(submitted);event.submitter.disabled=true;}"
            "});</script></body></html>"
        )

    def request_form(request_text: str = "") -> str:
        return (
            "<section class='card'><h2>Ask about an order</h2>"
            "<p class='muted'>Enter the request and its order ID. The support workflow "
            "pauses for approval before lookup and before simulated delivery.</p>"
            "<form method='post' action='/requests' data-loading-form>"
            "<label for='request_text'>Your question</label>"
            "<textarea id='request_text' name='request_text' required "
            "placeholder='For example: Check the status of order ORDER-123 and draft a reply.'>"
            f"{html.escape(request_text)}</textarea>"
            "<button type='submit' name='action' value='support'>Start order support</button>"
            "<div class='loading' role='status' aria-live='polite' hidden>"
            "<span class='spinner' aria-hidden='true'></span>"
            "<span>Preparing the next review step...</span></div>"
            "</form></section>"
        )

    @app.post("/workflows", status_code=201)
    def start_workflow(request: WorkflowRequest) -> dict[str, Any]:
        return service.create_workflow(request.request_data, request.execution_type)

    @app.get("/workflows/{workflow_id}")
    def workflow_status(workflow_id: str) -> dict[str, Any]:
        try:
            return service.get_workflow(workflow_id)
        except ApprovalNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.get("/workflows/{workflow_id}/audit")
    def workflow_audit(workflow_id: str) -> list[dict[str, Any]]:
        try:
            service.get_workflow(workflow_id)
            return service.list_audit_events(workflow_id)
        except ApprovalNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.get("/recovery")
    def recovery_snapshot() -> dict[str, list[dict[str, Any]]]:
        return app.state.recovery.snapshot()

    @app.post("/approvals", status_code=201)
    def create_approval(request: ApprovalRequest) -> dict[str, Any]:
        try:
            return service.create_approval(**request.model_dump())
        except ApprovalError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    @app.get("/approvals")
    def list_approvals(status: str | None = None) -> list[dict[str, Any]]:
        try:
            return service.list_approvals(status)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/approvals/{approval_id}")
    def approval_detail(approval_id: str) -> dict[str, Any]:
        try:
            return service.get_approval(approval_id)
        except ApprovalNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error

    @app.post("/approvals/{approval_id}/decision")
    async def submit_decision(approval_id: str, request: Request) -> Any:
        try:
            content_type = request.headers.get("content-type", "")
            if content_type.startswith("application/json"):
                decision = DecisionRequest.model_validate(await request.json())
                is_form = False
            else:
                body = (await request.body()).decode("utf-8")
                values = {key: items[-1] for key, items in parse_qs(body).items() if items}
                decision = DecisionRequest.model_validate(values)
                is_form = True
            approval = service.get_approval(approval_id)
            result = service.decide(approval_id, **decision.model_dump())
            if is_form and approval["action_type"] == "support_action":
                support_workflow = get_support_workflow()
                resumed = support_workflow.resume(approval["workflow_id"])
                if resumed["waiting"]:
                    next_approval_id = resumed["interrupts"][0]["approval_id"]
                    return RedirectResponse(
                        f"/approvals/{next_approval_id}/review",
                        status_code=303,
                    )
                return RedirectResponse(
                    f"/workflows/{approval['workflow_id']}/result",
                    status_code=303,
                )
            return RedirectResponse("/", status_code=303) if is_form else result
        except ApprovalAlreadyDecided as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except (ApprovalNotFound, ValueError) as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.post("/requests")
    async def submit_request(request: Request) -> Any:
        body = (await request.body()).decode("utf-8")
        values = {key: items[-1].strip() for key, items in parse_qs(body).items() if items}
        request_message = values.get("request_text", "")
        action = values.get("action", "")
        if not request_message:
            raise HTTPException(status_code=400, detail="A request is required")
        if action == "support":
            order_match = ORDER_ID_PATTERN.search(request_message)
            if order_match is None:
                return HTMLResponse(
                    review_list(
                        error="Include an order ID such as ORDER-123 to start support review.",
                        request_text=request_message,
                    ),
                    status_code=400,
                )
            try:
                support_workflow = get_support_workflow()
                result = support_workflow.start(request_message, order_match.group(0).upper())
            except DeepSeekConfigurationError as error:
                return HTMLResponse(
                    review_list(error=str(error), request_text=request_message),
                    status_code=503,
                )
            if result["waiting"]:
                approval_id = result["interrupts"][0]["approval_id"]
                return RedirectResponse(f"/approvals/{approval_id}/review", status_code=303)
            return RedirectResponse(
                f"/workflows/{result['workflow']['id']}/result",
                status_code=303,
            )
        raise HTTPException(status_code=400, detail="Choose how to handle the request")

    @app.get("/", response_class=HTMLResponse)
    def review_list(error: str | None = None, request_text: str = "") -> str:
        approvals = service.list_approvals("pending")
        rows = "".join(
            (
                "<li><a href='/approvals/{id}/review'>{workflow}</a> {checkpoint} - {created}</li>"
            ).format(
                id=html.escape(item["id"]),
                workflow=html.escape(item["workflow_id"]),
                checkpoint=html.escape(item["checkpoint"]),
                created=html.escape(item["created_at"]),
            )
            for item in approvals
        )
        error_panel = f"<p role='alert'>{html.escape(error)}</p>" if error is not None else ""
        content = (
            "<h1>Human-reviewed order support</h1>"
            f"{error_panel}{request_form(request_text)}"
            "<section class='card pending'><h2>Pending approvals</h2>"
            f"<ul>{rows or '<li>No pending approvals</li>'}</ul></section>"
        )
        return page_shell(content)

    @app.get("/workflows/{workflow_id}/result", response_class=HTMLResponse)
    def workflow_result(workflow_id: str) -> str:
        try:
            workflow = service.get_workflow(workflow_id)
        except ApprovalNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        outcome = workflow["outcome"]
        reply = outcome.get("reply") if isinstance(outcome, dict) else None
        if isinstance(reply, str):
            answer_panel = (
                "<section class='card answer'><h2>Answer</h2>"
                f"<p class='muted'>Status: {html.escape(workflow['status'])}</p>"
                f"<div class='answer-text'>{html.escape(reply)}</div></section>"
            )
        else:
            answer_panel = (
                "<section class='card'><h2>Workflow result</h2>"
                f"<p>Status: {html.escape(workflow['status'])}</p>"
                f"<pre>{html.escape(str(outcome or 'No answer was produced.'))}</pre></section>"
            )
        return page_shell(
            "<h1>Order support</h1>"
            f"{answer_panel}{request_form()}"
            "<p><a href='/'>View pending approvals</a></p>"
        )

    @app.get("/approvals/{approval_id}/review", response_class=HTMLResponse)
    def review_detail(approval_id: str) -> str:
        try:
            approval = service.get_approval(approval_id)
            workflow = service.get_workflow(approval["workflow_id"])
        except ApprovalNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        payload = html.escape(str(approval["action_payload"]))
        request_data = html.escape(str(workflow["request_data"]))
        controls = ""
        if approval["status"] == "pending":
            controls = (
                f"<form method='post' action='/approvals/{approval_id}/decision' "
                "data-loading-form>"
                "<input name='reviewer_id' value='local-reviewer'>"
                "<input name='decision_note' placeholder='Optional note'>"
                "<button name='decision' value='approved'>Approve</button>"
                "<button name='decision' value='rejected'>Reject</button>"
                "<div class='loading' role='status' aria-live='polite' hidden>"
                "<span class='spinner' aria-hidden='true'></span>"
                "<span>Updating the workflow…</span></div></form>"
            )
        return page_shell(
            "<section class='card'><h1>Approval review</h1>"
            f"<p>Workflow: {html.escape(approval['workflow_id'])}</p>"
            f"<p>Checkpoint: {html.escape(approval['checkpoint'])}</p>"
            f"<p>Decision status: {html.escape(approval['status'])}</p>"
            f"<p>Reviewer: {html.escape(approval['reviewer_id'] or '—')}</p>"
            f"<h2>Original request</h2><pre>{request_data}</pre>"
            f"<h2>Proposed action</h2><pre>{payload}</pre>{controls}"
            "</section>"
        )

    return app


app = create_app()
