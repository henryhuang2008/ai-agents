"""Classify once, short-circuit, and route independent tasks in order."""

from routing_classification.core.config import Settings
from routing_classification.core.contracts import Model
from routing_classification.core.errors import WorkflowError
from routing_classification.core.schemas import Classification, ErrorDetail, WorkflowResult
from routing_classification.router import route


class Application:
    def __init__(self, model: Model, settings: Settings) -> None:
        self.model = model
        self.settings = settings

    def run(self, request: str) -> WorkflowResult:
        result = WorkflowResult(status="failed")
        if (
            not isinstance(request, str)
            or not request.strip()
            or len(request) > self.settings.max_input_chars
        ):
            result.error = ErrorDetail(
                code="invalid_input", message="Provide a non-empty request within the input limit."
            )
            return result
        try:
            # Validate the entire task list before any route or tool can execute.
            decision = Classification.model_validate(self.model.classify(request).model_dump())
            result.classification = decision
            if not decision.is_safe:
                result.status = "blocked"
                return result
            elif decision.outcome == "needs_clarification":
                result.status = "needs_clarification"
                return result
            elif decision.outcome == "unsupported":
                result.status = "unsupported"
                return result
            elif len(decision.tasks) > self.settings.max_tasks:
                result.status = "needs_clarification"
                result.error = ErrorDetail(
                    code="task_limit", message="Please split the request into fewer tasks."
                )
                return result

            for task in decision.tasks:
                agent = route(task, self.model, self.settings)
                result.results.append(agent.run(task.query))
            result.status = "completed"
        except WorkflowError as error:
            result.error = ErrorDetail(code=error.code, message=str(error))
        except Exception:
            result.error = ErrorDetail(
                code="execution_failure",
                message="The request could not complete; later tasks were not run.",
            )
        return result
