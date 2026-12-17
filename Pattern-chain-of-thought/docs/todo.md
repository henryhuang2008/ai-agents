# Implementation checklist

Follow [the project plan](PLAN.md) and [the folder layout](PROJECT_STRUCTURE.md). Stages 1–4 deliver the taxi demonstration. Stages 5–6 extend the same comparison format to subway routing and airline cancellations. Stage 7 packages the three cases so someone else can reproduce them.

Implementation is complete for the local workflows and reference/report paths. Live DeepSeek executions remain pending until the user supplies credentials; those runs are not represented as completed results.

## Stage 1 — Set up LangGraph and DeepSeek

- [x] Set up the Python 3.12 project with `uv`, `langgraph`, `langchain-deepseek`, and `pydantic`. Add a command line entry point that selects a case and method.
- [x] Define the shared LangGraph state for case inputs, limits, intermediate artifacts, tool results, run status, and final answer. Use Pydantic to validate inputs, outputs, and tool arguments.
- [x] Define a run record with the case and method IDs, model configuration, prompt version, final answer, relevant calculations and tool results, status, call count, token usage when available, and elapsed time.
- [x] Configure `ChatDeepSeek` with `DEEPSEEK_API_KEY` and `DEEPSEEK_MODEL` from the process environment or a user-managed `.env`, with the process environment taking precedence. Keep credentials outside run artifacts. Use the same model and supported settings within each case, and record differences in examples, call counts, and tools.
- [x] Check credentials when starting a live model run and give a clear setup message if the key is missing. Keep reference calculation and report generation available without credentials.
- [ ] Run the first live DeepSeek request once the user adds the key.
- [x] Set the call, token, and tool limits before running the comparison. Define how the runner records invalid output, tool failures, and runs that hit a limit.
- [x] Place versioned JSON mock data in `mock_data/<case>/` and generated references, run records, and reports under `generated_outputs/`. Create only the folders needed for the current stage. Load reference answers in the evaluator after runs finish.

**Done when** the CLI can run a simple LangGraph method with DeepSeek on local mock input and write a validated run record. The live run can remain pending while the user prepares the key and the local work continues.

## Stage 2 — Build the mock taxi fixture and reference answers

- [x] Define integer-cent fields for base fare, surcharges, tip, tolls, and recorded total. Use zero for an optional charge that did not apply and flag missing required values as invalid fixture records.
- [x] Create and freeze 100 mock trips with stable IDs and a mix of exact matches, recorded totals below the component sum, and recorded totals above the sum. Give the fixture a version and record the seed if generated.
- [x] Prepare separate mock rows for the few-shot example. Keep the reference match flags and differences in a separate scoring file.
- [x] Compute the sum of fare components for each trip in integer cents. Define the signed difference as recorded total minus component sum, and retain any mismatches in the sample.
- [x] Save the matching count and all mismatch IDs and signed differences. Spot-check at least one exact match, one overcount, and one undercount against the fixture.

**Done when** the versioned 100-row fixture deterministically yields the same reference answers and all six methods can use the same inputs.

## Stage 3 — Implement the six taxi comparison methods

- [x] **Direct answer.** Use one model node to request the match count and mismatch IDs and differences from the shared fixture.
- [x] **Zero-shot CoT.** Add a request for a concise calculation plan and use the same answer fields.
- [x] **Few-shot CoT.** Supply a worked example from outside the frozen sample, including an example of the signed difference and expected output format.
- [x] **Least-to-Most.** Chain nodes for identifying fare fields, calculating per-trip totals, and reporting mismatches. Pass intermediate outputs through the graph state.
- [x] **Program-aided reasoning.** Use a model node to produce a structured arithmetic plan and a tool node to validate it and execute allowed operations on the supplied fields. Record the plan, calculation output, and any tool error.
- [x] **Self-consistency.** Fan out five independent calls to the zero-shot prompt and join them at a voting node. Require three of five runs to agree on the count. Report mismatch rows only when the supporting runs agree on the full list and signed differences. Record count disagreement and row disagreement separately.
- [x] Validate all outputs against the common answer format and save every attempt with its outcome.

**Done when** all six methods produce a run record from the frozen input and the evaluator can read partial, failed, and completed outcomes.

## Stage 4 — Score and present the taxi demonstration

- [x] Score exact match count, correct mismatch IDs, and signed differences for correctly identified rows. Show missing and extra mismatch IDs. Define how the report handles a sample with zero reference mismatches.
- [x] Show success, failure, and abstention counts alongside model calls, tool calls, token usage when available, and elapsed time.
- [x] Produce a side-by-side report with the question, fixture version, reference answer, each method's result, and a representative plan or calculation where available. Label the data and findings as synthetic.
- [x] Review the report for consistent sign conventions, comparable inputs, and accurate descriptions of what each method did. Describe the one-sample results as a demonstration.

**Done when** a reader can trace each score to the frozen sample and see where each method agreed with or diverged from the reference.

## Stage 5 — Build the subway routing demonstration

- [x] Create a mock subway map, timetable, and maintenance notice with stable record IDs. Include a closed segment and at least two valid alternative routes.
- [x] Define the origin, destination, departure time and timezone, closure window, and minimum transfer times in the fixture.
- [x] Compute the earliest valid arrival from the frozen timetable and closure rules with deterministic routing. Record equivalent routes when arrivals tie.
- [x] Implement the direct answer baseline. Build a LangGraph Tree of Thoughts workflow that branches on candidate routes, checks validity, and selects an arrival. Build a ReAct graph that alternates model decisions with read-only timetable and notice tools, with an explicit lookup limit and stop condition. Live model executions remain pending credentials.
- [x] Score route validity, earliest scheduled arrival, and how clearly the answer explains its treatment of the closure. Save the route branches or lookup results needed to audit each answer.

**Done when** the report shows the reference itinerary, each method's itinerary or failure, and timetable or service-notice evidence for the score.

## Stage 6 — Build the mock airline cancellations demonstration

- [x] Write eleven days of mock scheduled and canceled flight counts by carrier and departure airport. Create dated mock notices with stable IDs. Include one plausible but unresolved explanation and one airport-day where a comparison group is absent.
- [x] Group counts by carrier group, departure airport, and day. Document the treatment of missing fields and exclude airport-days where either group lacks scheduled departures.
- [x] Compute each day's rates on shared airport coverage. Weight other airlines' rates by the focal airline's scheduled departures within each common airport. Record the focal airline's rate minus the weighted comparison rate in percentage points. Report the day or tied days with the largest absolute gap, the underlying counts, and excluded coverage.
- [x] Implement the direct answer baseline. Build Plan-and-Solve as a plan → calculate → answer graph and Chain-of-Verification as a draft → generate checks → check against fixture records → revise graph. Save the outputs of each node that are needed to understand the result. Live model executions remain pending credentials.
- [x] Score counts, rates, and dates against the numerical reference. Review each material explanatory claim for source support and label it as a documented finding, an attributed explanation, or unresolved.

**Done when** the report makes the denominator and airport coverage visible, and a reader can trace each material explanatory claim to its evidence.

## Stage 7 — Package the demonstrations

- [x] Document the local fixture locations, DeepSeek environment variables, and CLI commands for generating reference answers, running methods, and regenerating reports.
- [x] Check that each report points to the case definition, fixture version, method and model configuration, and run records used to produce it. State that rerunning a model may produce different answers even with a fixed fixture.
- [x] Add a summary mapping each pattern to its case, inputs, outputs, and scoring criteria. Use additional frozen samples or scenarios before drawing conclusions about which methods perform better.

**Done when** another reader can reproduce each comparison from its saved inputs and understand what the reported scores measure.
