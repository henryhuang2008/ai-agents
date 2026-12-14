"""Role bindings; replanning intentionally uses the planner assignment."""

import json
from dataclasses import dataclass

from pydantic import BaseModel

from plan_and_execute.agent.runtime.budget import RunBudget
from plan_and_execute.config import ROLES, ModelRole, Settings
from plan_and_execute.llm.gateway import Gateway, StructuredModel


@dataclass
class RoleModels:
    models: dict[ModelRole, StructuredModel]

    def call[T: BaseModel](
        self, role: ModelRole, schema: type[T], *, system: str, context: dict, budget: RunBudget
    ) -> T:
        user = json.dumps(context, ensure_ascii=False, default=str)
        if len(user) + len(system) > budget.settings.agent_max_context_chars:
            raise ValueError("context_limit")
        return schema.model_validate(
            self.models[role]
            .generate(schema, system=system, user=user, budget=budget, role=role)
            .model_dump()
        )

    def assignments(self):
        return {
            role: {"route": model.route, "model": model.model_id}
            for role, model in self.models.items()
        }

    def usage(self):
        return [item for model in self.models.values() for item in getattr(model, "usage", [])]


def build_role_models(settings: Settings) -> RoleModels:
    return RoleModels({role: Gateway(settings, role) for role in ROLES})
