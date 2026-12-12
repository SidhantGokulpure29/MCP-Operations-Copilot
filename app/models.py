from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


Decision = Literal["allow", "deny", "require_approval"]
RunStatus = Literal["queued", "running", "awaiting_approval", "complete", "failed"]
RiskLevel = Literal["low", "medium", "high", "critical"]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ActorContext(BaseModel):
    actor_id: str = "demo-user"
    role: str = "operator"
    scopes: list[str] = Field(default_factory=list)


class PolicyDecision(BaseModel):
    decision: Decision
    reason: str
    required_scope: str | None = None
    risk: RiskLevel = "low"


class ToolSpec(BaseModel):
    name: str
    title: str
    description: str
    read_only: bool
    risk: RiskLevel
    required_scope: str
    input_schema: dict[str, Any]


class ToolCallRecord(BaseModel):
    id: str
    tool_name: str
    title: str
    status: Literal["planned", "running", "complete", "blocked", "failed"] = "planned"
    policy: PolicyDecision | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: dict[str, Any] | None = None
    started_at: str | None = None
    finished_at: str | None = None
    latency_ms: float | None = None


class ApprovalRequest(BaseModel):
    id: str
    run_id: str
    tool_name: str
    title: str
    reason: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    risk: RiskLevel = "high"
    status: Literal["pending", "approved", "rejected"] = "pending"
    created_at: str = Field(default_factory=utc_now)
    decided_at: str | None = None


class AgentRun(BaseModel):
    id: str
    query: str
    role: str
    failure_mode: str | None = None
    status: RunStatus = "queued"
    intent: str = "investigate"
    response: str = ""
    risk_summary: str = ""
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    approval: ApprovalRequest | None = None
    created_at: str = Field(default_factory=utc_now)
    updated_at: str = Field(default_factory=utc_now)
    error: str | None = None


class RunRequest(BaseModel):
    query: str = Field(min_length=3, max_length=1000)
    role: str = Field(default="operator", pattern=r"^[a-z_]+$")
    failure_mode: str | None = Field(default=None, pattern=r"^[a-z_]+$")


class ApprovalDecision(BaseModel):
    approved: bool

