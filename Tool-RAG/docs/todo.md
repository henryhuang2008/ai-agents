# Tool RAG implementation checklist

The first milestone is a live DeepSeek demo that starts at the root-level `main.py` and uses LangGraph to answer a sample retail support question from synthetic order records. Use the [design and evaluation plan](tool-rag-design.md) for the tool catalog, worked example, and project layout.

## Stage 0. Design and scaffold

- [x] Document the return-and-refund use case and the LangGraph workflow.
- [x] Create the directories for Python source, fixtures, evaluation cases, and tests.
- [x] Record the evaluation plan and the conditions for testing hybrid retrieval.

**Done when** the README links to both the design and this checklist.

## Stage 1. Set up Python, `uv`, and DeepSeek

- [x] Define the supported Python version and dependencies in `pyproject.toml`. Configure the `src/` package layout so `main.py` can import `tool_rag`. Generate `uv.lock` and verify that `uv sync` can recreate the environment.
- [x] Configure `langchain-deepseek` to read `DEEPSEEK_API_KEY` and use a configurable model ID, such as through `DEEPSEEK_MODEL`.
- [x] Once the API key is available, run a live smoke test. Confirm that the configured model returns a structured tool call with valid arguments and accepts the corresponding tool result.

**Done when** a clean environment can be recreated from the lockfile and the DeepSeek tool-call round trip succeeds. Work on fixtures and retrieval can continue while the key is pending.

## Stage 2. Define tool contracts and fixture data

- [x] Define the eight read-only tools listed in the design. Give each a stable name, an `order_id` argument, a description, and representative customer questions.
- [x] Create synthetic records for `ORD-1042` and additional examples that cover a delivered order, a shipment in transit, and an order with multiple returns.
- [x] Link refund records to the matching return IDs. Represent unknown orders, absent records, and unavailable dates distinctly in tool results.
- [x] Write development and held-out evaluation cases with the expected tools, arguments, and answer facts. Include paraphrases, overlapping intents, and out-of-scope requests.

**Done when** both lookups for `ORD-1042` resolve to the same return, and the fixtures distinguish a known pending refund from a missing refund record.

## Stage 3. Implement BM25 tool retrieval

- [x] Index tool names, descriptions, and example requests. Keep order IDs out of the search text while preserving them for tool arguments.
- [x] Rank candidates and return up to three matching tool names. Use development cases to tune when to return an empty shortlist.
- [x] Check the ranking before involving DeepSeek. Cover exact terms, realistic paraphrases, similar tools, and questions that need two lookups.

**Done when** the worked example retrieves `get_return_status` and `get_refund_status` together, and a question with no relevant match returns an empty shortlist.

## Stage 4. Wire up LangGraph

- [x] Define graph state for messages, the resolved order ID, the current shortlist, and the number of tool rounds.
- [x] Route requests through retrieval, DeepSeek tool selection, validated execution, and answer generation. Ask for the order ID when it is required and missing.
- [x] Pass only the shortlisted schemas to DeepSeek. Reject tool names outside the shortlist and validate arguments before executing calls.
- [x] Return each tool result with its call ID. Allow up to one follow-up tool round within the same shortlist, then generate the final answer from available results.
- [x] Handle empty shortlists, unknown orders, failed lookups, and ambiguous returns. Preserve useful results from other calls if one lookup fails.

**Done when** the worked example executes both calls with `ORD-1042`, pairs their results correctly, and reports the known return status without inventing a refund date.

## Stage 5. Run the demo from `main.py`

- [x] Create `main.py` at the project root. Put the `ORD-1042` return-and-refund question in the file and invoke the LangGraph workflow once with the live DeepSeek model.
- [x] Print the answer, retrieved tool names, and executed tool names. Keep credentials out of the output.
- [x] Document `uv run python main.py` in the README and explain where to edit the sample question. Run the worked example and verify the missing-order-ID and unknown-order paths through the graph.

**Done when** someone with a clean checkout and a DeepSeek key can run `uv run python main.py` and see the sample answer and which tools ran.

## Stage 6. Compare retrieval with the all-tools baseline

- [x] Run the held-out cases through both workflows with the same DeepSeek model, fixtures, and answer instructions.
- [x] Measure how often **all required tools** appear in the shortlist, how often the tool names and arguments are correct, and how often final answers match the fixture facts.
- [x] Compare tool-schema payload size per request. Record retrieval and end-to-end latency separately if latency is part of the decision.
- [x] Review failed cases by cause. Identify tools omitted during retrieval, incorrect tool choices or arguments, and answers unsupported by the tool results.

**Done when** the evaluation shows where shortlisting saves context and which errors, if any, are attributable to BM25.

## Stage 7. Evaluate hybrid retrieval if BM25 misses required tools

- [x] Review BM25 misses for realistic paraphrases such as “Has the money gone back onto my card?” and questions that mention two intents. Update incomplete catalog descriptions based on development cases.
- [x] BM25 retained: no recurring vocabulary misses were observed in development or held-out cases, so embeddings and RRF are not needed.
- [x] The decision keeps the top-three shortlist and tuned cutoff: it has 100% held-out recall, no exact-term or out-of-scope regressions in the included cases.
- [x] Record the decision and supporting metrics. Hybrid retrieval is not adopted because the BM25 baseline currently meets coverage without extra latency or dependency cost.

**Done when** the evaluation supports either retaining BM25 or adopting hybrid retrieval. Run this stage after the first demo if the baseline evaluation shows recurring misses.
