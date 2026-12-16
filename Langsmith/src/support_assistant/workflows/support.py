import json
from pathlib import Path

from support_assistant.config.settings import Settings
from support_assistant.observability.redaction import redact
from support_assistant.observability.tracing import traced
from support_assistant.providers.deepseek import DeepSeekClient
from support_assistant.retrieval.index import LocalIndex
from support_assistant.tools.subscription import SyntheticTools


class SupportWorkflow:
    def __init__(
        self,
        settings: Settings,
        index: LocalIndex,
        tools: SyntheticTools,
        history_path: str | Path,
        live_generation: bool = False,
    ):
        self.settings = settings
        self.index = index
        self.tools = tools
        self.history_path = Path(history_path)
        self.history_path.mkdir(parents=True, exist_ok=True)
        self.live_generation = live_generation
        self.deepseek = DeepSeekClient(settings) if live_generation else None

    def _history_file(self, session_id: str) -> Path:
        return self.history_path / f"{session_id}.json"

    def load_history(self, session_id: str, limit: int = 6) -> list[dict]:
        path = self._history_file(session_id)
        history = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        return history[-limit:]

    def save_turn(self, session_id: str, question: str, answer: str) -> None:
        path = self._history_file(session_id)
        history = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        history.append({"question": redact(question), "answer": redact(answer)})
        path.write_text(json.dumps(history[-50:], indent=2), encoding="utf-8")

    def _tool(self, question: str, user_id: str) -> dict | None:
        lowered = question.lower()
        if not any(word in lowered for word in ("subscription", "plan", "cancellation", "ticket")):
            return None
        lookup = self.tools.lookup_subscription(user_id)
        if not lookup["ok"]:
            return lookup
        if "cancel" in lowered or "ticket" in lowered:
            ticket = self.tools.create_ticket(
                user_id,
                "Subscription assistance requested",
                idempotency_key=f"{user_id}:subscription-assistance",
            )
            return {"tool": "subscription_lookup_then_ticket", "lookup": lookup, "ticket": ticket}
        return {"tool": "subscription_lookup", "lookup": lookup}

    @traced("support_request", "chain")
    def run(self, question: str, session_id: str, user_id: str) -> dict:
        history = self.load_history(session_id)
        retrieved = self.index.search(question, limit=3)
        tool_result = self._tool(question, user_id)

        if self.live_generation:
            messages = [
                {
                    "role": "system",
                    "content": (
                        "Answer from the provided support excerpts only. Cite document IDs. "
                        "If evidence is insufficient, say you cannot verify it."
                    ),
                },
                *[
                    {"role": "user" if index % 2 == 0 else "assistant", "content": item}
                    for index, item in enumerate(
                        [turn[key] for turn in history for key in ("question", "answer")]
                    )
                ],
                {
                    "role": "user",
                    "content": (
                        f"Question: {redact(question)}\n"
                        f"Retrieved: {json.dumps(retrieved)}\n"
                        f"Tool: {json.dumps(tool_result) if tool_result else 'none'}"
                    ),
                },
            ]
            generation = self.deepseek.generate(messages)
            answer = generation["content"]
            model = generation["model"]
            usage = generation["usage"]
        else:
            if retrieved and retrieved[0]["score"] >= 0.0:
                answer = (
                    f"{retrieved[0]['excerpt']} "
                    f"Source: {retrieved[0]['document_id']} "
                    f"(policy {retrieved[0]['policy_version'] or 'n/a'})."
                )
            else:
                answer = "I cannot verify this without supporting policy evidence."
            if tool_result:
                if tool_result.get("ok") is False:
                    answer += " The account lookup returned: unknown account."
                elif "ticket" in tool_result:
                    ticket = tool_result["ticket"]["ticket"]
                    answer += f" Simulated ticket {ticket['id']} was created or reused."
                else:
                    subscription = tool_result["lookup"]["subscription"]
                    answer += f" Subscription: {subscription['plan']} ({subscription['status']})."
            model = "deterministic-local"
            usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

        answer = redact(answer)
        self.save_turn(session_id, question, answer)
        return {
            "answer": answer,
            "session_id": session_id,
            "user_id": user_id,
            "environment": self.settings.app_env,
            "retrieved": retrieved,
            "tool": tool_result,
            "model": model,
            "usage": usage,
        }
