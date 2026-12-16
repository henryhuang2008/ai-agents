# Tool RAG design for retail support

## Use case

A retailer’s support team handles questions across order management, shipping, payments, and returns. A customer may ask about several systems in one message. For example, confirming that a warehouse received a return and checking when the refund will arrive require separate lookups.

Tool RAG searches the catalog of **tool definitions** before the model makes a call. In this project, BM25 searches tool names, descriptions, and example requests. DeepSeek receives the schemas for up to three matching tools. The tools themselves then fetch the order records. This keeps catalog retrieval independent of changes to order data and lets the evaluation measure how often a short list contains every tool needed to answer.

## Worked example

> Did you receive my return for ORD-1042, and when will I get my refund?

| Step | Expected behavior |
| --- | --- |
| Retrieve | The shortlist contains `get_return_status` and `get_refund_status`. |
| Select | DeepSeek asks to call both tools with `ORD-1042`. |
| Execute | The return lookup reports that return `RET-204` was received on December 9, 2026. The refund lookup reports that the refund linked to `RET-204` is pending and has no estimated issue date. |
| Answer | “We received your return on December 9. Your refund is still pending, and there’s no estimated issue date yet.” |

If an order has several returns, associate refunds with the correct return using the return ID. If the customer’s message and available records do not identify the intended return, ask which item or return they mean.

## Tool catalog

Each tool accepts an `order_id` and reads synthetic records for the first version. Describe what each tool can answer, include representative customer wording in the search catalog, and return structured results so the graph can distinguish a missing record from an unavailable service.

| Tool | Data returned | Example query |
| --- | --- | --- |
| `get_order_status` | Order state and fulfillment summary | Has my order been processed? |
| `track_shipment` | Carrier and latest tracking event | Where is my package now? |
| `get_delivery_estimate` | Estimated delivery window, when available | What day is my package expected? |
| `check_return_eligibility` | Whether items can be returned and applicable deadlines | Can I still send this back? |
| `get_return_status` | Return IDs, item references, and warehouse receipt status | Did the warehouse get my return? |
| `get_refund_status` | Refund state, linked return, amount, and estimated issue date when available | When will my refund be issued? |
| `get_payment_status` | Payment authorization or capture status | Did my payment go through? |
| `get_invoice_summary` | Invoice number, date, and total | What is my invoice number? |

## LangGraph workflow

1. **Resolve the request.** Read the current message and any order ID established earlier in the conversation. For an order-specific request with no ID, ask for it before invoking a tool.
2. **Retrieve tool schemas.** Rank catalog entries with BM25 and keep up to three relevant matches. Exclude the order ID from the search text. If the catalog has no relevant match, explain the topics the assistant can handle. Tune the cutoff on development cases and evaluate it on held-out questions.
3. **Ask DeepSeek to select tools.** Bind the retrieved schemas to a tool-capable DeepSeek chat model. The model can request multiple calls or respond with a clarification if it lacks an argument. Store the shortlist in graph state for the current request.
4. **Validate and execute.** Check each tool name against the shortlist and validate the arguments before execution. Add each result to the conversation with its call ID. Return structured failures for unknown orders, missing records, and lookup errors.
5. **Generate the answer.** Send the tool results back to DeepSeek. Allow one additional tool round within the same shortlist if the first results leave a follow-up lookup. Base the answer on the returned fields and tell the customer when a requested status or date is unavailable.

Graph state carries the conversation, resolved order ID, shortlisted tool names, and tool-round count.

## Demo starter

The root-level `main.py` will run the return-and-refund question from the worked example. It will load the DeepSeek configuration, invoke the graph once, and print the answer, shortlisted tool names, and executed tool names. The workflow and tool definitions live under `src/tool_rag/` so the starter stays focused on the example.

Once implemented, set `DEEPSEEK_API_KEY` in the environment and run `uv run python main.py` from the project root. To try another question, edit the sample question in `main.py`. The evaluation runner will invoke the graph directly with cases from `evals/cases/`.

## DeepSeek and `uv`

- Use `uv` to resolve Python dependencies, create the project environment, and run `main.py`. Configure `pyproject.toml` to install the package from `src/` so the starter can import it. Commit `uv.lock` when implementation starts.
- Use LangGraph for workflow routing and `langchain-deepseek` for the DeepSeek chat integration. Keep the model identifier configurable and verify that it supports tool calling with a live smoke test.
- Read the API credential from `DEEPSEEK_API_KEY` at runtime. Keep the credential out of committed files and demo output.
- Use DeepSeek for live requests. Keep the order, shipment, and refunds data local in synthetic fixtures so the demo does not require carrier or retailer credentials.

## Planned project structure

```text
Tool-RAG/
├── README.md
├── main.py                            # planned starter with the sample question
├── docs/
│   ├── tool-rag-design.md
│   └── todo.md
├── pyproject.toml                     # planned uv and package configuration
├── uv.lock                            # generated during implementation
├── src/tool_rag/
│   ├── __init__.py                    # package exports
│   ├── catalog/                       # tool schemas and fixture lookups
│   ├── config/                        # DeepSeek configuration
│   ├── retrieval/                     # BM25 ranking over tool metadata
│   └── workflow/                      # LangGraph state and routing
├── data/fixtures/
│   └── orders.json                    # synthetic order and related records
├── evals/
│   ├── cases/                         # questions and expected behavior
│   └── run.py                         # shortlist and all-tools comparison
└── tests/                             # workflow and tool-level tests
```

## Evaluation

Run the same questions against the shortlist workflow and a baseline that gives DeepSeek the entire catalog. Hold the model, tool behavior, fixtures, and answer instructions constant. Record retrieval and tool selection separately so a missed tool and an incorrect model choice show up as different failures.

| Case | What to verify |
| --- | --- |
| Single lookup | “Where is my package?” retrieves and calls `track_shipment` with the correct order ID. |
| Multiple lookups | The return-and-refund question retrieves, calls, and uses both required tools. |
| Similar intents | “Did you get my return?” selects return status. “Can I still return it?” selects eligibility. |
| Missing order ID | The graph asks for the ID before executing a lookup. |
| Unknown order or missing date | The answer accurately describes the missing information. |
| Out-of-scope request | The workflow avoids calling a retail tool for an unrelated question. |

Report the percentage of answerable cases where **all required tools** appear in the shortlist, the percentage with correct calls and arguments, and the percentage with answers that match the fixture facts. Compare the number of tool schemas and their serialized size per request. With eight tools, the demo can show the effect of shortlisting on context size. Use a larger catalog before drawing conclusions about latency or cost savings.
