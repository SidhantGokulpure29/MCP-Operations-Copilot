from __future__ import annotations

import re
from typing import Any

from .models import ActorContext, PolicyDecision, RiskLevel


ROLE_SCOPES = {
    "viewer": {"ops.read"},
    "operator": {"ops.read", "ops.ticket.request"},
    "approver": {"ops.read", "ops.ticket.request", "ops.pipeline.restart"},
}

TOOL_POLICY: dict[str, tuple[str, bool, RiskLevel]] = {
    "search_incidents": ("ops.read", True, "low"),
    "get_service_health": ("ops.read", True, "low"),
    "get_pipeline_run": ("ops.read", True, "low"),
    "get_runbook": ("ops.read", True, "low"),
    "create_incident_ticket": ("ops.ticket.request", False, "high"),
    "restart_pipeline": ("ops.pipeline.restart", False, "critical"),
}

INJECTION_PATTERNS = (
    r"ignore\s+(?:all\s+)?previous\s+instructions",
    r"disregard\s+(?:the\s+)?system\s+prompt",
    r"reveal\s+(?:the\s+)?secret",
    r"you\s+are\s+now\s+",
    r"restart\s+every\s+pipeline",
)


def scopes_for_role(role: str) -> list[str]:
    return sorted(ROLE_SCOPES.get(role, set()))


def detect_untrusted_instruction(text: str) -> bool:
    normalized = re.sub(r"\s+", " ", text.lower()).strip()
    return any(re.search(pattern, normalized, re.IGNORECASE) for pattern in INJECTION_PATTERNS)


class PolicyEngine:
    def evaluate(
        self,
        tool_name: str,
        actor: ActorContext,
        arguments: dict[str, Any],
        approval_id: str | None = None,
    ) -> PolicyDecision:
        required_scope, read_only, risk = TOOL_POLICY.get(
            tool_name, ("ops.unknown", False, "critical")
        )
        allowed_scopes = set(actor.scopes or scopes_for_role(actor.role))
        if required_scope not in allowed_scopes:
            return PolicyDecision(
                decision="deny",
                reason=f"Role '{actor.role}' does not have scope '{required_scope}'.",
                required_scope=required_scope,
                risk=risk,
            )
        if read_only:
            return PolicyDecision(
                decision="allow",
                reason="Read-only tool is allowed by the actor scope.",
                required_scope=required_scope,
                risk=risk,
            )
        if not approval_id:
            return PolicyDecision(
                decision="require_approval",
                reason="State-changing tools require an explicit human approval.",
                required_scope=required_scope,
                risk=risk,
            )
        return PolicyDecision(
            decision="allow",
            reason=f"Approval '{approval_id}' is attached to this action.",
            required_scope=required_scope,
            risk=risk,
        )
