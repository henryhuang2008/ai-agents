"""Explicit synchronous ReAct loop over a gateway and customer-bound read tools."""

import json
from collections.abc import Callable
from hashlib import sha256
from threading import Lock
from time import perf_counter
from uuid import uuid4

from react_support.agent import prompts
from react_support.agent.grounding import TurnFacts
from react_support.agent.parser import ParsedFinal, ProtocolError, parse_response
from react_support.agent.state import ModelTrace, SessionResponse, SessionState, ToolTrace
from react_support.config import Settings
from react_support.llm.errors import GatewayError
from react_support.llm.gateway import ChatGateway
from react_support.llm.schemas import ChatMessage, ChatResult, LLMError
from react_support.rag.schemas import PolicyCitation
from react_support.services.clock import BusinessClock, SystemClock
from react_support.services.confirmations import ConfirmationService
from react_support.services.errors import ServiceError
from react_support.services.transactions import ReplacementService
from react_support.tools.registry import ToolRegistry
from react_support.tools.replacements import ReplacementTools
from react_support.tools.schemas import ToolError, ToolResult


class ReActRunner:
    def __init__(
        self,
        gateway: ChatGateway,
        tools: ToolRegistry,
        settings: Settings,
        *,
        clock: BusinessClock | None = None,
        timer: Callable[[], float] = perf_counter,
        confirmations: ConfirmationService | None = None,
    ) -> None:
        if tools.context is None:
            raise ValueError("The runner requires a registry bound to a trusted customer context.")
        self._gateway, self._tools, self._settings = gateway, tools, settings
        self._clock = clock or BusinessClock(SystemClock(), settings.timezone)
        self._timer = timer
        self._lock = Lock()
        self._allowed = tools.read_only_names()
        descriptions = tuple(tool for tool in tools.describe() if tool.name in self._allowed)
        self._system = prompts.system_prompt(descriptions)
        if len(self._system) >= settings.agent_max_history_chars:
            raise ValueError("AGENT_MAX_HISTORY_CHARS must fit the protected system/tool prompt.")
        if confirmations is not None and confirmations.context != tools.context:
            raise ValueError("Confirmation services must belong to this session customer.")
        self._confirmations = confirmations
        self._state = SessionState(
            session_id=confirmations.session_id if confirmations else uuid4().hex,
            customer_id=tools.context.customer_id,
            pending_proposal=confirmations.pending() if confirmations else None,
        )

    @property
    def state(self) -> SessionState:
        return self._state

    @property
    def prompt_fingerprint(self) -> str:
        """Version the static instructions/catalogue without exposing messages or secrets."""
        return sha256(self._system.encode("utf-8")).hexdigest()

    def handle_message(self, message: str) -> SessionResponse:
        if not self._lock.acquire(blocking=False):
            return SessionResponse(
                answer="This support session is already handling a request. Please wait.",
                status="busy",
            )
        try:
            if not isinstance(message, str) or not message.strip():
                return SessionResponse(answer=prompts.ASK_ORDER, status="clarification")
            if len(message) > self._settings.agent_max_message_chars:
                return SessionResponse(
                    answer="Please shorten the request so I can check it reliably.",
                    status="context_limit",
                )
            if self._confirmations is not None:
                try:
                    confirmation_response = self._confirmation_turn(message.strip())
                    if confirmation_response is not None:
                        return confirmation_response
                except ServiceError as exc:
                    return SessionResponse(
                        answer=exc.error.message,
                        status="tool_failure",
                        error=exc.error,
                        pending_proposal=self._state.pending_proposal,
                    )
            return self._run_turn(message.strip())
        finally:
            self._lock.release()

    def _run_turn(self, message: str) -> SessionResponse:
        settings = self._settings
        started = self._timer()
        facts = TurnFacts(self._state.customer_id, self._clock.today(), self._clock)
        self._state = SessionState(
            session_id=self._state.session_id,
            customer_id=self._state.customer_id,
            messages=self._state.messages,
            pending_proposal=self._state.pending_proposal,
        )
        trajectory: list[ChatMessage] = [ChatMessage(role="user", content=message)]
        traces: list[ToolTrace] = []
        model_traces: list[ModelTrace] = []
        repetitions: dict[str, int] = {}
        steps = repairs = 0
        repairing = False

        def finish(
            answer: str,
            status: str,
            citations: tuple[PolicyCitation, ...] = (),
            error: ToolError | None = None,
        ) -> SessionResponse:
            if (
                self._confirmations is not None
                and status == "answered"
                and answer.endswith(prompts.OFFER)
            ):
                try:
                    proposal = self._confirmations.prepare(facts)
                    self._state = self._state.model_copy(update={"pending_proposal": proposal})
                    answer = (
                        answer[: -len(prompts.OFFER)].rstrip()
                        + "\n\n"
                        + self._confirmations.describe(proposal)
                    )
                except ServiceError as exc:
                    answer, status = exc.error.message, "tool_failure"
                    error = exc.error
            if error is None and status in {"model_failure", "timeout"} and model_traces:
                failure = model_traces[-1].error
                if failure is not None:
                    error = ToolError.model_validate(failure.model_dump())
            if error is None and status == "tool_failure":
                error = facts.last_error
            history = list(self._state.messages) + [
                ChatMessage(role="user", content=message),
                ChatMessage(role="assistant", content=answer),
            ]
            # Retain whole completed turns. Current-turn observations never become
            # stale evidence in a later turn's conversation history.
            while history and _size(history) > settings.agent_max_history_chars:
                del history[:2]
            self._state = SessionState(
                session_id=self._state.session_id,
                customer_id=self._state.customer_id,
                messages=tuple(history),
                evidence=tuple(facts.citations.values()),
                pending_proposal=self._state.pending_proposal,
            )
            return SessionResponse(
                answer=answer,
                error=error,
                citations=citations,
                status=status,
                tool_trace=tuple(traces) if settings.trace_enabled else (),
                model_trace=tuple(model_traces) if settings.trace_enabled else (),
                pending_proposal=self._state.pending_proposal,
                tool_steps=steps,
                repairs=repairs,
            )

        while True:
            if self._timer() - started >= settings.agent_turn_timeout_seconds:
                return finish("The request took too long to verify. Please try again.", "timeout")
            messages = self._messages(trajectory, facts)
            if messages is None:
                return finish(
                    "There is too much information to verify in one request. Please narrow it.",
                    "context_limit",
                )
            before = self._timer()
            try:
                result = self._gateway.generate(messages)
                if not isinstance(result, ChatResult):
                    raise TypeError("Gateway must return a validated text result.")
            except GatewayError as exc:
                elapsed = max(0.0, self._timer() - before)
                model_traces.append(ModelTrace(duration_ms=elapsed * 1000, error=exc.error))
                status = "timeout" if exc.error.code == "timeout" else "model_failure"
                return finish(
                    "I couldn't complete the request right now. Please try again.", status
                )
            except Exception:
                elapsed = max(0.0, self._timer() - before)
                model_traces.append(
                    ModelTrace(
                        duration_ms=elapsed * 1000,
                        error=LLMError(
                            code="unavailable", message="The model call could not complete."
                        ),
                    )
                )
                return finish(
                    "I couldn't complete the request right now. Please try again.",
                    "model_failure",
                )
            elapsed = max(0.0, self._timer() - before)
            model_traces.append(
                ModelTrace(
                    provider=result.provider,
                    model=result.model,
                    duration_ms=elapsed * 1000,
                    usage=result.usage,
                )
            )
            if (
                elapsed > settings.agent_model_timeout_seconds
                or self._timer() - started >= settings.agent_turn_timeout_seconds
            ):
                return finish(
                    "I couldn't verify the information in time. Please try again.", "timeout"
                )
            try:
                if len(result.text) > settings.agent_max_model_output_chars:
                    raise ProtocolError("The response is too long; use the bounded text protocol.")
                parsed = parse_response(result.text, allowed_tools=self._allowed)
                if isinstance(parsed, ParsedFinal):
                    citations = facts.validate_answer(parsed.answer)
                    if parsed.answer in prompts.CLARIFICATIONS:
                        status = "clarification"
                    elif parsed.answer in {prompts.UNVERIFIED, prompts.CONFLICT, prompts.NO_POLICY}:
                        status = "insufficient_evidence"
                    elif parsed.answer == prompts.TOOL_FAILURE:
                        status = "tool_failure"
                    else:
                        status = "answered"
                    return finish(parsed.answer, status, citations)
            except ProtocolError as exc:
                # Feedback is application-owned; rejected text/private reasoning
                # is never appended to prompts, state, or traces.
                model_traces[-1] = ModelTrace.model_validate(
                    {
                        **model_traces[-1].model_dump(),
                        "protocol_error": str(exc),
                    }
                )
                if repairing or repairs >= settings.agent_max_repairs:
                    return finish(facts.fallback(), "format_error")
                repairs += 1
                repairing = True
                trajectory.append(
                    ChatMessage(
                        role="user",
                        content="Observation: "
                        + json.dumps(
                            {
                                "ok": False,
                                "error": {"code": "invalid_format_or_answer", "message": str(exc)},
                            }
                        ),
                    )
                )
                continue
            repairing = False
            if steps >= settings.max_agent_steps:
                return finish(
                    "I couldn't verify this within one request. Please narrow it.",
                    "step_limit",
                )
            fingerprint = parsed.name + json.dumps(
                parsed.arguments, sort_keys=True, ensure_ascii=False
            )
            count = repetitions.get(fingerprint, 0)
            if count >= settings.agent_max_identical_actions:
                return finish(
                    "I couldn't resolve this with the available information. Please clarify it.",
                    "step_limit",
                )
            repetitions[fingerprint] = count + 1
            steps += 1
            facts.invalidate(parsed)
            before = self._timer()
            try:
                observation = self._tools.execute(parsed.name, parsed.arguments)
                if not isinstance(observation, ToolResult):
                    raise TypeError("Tools must return an observation envelope.")
            except Exception:
                observation = ToolResult.failure(
                    ToolError(
                        code="internal_error",
                        message="The tool could not complete the request.",
                    )
                )
            elapsed = max(0.0, self._timer() - before)
            if (
                elapsed > settings.agent_tool_timeout_seconds
                or self._timer() - started >= settings.agent_turn_timeout_seconds
            ):
                observation = ToolResult.failure(
                    ToolError(
                        code="tool_timeout",
                        message="The tool result arrived too late and was discarded.",
                    )
                )
                traces.append(
                    ToolTrace(
                        tool_name=parsed.name,
                        arguments=parsed.arguments,
                        observation=observation,
                        duration_ms=elapsed * 1000,
                    )
                )
                return finish(
                    "I couldn't verify the information in time. Please try again.", "timeout"
                )
            payload = observation.model_dump_json()
            if len(payload) > settings.agent_max_observation_chars:
                observation = ToolResult.failure(
                    ToolError(
                        code="observation_too_large",
                        message="Tool data exceeded the budget. Please narrow the request.",
                    )
                )
            observation = facts.accept(parsed, observation)
            traces.append(
                ToolTrace(
                    tool_name=parsed.name,
                    arguments=parsed.arguments,
                    observation=observation,
                    duration_ms=elapsed * 1000,
                )
            )
            wrapper = {"tool": parsed.name, "result": observation.model_dump(mode="json")}
            if parsed.name == "get_order" and observation.ok:
                wrapper["safe_order_answer"] = facts.safe_order_answer()
            content = "Observation: " + json.dumps(wrapper, ensure_ascii=False)
            # Include wrapper overhead in the limit; never cut JSON or evidence.
            if len(content) > settings.agent_max_observation_chars:
                return finish(
                    "There is too much information to verify at once. Please narrow the request.",
                    "context_limit",
                )
            trajectory.extend(
                [
                    ChatMessage(
                        role="assistant",
                        content=(
                            f"Action: {parsed.name}\nAction Input: "
                            + json.dumps(parsed.arguments, ensure_ascii=False, allow_nan=False)
                        ),
                    ),
                    ChatMessage(role="user", content=content),
                ]
            )

    def _confirmation_turn(self, message: str) -> SessionResponse | None:
        """Route customer commands before generation; model output never reaches this API."""
        service = self._confirmations
        assert service is not None
        pending = service.pending()
        self._state = self._state.model_copy(update={"pending_proposal": pending})
        if message.lower().startswith("confirm "):
            confirmation = service.confirm(message)
            # A committed retry can be resolved even after pending state was cleared.
            proposal = service.proposal(confirmation.proposal_id)
            arguments = {
                "order_id": proposal.order_id,
                "item_id": proposal.item_id,
                "confirmation_id": confirmation.confirmation_id,
            }
            before = self._timer()
            observation = ReplacementTools(ReplacementService(service)).create_replacement(
                **arguments
            )
            trace = ToolTrace(
                tool_name="create_replacement",
                arguments=arguments,
                observation=observation.model_dump(mode="json"),
                duration_ms=max(0, self._timer() - before) * 1000,
            )
            if observation.ok:
                replacement = observation.data
                assert replacement is not None
                estimate = replacement.delivery_estimate
                answer = (
                    f"Simulated replacement {replacement.replacement_id} is recorded for "
                    f"order {replacement.order_id}, item {replacement.item_id}, "
                    f"quantity {replacement.quantity}. "
                    f"Estimated arrival: {estimate.earliest_date} to {estimate.latest_date}; "
                    "not guaranteed. "
                    "No real shipping or commerce request was sent."
                )
                status = "answered"
            else:
                answer, status = observation.error.message, "tool_failure"
                replacement = None
            return self._finish_confirmation(
                message,
                SessionResponse(
                    answer=answer,
                    error=observation.error,
                    status=status,
                    replacement=replacement,
                    pending_proposal=service.pending(),
                    tool_steps=1,
                    tool_trace=(trace,) if self._settings.trace_enabled else (),
                ),
            )
        if message.lower().startswith("cancel "):
            if pending is None or message.casefold() != f"cancel {pending.proposal_id}".casefold():
                raise ServiceError(
                    "proposal_inactive", "No matching pending proposal is available to cancel."
                )
            service.cancel(pending.proposal_id)
            return self._finish_confirmation(
                message, SessionResponse(answer="The simulated replacement proposal was cancelled.")
            )
        if pending is not None:
            if message.casefold().strip(".! ") in {
                "yes",
                "no",
                "ok",
                "okay",
                "confirm",
                "cancel",
                "proceed",
                "do it",
                "sure",
            }:
                return self._finish_confirmation(
                    message,
                    SessionResponse(
                        answer="Please confirm or cancel the specific proposal.\n\n"
                        + service.describe(pending),
                        status="clarification",
                        pending_proposal=pending,
                    ),
                )
            # A changed request invalidates the previous offer and confirmation.
            service.cancel(pending.proposal_id, superseded=True)
            self._state = self._state.model_copy(update={"pending_proposal": None})
        return None

    def _finish_confirmation(self, message: str, response: SessionResponse) -> SessionResponse:
        history = list(self._state.messages) + [
            ChatMessage(role="user", content=message),
            ChatMessage(role="assistant", content=response.answer),
        ]
        while history and _size(history) > self._settings.agent_max_history_chars:
            del history[:2]
        self._state = self._state.model_copy(
            update={
                "messages": tuple(history),
                "pending_proposal": response.pending_proposal,
                "evidence": (),
            }
        )
        return response

    def _messages(
        self, trajectory: list[ChatMessage], facts: TurnFacts
    ) -> list[ChatMessage] | None:
        context = {
            "customer_id": self._state.customer_id,
            "session_id": self._state.session_id,
            "request_date": facts.requested_on.isoformat(),
            "business_timezone": self._clock.timezone.key,
        }
        if self._state.pending_proposal is not None:
            proposal = self._state.pending_proposal
            context["pending_proposal"] = {
                "proposal_id": proposal.proposal_id,
                "order_id": proposal.order_id,
                "item_id": proposal.item_id,
                "expires_at": proposal.expires_at.isoformat(),
            }
        protected = [
            ChatMessage(
                role="system",
                content=self._system + "\n\nTrusted session context: " + json.dumps(context),
            ),
        ]
        history = list(self._state.messages)
        while (
            history
            and _size(protected + history + trajectory) > self._settings.agent_max_history_chars
        ):
            del history[:2]
        messages = protected + history + trajectory
        return messages if _size(messages) <= self._settings.agent_max_history_chars else None


def _size(messages: list[ChatMessage]) -> int:
    return sum(len(message.content) for message in messages)
