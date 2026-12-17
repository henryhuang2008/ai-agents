# Reproduce the synthetic demonstrations

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). All input data is local and synthetic.

```powershell
uv sync
uv run cot-patterns build-reference --case taxi --fixture v1
uv run cot-patterns build-reference --case subway --fixture v1
uv run cot-patterns build-reference --case airline --fixture v1
uv run cot-patterns report --case taxi --fixture v1
```

References and reports work without credentials. A live method needs `DEEPSEEK_API_KEY`; configure it in the process environment or in a user-managed root `.env` file. Process environment values take precedence. Choose a model with `DEEPSEEK_MODEL` (default `deepseek-chat`). Keep `.env` private; it is ignored by Git and credentials are never written to run records.

Runs use temperature `0`, up to 1,800 output tokens per model call, eight model calls (five for self-consistency), 45,000 total tokens, and four local tool calls. Each run record saves its configured limits and tool permissions.

Example live run and report (replace the environment value locally; do not commit it):

```powershell
$env:DEEPSEEK_API_KEY = "your-key"
uv run cot-patterns run --case taxi --fixture v1 --method direct
uv run cot-patterns report --case taxi --fixture v1
```

Supported methods:

| Pattern | Case / inputs | Output and scoring |
|---|---|---|
| Direct answer | Taxi fare rows; subway timetable/closure; airline counts/notices | Case answer compared with the same deterministic reference as each case's other methods. |
| Zero-shot CoT | Taxi fare rows | Concise plan plus match count, mismatch IDs and signed cent differences. |
| Few-shot CoT | Taxi rows plus separate taxi examples | Same taxi outputs; example trips are outside the frozen scoring sample. |
| Least-to-Most | Taxi fare rows | Field identification, row totals, then mismatches; score count, IDs and signed differences. |
| Program-aided | Taxi fare rows and validated arithmetic plan | Local calculator output; same exact taxi score, with plan and tool result retained. |
| Self-consistency | Taxi fare rows; five independent samples | Three-of-five count vote; count disagreement and full mismatch-row agreement scored separately. |
| Tree of Thoughts | Subway timetable, closure, transfer rules | Candidate branches, locally checked validity, earliest scheduled arrival (ties accepted), closure explanation and evidence. |
| ReAct | Subway timetable and read-only notice/timetable lookup | Route validity and earliest arrival, closure explanation and cited fixture records; bounded lookups. |
| Plan-and-Solve | Eleven-day airline counts and coverage rules | Plan, counts, rates, shared-airport coverage and largest absolute gap; numerical reference score. |
| Chain-of-Verification | Airline counts plus dated notices | Draft, checks, local fixture verification and revision; score numbers and source-label/evidence-ID consistency. |

Airline flight-count fields are required by the Pydantic fixture model; `cancelled > scheduled` is invalid. Airport-days without scheduled departures for both the focal and comparison groups are excluded and identified in the reference.

Use `uv run cot-patterns run --help` for command options. Reports include every matching saved run, or can be limited with one or more `--run-id` arguments. Mock data is kept separate from generated outputs, which are written to `generated_outputs/references/`, `generated_outputs/runs/`, and `generated_outputs/reports/`. Run IDs identify the mock-data version and method in their record. Fixed mock data makes reference calculations repeatable, but live model responses can vary.

These are single-sample demonstrations, not comparative performance claims. Use additional frozen samples before drawing method conclusions.
