from jinja2 import Environment, StrictUndefined, meta
from jinja2.exceptions import TemplateError

from .models import PromptVersion


ENVIRONMENT = Environment(undefined=StrictUndefined, autoescape=False)


def render_prompt(prompt: PromptVersion, inputs: dict[str, str]) -> str:
    if set(prompt.variables) != set(_declared_template_variables(prompt.prompt)):
        raise ValueError(
            "template variable mismatch: declared variables "
            f"{sorted(prompt.variables)} differ from template variables "
            f"{sorted(_declared_template_variables(prompt.prompt))}"
        )
    missing = [name for name in prompt.variables if name not in inputs]
    if missing:
        raise ValueError(f"missing template inputs: {', '.join(sorted(missing))}")
    try:
        template = ENVIRONMENT.from_string(prompt.prompt)
        return template.render(**inputs)
    except TemplateError as exc:
        raise ValueError(f"malformed Jinja2 template: {exc}") from exc


def _declared_template_variables(template_text: str) -> set[str]:
    try:
        ast = ENVIRONMENT.parse(template_text)
        return meta.find_undeclared_variables(ast)
    except TemplateError as exc:
        raise ValueError(f"malformed Jinja2 template: {exc}") from exc
