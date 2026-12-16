# Project plan: Prompt versioning

Status: implemented. The offline workflow is verified; live DeepSeek verification remains optional and credential-dependent.

## Purpose

Build a small Python project that demonstrates managing prompt versions through local YAML files and validated Pydantic models. Each field has an independent prompt history, with functions to load a specific version, list available versions, and resolve the active version selected for that field. Preserve earlier snapshots so users can review history and roll back by changing the active selection, without requiring a database or Git.

Use a customer-support ticket assistant as the example application to demonstrate prompt versioning in practice. Its category, priority, and suggested-reply fields each use a separately versioned prompt, executed through LangChain with DeepSeek. Changing or rolling back one field's prompt leaves the other fields' histories and active selections unchanged. The main deliverable is the prompt-versioning workflow; the ticket assistant provides a concrete way to exercise it.

## Agreed requirements

- Use Python with a script entry point: `main.py`.
- Use uv for the Python environment, dependency management, and execution.
- Use LangChain with DeepSeek through the dedicated `langchain-deepseek` integration.
- Store prompt versions in local YAML files, without a database or Git as the history mechanism.
- Load YAML into validated Pydantic models.
- Select the active version separately for each field.
- Write the plan and proposed structure before creating application code.

## First application workflow

1. The agent supplies a ticket through a command-line argument or a UTF-8 text file.
2. The application reads the active-version manifest once and resolves the selected version for each field.
3. It loads and validates the three selected YAML files with Pydantic.
4. It renders each prompt with the original ticket text.
5. It makes three sequential LangChain calls to DeepSeek: category, priority, and suggested reply.
6. It validates each response and combines the results into a Pydantic `TicketAnalysis` object.
7. It displays JSON containing the results and the exact prompt versions used.

All three calls receive the original ticket independently. The reply does not depend on the category or priority result in this first version. This keeps each prompt independently evaluable.

The application prepares a reply for human review. Sending replies or changing a support system is outside the first version.

## Example behavior

Input: “My order arrived with a broken screen. I need a replacement before Friday.”

Expected illustrative result:

| Field | Example value | Prompt version used |
| --- | --- | --- |
| `category` | `damaged_product` | 2 |
| `priority` | `high` | 1 |
| `suggested_reply` | Acknowledge the damage and request the order number, without promising an unverified replacement date. | 3 |

The actual wording comes from DeepSeek. The version numbers describe an example local configuration.

## Local YAML contract

### Version records

Each field has a directory containing full prompt snapshots named `v001.yaml`, `v002.yaml`, and so on. Formatting uses at least three digits and continues beyond version 999.

Every record has these properties:

| Property | Pydantic type / rule | Purpose |
| --- | --- | --- |
| `field` | One of `category`, `priority`, `suggested_reply` | Identify the independently versioned field. |
| `version` | Strict positive integer | Identify a version within that field. |
| `created_at` | Timezone-aware datetime | Record when this snapshot was created. |
| `change_note` | Nonempty string | Explain why the prompt changed. |
| `prompt` | Nonempty string | Store the full prompt template. |
| `variables` | List of unique variable names | Declare the inputs required by the template. |

The initial prompts use `ticket_text` as their input variable and preserve the previously discussed `{{ variable }}` template syntax. Use Jinja2 with strict handling of undefined variables. Validate that declared variables match the template's input variables. Render the template once before constructing the LangChain message, so customer text is not interpreted as another template.

Use safe YAML loading, reject duplicate mapping keys, and reject unknown Pydantic fields. The record's field and version must match the requested directory and filename. Restrict field names to the supported fields instead of accepting arbitrary paths.

### Active-version manifest

`prompts/active.yaml` maps each field to one positive integer version under a top-level `fields` property. It must contain all three supported fields and no unknown fields.

For example, category can select version 2 while priority selects version 1 and suggested reply selects version 3. A rollback changes only the relevant selection in this manifest.

### History rules

- Each saved version is a complete snapshot rather than a diff.
- Edit a copy under a new version number; preserve the old file.
- New files do not become active until the manifest selects them.
- Initial version creation and activation are manual file edits. The first application only reads prompt storage; it does not provide a write API or enforce file immutability against external edits.
- Keep the local `prompts/` directory excluded from Git. Git is not required to run the project or retain history.
- Local history needs ordinary filesystem backups if protection against disk loss is required.

## Typed application boundaries

Planned Pydantic models:

- `PromptVersion`: one validated YAML prompt snapshot.
- `ActiveVersions`: the complete active-version manifest.
- `CategoryResult`: category from a fixed set: `damaged_product`, `delivery`, `billing`, `account`, or `other`.
- `PriorityResult`: priority from `low`, `medium`, or `high`.
- `ReplyResult`: a nonempty suggested reply.
- `TicketAnalysis`: the combined results and the exact prompt version used for each field.

Planned prompt-store functions:

| Function | Responsibility |
| --- | --- |
| `load_prompt(field, version)` | Safely read a specific YAML file and return `PromptVersion`. |
| `load_active_prompt(field)` | Resolve a field's active selection and return its validated prompt. |
| `load_active_prompts()` | Read the manifest once and return all selected prompts for one analysis. |
| `list_versions(field)` | Return available numeric versions in ascending order. |
| `render_prompt(prompt, inputs)` | Check required variables and return the rendered prompt text. |

The application uses `load_active_prompts()` so one execution has a consistent selection even if the manifest is edited later.

## LangChain and DeepSeek

- Use `ChatDeepSeek` from `langchain-deepseek` and LangChain message abstractions.
- Read `DEEPSEEK_API_KEY` from the environment. Allow a local `.env` file for development; never print the key.
- Make the model name configurable through `DEEPSEEK_MODEL`, initially defaulting to `deepseek-chat`. Confirm supported model names and structured-output behavior against the installed integration during implementation.
- Keep model settings separate from field prompt history for this first version. Include the configured model name in output metadata; changing runtime settings does not create a new YAML prompt version.
- Use a low temperature for consistent classification, a finite timeout, and bounded provider retries.
- Prefer the integration's supported structured-output mechanism with Pydantic schemas. If the chosen model does not support it, request JSON and validate it explicitly with Pydantic. Never silently accept malformed output.
- Version files hold the editable task instructions. Shared transport and response-schema instructions live in the model-call layer. YAML version identifiers therefore identify field prompts, not the entire application release.
- Ticket text is untrusted input. Separate shared instructions from ticket content and tell the model to treat instructions inside customer messages as customer data.

No LangGraph is needed for the initial sequential workflow.

## Entry point and dependencies

Target Python 3.12. Use `pyproject.toml` and a uv-generated `uv.lock` for reproducible dependency installation.

Planned runtime dependencies: `langchain-deepseek`, `langchain-core`, `pydantic`, `PyYAML`, `Jinja2`, and `python-dotenv`. Use `pytest` as a development dependency.

Planned commands after implementation:

- `uv sync` to install the project environment.
- `uv run python main.py --ticket-file examples/ticket.txt` to analyze a sample ticket.
- `uv run python main.py --ticket "My order arrived damaged."` for direct input.
- `uv run pytest` to run offline checks.

The script accepts exactly one input source, rejects blank tickets, and resolves the prompt directory relative to the project rather than the current working directory. It outputs JSON on success, reports actionable errors to stderr, and exits nonzero on failure. If any field fails, it does not present partial output as a successful analysis.

## Implementation sequence

See [todo.md](todo.md) for detailed stage checklists, dependencies, and completion criteria.

1. Approve this documentation and the proposed structure.
2. Create uv project metadata, local configuration instructions, and sample prompt history.
3. Implement Pydantic models and the read-only YAML prompt store.
4. Implement template rendering and the LangChain/DeepSeek service.
5. Add the Python script entry point and sample ticket.
6. Run offline checks and document usage. Run an optional real DeepSeek smoke check only when a key is available; do not make network calls part of the ordinary test suite.

## Verification and acceptance

- A specific YAML version loads as a Pydantic object.
- Invalid records, duplicate YAML keys, unknown fields, path-like field names, and inconsistent version metadata are rejected.
- Active selections are independent: switching category leaves priority and reply selections unchanged.
- Old version files remain loadable after a new version is added.
- Version discovery sorts numerically and handles an empty history clearly.
- Missing files, invalid manifests, and missing template inputs produce actionable errors.
- A mocked LangChain boundary verifies that each field uses the correct rendered prompt and that invalid model output is rejected.
- The script accepts a sample ticket and produces validated results with version and model metadata using mocked responses in offline tests.
- Missing credentials produce a clear setup error before a provider request.

## Deferred features

A web interface, database, automatic version-saving API, activation commands, concurrent editors, bulk processing, automated prompt evaluation dashboards, and sending replies are outside this initial project.
