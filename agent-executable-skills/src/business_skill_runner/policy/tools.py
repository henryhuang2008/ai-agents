"""Typed policy capabilities bound to evidence retrieved in the active MCP run."""

import json
import re

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, ConfigDict

from business_skill_runner.config import PROJECT_ROOT, ConfigurationError
from business_skill_runner.policy.checks import DEFINITIONS, evaluate
from business_skill_runner.policy.schemas import InvoiceResult, OnboardingResult, PurchaseResult, Text


class PolicyArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_ref: Text
    policy_version: Text


class PolicyTools:
    def __init__(self, connection, *, review_on=None):
        self.connection = connection
        self.review_on = review_on
        self.evaluations = []

    def evaluate(self, skill_name, evidence_ref, policy_version):
        definition = DEFINITIONS[skill_name]
        if policy_version != definition.version:
            raise ConfigurationError("Policy version differs from the registered checker.")
        skill = PROJECT_ROOT / "skills" / skill_name
        policy_id, version = definition.version.split("/")
        if (definition.version not in (skill / "SKILL.md").read_text(encoding="utf-8")
                or not re.search(re.escape(policy_id) + r".*version " + re.escape(version), (skill / "references/policy.md").read_text(encoding="utf-8"))):
            raise ConfigurationError("Skill/policy documents differ from the registered policy version.")
        snapshot = self.connection.resolve_evidence(evidence_ref)
        if snapshot["identity"]["record_type"] != definition.record_type:
            raise ConfigurationError("Evidence type does not match the requested skill.")
        data = snapshot["evidence"]
        if definition.record_type != "invoice":
            data["review_on"] = str(self.review_on or snapshot["default_review_on"])
        result = evaluate(skill_name, data)
        model = {"invoice": InvoiceResult, "supplier_application": OnboardingResult, "purchase_request": PurchaseResult}[definition.record_type]
        result = model.model_validate(result).model_dump(mode="json")
        entry = {"skill_name": skill_name, "evidence_ref": evidence_ref, "review_on": data.get("review_on"), "result": result}
        self.evaluations.append(json.loads(json.dumps(entry)))
        return result

    def as_tools(self):
        tools = []
        for definition in DEFINITIONS.values():
            def invoke(evidence_ref: str, policy_version: str, *, _name=definition.name):
                return self.evaluate(_name, evidence_ref, policy_version)
            tools.append(StructuredTool.from_function(
                func=invoke, name=definition.evaluator, args_schema=PolicyArguments,
                description=f"Apply {definition.version} for {definition.name} to an evidence_ref successfully retrieved in this run. Returns the authoritative review recommendation.",
            ))
        return tools
