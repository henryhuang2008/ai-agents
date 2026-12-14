# Project structure

The local email rewrite script follows the [integration plan](litellm-integration-plan.md).

```text
Model-Routing/
  .gitignore
  .python-version
  pyproject.toml
  uv.lock
  config.yaml
  main.py
  src/email_rewriter/
    __init__.py
    workflow.py
    core/
      __init__.py
      redaction.py
      settings.py
    integrations/
      __init__.py
      litellm_router.py
  tests/
    test_rewriter.py
    test_routing.py
  docs/
    litellm-integration-plan.md
    todo.md
    STRUCTURE.md
```

- `main.py` defines the editable `DRAFT`, runs the workflow, and displays the result.
- `core/settings.py` reads the deployment list and Router options from `config.yaml` and resolves the configured key references from the environment.
- `core/redaction.py` masks email addresses and phone numbers with Python `re`.
- `workflow.py` checks the draft, calls redaction, builds the LangChain prompt, and returns a rewrite or an unavailable status.
- `integrations/litellm_router.py` registers the configured deployments whose keys are available, calls the shared Router, and returns routing, cache hit, token usage, and estimated cost metadata.
- `tests/test_rewriter.py` covers settings, masking, prompt construction, output handling, and script behavior.
- `tests/test_routing.py` runs the real LiteLLM Router against mock HTTP responses to check the default and fallback requests.
