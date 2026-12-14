# Inspect the Staged Reasoning Workflow

The default DeepSeek profile now runs four explicit model stages. It saves public task artifacts: selected evidence, calculation instructions, Python results, verification checks, and the supported final answer. These artifacts are an auditable workflow, not a transcript of private internal model reasoning.

## Where CoT-style prompting is used

The calculation stage uses structured, text-based CoT-style prompting: the AI produces an explicit intermediate calculation plan as JSON, and Python executes it before the final answer. The plan describes operations and references to source facts or earlier calculations, with concise notes. It is not a free-form internal reasoning transcript.

The four stages themselves are a sequential workflow; their order alone does not establish CoT. The precise description is a multi-stage AI workflow with structured reasoning plans and Python calculation tools. Questions that require no numeric quantities can return an empty calculation plan. No reasoning-model selection or native thinking setting change is part of this clarification.

See [the research plan](research-plan.md#what-chain-of-thought-means-in-this-project) for the scope and the distinction from the completed A-D baseline experiment.

## Read the actual AI prompts

| Stage | Prompt file | Saved output |
| --- | --- | --- |
| 1. Evidence | [01-evidence.md](../prompts/staged/01-evidence.md) | Selected row IDs, narrative IDs, and limitations |
| 2. Calculation | [02-calculate.md](../prompts/staged/02-calculate.md) | Source-referenced arithmetic plan, executed in Python |
| 3. Verification | [03-verify.md](../prompts/staged/03-verify.md) | Named checks, evidence references, verdict, and issues |
| 4. Answer | [04-answer.md](../prompts/staged/04-answer.md) | Final numbers, citations, explanation, and limitations |

```mermaid
flowchart LR
    Evidence[Select evidence] --> Plan[Specify calculations]
    Plan --> Python[Execute referenced arithmetic]
    Python --> Verify[Check evidence and results]
    Verify -->|pass or insufficient evidence| Answer[Write supported conclusion]
    Verify -->|error or failed check| Stop[Save failure and stop]
```

Each stage has its own model request, prompt, JSON schema, and validated output. The calculation stage does not execute generated code: it accepts only `sum`, `subtract`, and `max_abs` over known source facts or earlier calculation results. Arbitrary numeric literals, unknown references, forward references, and duplicate calculation keys are rejected.

The verifier sees the original packet as well as the selected subset, so it can flag omitted adjustment rows. A `revise` verdict or failed check stops the final-answer call. Insufficient evidence may produce a qualified answer with explicit limitations. Application checks require final numbers to match executed calculations, with the source period, unit, and known citations.

## Run one inspectable example

Open `run_project.py`, set the company and question, then click **Run Python File**:

```python
TICKER = "MSFT"
QUESTION = "What was Microsoft's net cash from operating activities in fiscal year 2025?"
```

The script directly calls `execute_staged()` and loads the four Markdown prompt files. Custom questions let the calculation stage derive numeric output names; benchmark questions retain their predefined names and reference answers. A completed staged run normally makes four paid model requests; retries remain bounded and every request uses the existing shared spending ledger.

Open the Markdown path printed after `Report with prompts:` under `results/answers/`. It includes every stage's saved prompt, payload, response, source facts, Python calculations, and verification checks. The matching JSON preserves the original message strings and response metadata. Existing files can be rendered again with `report_from_file()` without model requests.

Controlled benchmark runs remain available through `experiments.freeze.freeze()`, `experiments.runner.run()`, and `experiments.report.report()`. See the Python examples in [getting started](getting-started.md#optional-controlled-benchmarks). Historical benchmark traces remain under `results/<experiment_id>/traces/`, alongside their original source snapshots.

## Baseline versus staged experiments

| Profile | Method | Full scheduled matrix |
| --- | --- | --- |
| `config/experiment.json` | Completed DeepSeek A-D checklist/tool baseline | 600 attempts |
| config/deepseek-staged.json | DeepSeek four-stage method, condition S | 150 attempts, usually 600 model requests |

The report never relabels S as an A-D condition or pools it into the original paired comparisons. Different methods have different call budgets. A single successful example proves integration, not an accuracy advantage.

## Failures and resumption

- Invalid stage schema, source IDs, or calculation references stop subsequent stages.
- Verification failures are retained as failures; the model is not silently asked again until it passes.
- A budget stop preserves the stages that completed before the stop.
- Interrupted `started` runs can reuse their checkpointed responses after the process lock is safely released. Completed and failed runs are skipped, consistent with the baseline policy.
- Changing prompts, code, inputs, or settings after freezing requires a new experiment revision. Prompt Markdown files are included in the freeze hashes.

Python verifies arithmetic and consistency with selected source values. It cannot prove that the model selected the correct financial operands or made a justified causal inference. Model verification and semantic citation support remain provisional until independently reviewed. Numerical evaluation uses held-out reference values only after execution; those reference values are never sent to the model.

## Code entry points

- `experiments/staged/workflow.py`: stage orchestration and checkpoints.
- `experiments/staged/models.py`: stage-output schemas.
- `experiments/staged/plan_executor.py`: source ID resolution and Python execution.
- `experiments/staged/prompt_loader.py`: visible prompt loading and request construction.
- `experiments/staged/trace_writer.py`: readable trace rendering.
- `experiments/runner.py`: batch scheduling and baseline/staged dispatch.

## Verification

Run uv run --extra dev pytest -q for offline checks. The DeepSeek staged profile
has been configured without making new model requests. The original baseline
remains under results/pilot-2025-v1/. Past spending stays in the shared ledger.
