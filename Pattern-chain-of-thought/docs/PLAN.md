# Chain of Thought patterns project plan

Build three demonstrations using local mock datasets and real DeepSeek model calls. Start with a taxi fare audit because the answer can be checked exactly. Add subway routing to demonstrate search and tool use, then use a fictional airline disruption to demonstrate verification and uncertainty. Label the inputs and findings as synthetic throughout the reports.

The pattern set covers prompting with and without examples, decomposition, planning, repeated sampling, branching, tool use, and verification. The direct answer serves as a control. The evaluation reports the artifacts each method produces, such as calculations, citations, tool results, and verification checks.

## Technology stack

- **Runtime.** Python 3.12, `uv` for dependencies, and `argparse` for a command line entry point.
- **Workflows.** LangGraph coordinates model calls, tool calls, branches, and stop conditions. Simple prompt methods can use a single model node. Use sequences for Least-to-Most and Plan-and-Solve, fan-out and voting for Self-consistency, scored branches for Tree of Thoughts, a bounded tool loop for ReAct, and draft → check → revise for Chain-of-Verification. Keep reference calculations in plain Python and call local tools through graph nodes.
- **Model.** Use `ChatDeepSeek` from `langchain-deepseek` inside the nodes that call the model. The user will supply `DEEPSEEK_API_KEY` later in the process environment or a local `.env`. Select the model through `DEEPSEEK_MODEL`. Record the model and any supported generation settings in each run. Use one configuration for all methods within a case, with method-specific call counts and tool access recorded separately. The local reference and reporting steps work without credentials.
- **Data and reporting.** Store versioned mock fixtures in local JSON, with reference answers kept separately for scoring. Use Pydantic to validate fixture records, graph outputs, and tool arguments. Save JSON run records and generate Markdown comparisons. The only network dependency for running a case is the DeepSeek API.

Follow the [project structure](PROJECT_STRUCTURE.md) when adding files. Add folders and modules as each stage needs them, starting with the taxi case.

## Case 1 — Audit taxi fare totals

**Question.** For 100 mock taxi trips, how many recorded totals equal the sum of their recorded fare components, and which rows differ?

**Data.** Save 100 synthetic trips with stable row IDs and integer-cent amounts for the base fare, surcharges, tip, tolls, and recorded total. Include zero-value optional charges and deliberate overcounts and undercounts. Give the few-shot method separate illustrative rows. Keep mismatch labels in the scoring reference.

**Reference answer.** Sum the components for each row in plain Python. Compute the signed difference as recorded total minus computed total and record the match count and all mismatch IDs and differences.

| Method | What it does on the same 100 trips |
| --- | --- |
| Direct answer | Returns the requested counts and mismatch rows from the data provided. |
| Zero-shot CoT | Produces a brief calculation plan before answering. |
| Few-shot CoT | Uses a worked example from outside the evaluation sample before answering. |
| Least-to-Most | Answers smaller questions in order, starting with field selection, then row totals, then mismatch reporting. |
| Program-aided reasoning | Produces a calculation for a local runner to execute and reports the computed result. |
| Self-consistency | Runs the same zero-shot prompt five times independently and takes a majority vote on the matching count. Records disagreement when no answer gets a majority. Uses a representative run for mismatch rows only when the runs supporting the winning count agree on those rows and differences. |

## Case 2 — Reroute a subway trip during maintenance

**Question.** Given a simulated subway closure, an origin, a destination, and a departure time, what is the earliest valid arrival among the available routes?

**Data.** Create a fictional subway map with scheduled departures, transfer times, and a mock service notice that closes one segment during a fixed time window. Include a route that would be fastest before the closure and at least two viable alternatives. Give the notice and timetable records stable IDs for citation.

**Methods and scoring.** Tree of Thoughts generates route branches, checks each against the closure and timetable, and discards invalid branches before comparing arrival times. ReAct uses bounded local tools to look up notices, timetables, or transfer details. Compare both with the direct answer and a deterministic routing reference over the same fixture. Score route validity, scheduled arrival time, and citation support. Accept ties.

## Case 3 — Investigate a mock airline disruption

**Question.** During an eleven-day disruption, when did a fictional airline’s cancellation rate diverge most from other airlines at the same departure airports, and which explanations do the mock records support?

**Data.** Create daily scheduled and canceled flight counts by airport and fictional carrier. Include an airport-day without a comparable carrier and a dated collection of mock notices and incident summaries. Provide evidence for some explanations and leave others unresolved. Compare airports with coverage for both groups each day. Weight the comparison airlines’ cancellation rates by the focal airline’s scheduled departures for that day to control for airport mix. Report the counts and coverage alongside the rates.

**Methods and scoring.** Plan-and-Solve defines the groups, denominators, and comparison before computing the rates. Chain-of-Verification drafts an answer, generates factual questions about its claims, answers those questions from source records, and revises the answer. Check numerical results against a reference calculation and review each explanatory claim against its citation. Label findings supported by the records, explanations attributed to a source, and unresolved questions.

## Evaluation and reporting

- Use the same question, frozen mock data, answer fields, and DeepSeek model configuration within each case. Give tool-assisted methods access to the same underlying records through their local tools. Record tool permissions, model calls, token use, and elapsed time so readers can see the cost of additional steps.
- Keep reference answers separate from model inputs. Score exact answers where available, score citation support separately, and retain failures and inconclusive results. For the taxi case, report both the aggregate count and row-level accuracy so a correct count cannot hide incorrect rows.
- Publish a side-by-side report for each case with the final answers, sources, concise plans, relevant calculations or tool results, and verification outcomes. Label one-run examples as demonstrations. Use additional fixed samples or scenarios before making performance claims.

## Implementation order

1. **Workflow setup.** Define the shared LangGraph state and configure DeepSeek and Pydantic validation.
2. **Taxi fixture and comparison.** Freeze the 100 mock trips and reference answer. Run the direct answer and five reasoning methods, then generate the first report.
3. **Subway routing.** Create the mock closure and timetable, build the routing reference, and compare Tree of Thoughts with ReAct.
4. **Airline investigation.** Create the mock flight counts and notices, compute the reference rates, and compare plans and verified answers.
