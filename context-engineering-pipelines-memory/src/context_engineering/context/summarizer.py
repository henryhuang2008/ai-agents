"""Rolling summaries of completed conversation prefixes, with source-event coverage."""

import json
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import Field

from context_engineering.contracts import Contract
from context_engineering.graph.state import ConversationSummary
from context_engineering.llm.deepseek import validated_json


class SummaryDraft(Contract):
    text: str = Field(min_length=1, max_length=4000)


def summarize_events(adapter, prompt, identity, previous, events, constraints, max_bytes, max_repairs):
    if not events:
        return previous
    text = previous.text
    protected = "\nCurrent explicit constraints: " + json.dumps(constraints, ensure_ascii=False)
    if len(protected.encode()) >= max_bytes:
        raise ValueError("summary budget cannot preserve explicit constraints")
    batches, batch, size = [], [], 0
    for event in events:
        item = {"sequence": event.sequence, "event_id": event.event_id, "kind": event.kind,
                "content": event.content.encode()[:1000].decode(errors="ignore"),
                "tool": event.data.get("name"), "constraints": event.data.get("constraints", [])}
        item_size = len(json.dumps(item).encode())
        if batch and size + item_size > 2500:
            batches.append(batch)
            batch, size = [], 0
        batch.append(item)
        size += item_size
    if batch:
        batches.append(batch)
    prior_first, prior_last = previous.first_sequence, previous.last_sequence
    for batch in batches:
        if hasattr(adapter, "set_context"):
            adapter.set_context(**{**adapter.context,
                "source_event_ids": [item["event_id"] for item in batch],
                "summary_coverage": [prior_first, prior_last],
                "summary_batch_coverage": [batch[0]["sequence"], batch[-1]["sequence"]]})
        messages = [
            SystemMessage(content=prompt.render({"project_name": identity.project_id})),
            HumanMessage(content=json.dumps({"previous_summary": text, "summary_events": batch,
                                           "constraints": constraints}, ensure_ascii=False)),
        ]
        draft = validated_json(adapter, messages, SummaryDraft, purpose="summary", max_repairs=max_repairs, validate=lambda _: None)
        # Source transcript is retained; this bounded text is explicitly a lossy navigation aid.
        available = max_bytes - len(protected.encode())
        text = draft.text.encode()[:available].decode(errors="ignore") + protected
        prior_first, prior_last = prior_first or batch[0]["sequence"], batch[-1]["sequence"]
    return ConversationSummary(
        text=text, first_sequence=previous.first_sequence or events[0].sequence,
        last_sequence=events[-1].sequence, prompt=prompt.reference,
    )
