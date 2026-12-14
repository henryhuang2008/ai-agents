from typing import Annotated, Any, Literal, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, ConfigDict, Field


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=1000)
    evidence_refs: list[str] = Field(min_length=1, max_length=8)


class Recommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["none", "escalate", "propose_rollback"]
    description: str = Field(min_length=1, max_length=1500)
    evidence_refs: list[str] = Field(default_factory=list, max_length=8)


class AgentReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    outcome: Literal["diagnosed", "insufficient_evidence"]
    diagnosis: str = Field(min_length=1, max_length=2000)
    confidence: Literal["low", "medium", "high"]
    findings: list[Finding] = Field(min_length=1, max_length=8)
    uncertainties: list[str] = Field(max_length=8)
    recommendation: Recommendation

    def display(self) -> str:
        lines = [self.diagnosis, f"Confidence: {self.confidence}", "", "Findings:"]
        for finding in self.findings:
            lines += [f"• {finding.summary}", "  Sources: " + ", ".join(finding.evidence_refs)]
        if self.uncertainties:
            lines += ["", "Uncertainties:"] + [f"• {text}" for text in self.uncertainties]
        lines += ["", "Recommended next step:", self.recommendation.description]
        if self.recommendation.action == "propose_rollback":
            lines += ["Approval is required. No action has been executed."]
        return "\n".join(lines)


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    steps: int
    tool_count: int
    report: dict[str, Any] | None
    approval_id: NotRequired[str]
    finish_status: NotRequired[str]
