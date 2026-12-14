# Conversation notes: context engineering and memory

Date: 2026-12-09 (Asia/Shanghai).

These are organized notes, not a verbatim transcript. See [conversation-transcript.md](conversation-transcript.md) for the user requests and assistant final answers, and [implementation-plan.md](implementation-plan.md) for the proposed work.

## User's objective

Understand and eventually build a practical context engineering pipeline with short-term and long-term memory, durable conversation history, checkpoints, summarization, and prompt version management.

The latest instruction is to save a plan and this conversation in the docs folder, with no application code. The user wants the plan first.

## Working architecture recommendation

- Use Python, a custom LangGraph workflow, and PostgreSQL for the first implementation.
- Use LangGraph's PostgreSQL checkpointer for recovery; do not build a parallel checkpoint implementation.
- Use structured graph state for working memory and a running conversation summary.
- Preserve original requests, responses, tool interactions, and events separately from compacted active context.
- Persist episodic, semantic, and procedural memories through an application memory interface, using LangGraph Store where suitable.
- Write application logic for when to save and retrieve lasting knowledge; storage APIs do not decide what deserves to be remembered.
- Use a summarization node before context assembly when a configured token threshold is reached.
- Version prompt templates locally with Git and pin the prompt release for each task.
- Keep GitHub optional. No remote repository or publishing was requested.
- Do not add MemGPT/Letta to the first version.

These are recommendations developed in the conversation, not claims that the user has individually approved every technology or retention policy.

## Clarifications that matter

### Memory categories

Working memory is current task state. Episodic memory records experiences; semantic memory records facts; procedural memory records methods. The last three are long-term memory categories. Checkpoints are execution recovery records, not another type of knowledge. Storage on disk does not make task state conceptually long-term memory.

### History, memory, and checkpoints

History records what was said and what tools returned. Memory captures useful knowledge selected from experiences and explicit statements. Checkpoints record execution state so the workflow can continue. They should link to shared source evidence rather than be confused with each other.

### Saving memory

The checkpointer saves supported graph state at LangGraph execution boundaries after it has been configured. Application code must still update graph state and implement the triggers, validation, provenance, conflict handling, and retrieval rules for long-term memory. A Store API can remove the need for hand-written SQL without removing those responsibilities.

### What goes into an LLM call

Select instructions, the current user request, relevant recent messages, a conversation summary, useful working state, scoped memories/documents, current evidence, available tools, and output requirements. Do not pass every database record or the raw checkpoint to the LLM.

### Startup versus resume

Application startup loads infrastructure and configuration. Resuming a thread restores its saved graph state. Starting a new task creates fresh task state and retrieves relevant durable knowledge. The application should not preload all users' memories at startup.

### Summarization

A custom LangGraph application can use a summarization node. LangChain create_agent supports a middleware alternative. Keep original history, compact only active context, preserve tool interactions and source coverage, and save the summary in checkpointed state. A summary is not automatically verified long-term knowledge.

### Prompt management

Version agent instructions, summarization, memory extraction, and task-specific templates. Record prompt release/hash, model settings, workflow/tool versions, context revisions, and execution outcome. Retain released templates so a checkpoint's prompt reference can actually be resolved later. A user message belongs in history; an application template around it belongs in prompt management.

## Evolution of the discussion

1. Real-world examples introduced the topic: Anthropic Research, MemGPT, and Generative Agents.
2. The discussion distinguished short-term working state from durable facts and experiences.
3. An early generic storage proposal included custom checkpoint records.
4. After the user asked about LangGraph checkpoints, the recommendation changed to the built-in PostgreSQL-backed checkpointer. The custom checkpoint-table idea is superseded.
5. MemGPT/Letta was considered as an optional memory manager, then excluded from the recommended initial architecture to avoid overlapping services.
6. Original user request history was identified as a separate durable record, independent of compacted model context.
7. Conversation summarization was placed in the custom graph's context-management path.
8. Context engineering expanded the scope beyond memory to include prompts, evidence, tools, output requirements, and token budgets.
9. Prompt versioning and task-level release pinning were added.
10. The user confirmed interest in planning locally rather than requiring GitHub.
11. The current request is documentation only: plan and conversation notes/transcript in docs.

## Proposed demonstration project

An incident investigation assistant diagnoses a reproducible database-connection problem in a small API service. Its first investigation produces evidence and an episode. An interrupted investigation demonstrates checkpoint recovery. A later similar incident demonstrates scoped memory retrieval across conversations.

This project is proposed, not implemented. It is not a claim of access to an existing production service.

## Limitations and corrections to keep visible

- Source pages for the initial examples could not be fetched in this session; they were discussed from published designs already known to the assistant. The source links in the transcript are references, not freshly verified evidence.
- MemGPT and Letta are related historically; the proposed architecture does not depend on their precise current API behavior.
- Checkpoints do not guarantee exactly-once external actions. Stable operation IDs, idempotency support, and reconciliation remain necessary.
- Separate history, checkpointer, and Store writes are not automatically one transaction because they share PostgreSQL.
- Restoring execution state does not establish that an old fact remains true. Refresh time-sensitive evidence.
- Prompt/context records improve traceability but do not guarantee identical model outputs on replay.
- Numeric budgets, retention policies, dependency versions, and model/provider selection remain implementation decisions.

## Current deliverables

- Architecture and phased implementation plan.
- Organized conversation notes.
- Conversation transcript containing user requests and assistant final answers; tool outputs and routine progress messages are excluded.

No application code, dependency installation, database creation, Git initialization, or GitHub upload is part of this step.
