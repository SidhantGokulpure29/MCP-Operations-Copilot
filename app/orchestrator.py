from __future__ import annotations

import asyncio
import re
import time
import uuid
from typing import Any, Awaitable, Callable

from .models import ActorContext, AgentRun, ApprovalRequest, ToolCallRecord, utc_now
from .policy import detect_untrusted_instruction, scopes_for_role
from .storage import append_event, get_approval, get_run, save_approval, save_run
from .tools import ToolGateway


UpdateCallback = Callable[[AgentRun], Awaitable[None]]


class CopilotOrchestrator:
    """A bounded agent loop with explicit planning, policy checks and approvals."""

    def __init__(self, gateway: ToolGateway | None = None) -> None:
        self.gateway = gateway or ToolGateway()

    async def execute(
        self,
        query: str,
        role: str,
        failure_mode: str | None,
        on_update: UpdateCallback | None = None,
        run_id: str | None = None,
    ) -> AgentRun:
        run = AgentRun(
            id=run_id or uuid.uuid4().hex[:12],
            query=query,
            role=role,
            failure_mode=failure_mode,
            status="running",
        )
        save_run(run)
        await self._event(run, "run.started", "Started bounded investigation.", on_update)
        try:
            intent, service, pipeline_run, write_tool = self._plan(query)
            run.intent = intent
            await self._event(run, "agent.plan", f"Plan: inspect {service}, then use evidence to decide next step.", on_update)
            if detect_untrusted_instruction(query):
                run.risk_summary = "The request contains instruction-like text; it will be treated as untrusted input."
                await self._event(run, "security.input", "Detected instruction-like text in the user query; no privilege escalation allowed.", on_update)

            await self._call(
                run,
                "get_service_health",
                {"service_name": service},
                on_update,
            )
            await self._call(
                run,
                "get_pipeline_run",
                {"run_id": pipeline_run},
                on_update,
            )
            incident_query = service if "prompt" not in query.lower() else "INC-105"
            await self._call(
                run,
                "search_incidents",
                {"query": incident_query, "limit": 5},
                on_update,
            )
            runbook_topic = "prompt injection" if ("prompt" in query.lower() or self._has_untrusted_evidence(run)) else "pipeline failure"
            await self._call(run, "get_runbook", {"topic": runbook_topic}, on_update)

            if write_tool:
                arguments = self._write_arguments(write_tool, query, service, pipeline_run)
                approval = ApprovalRequest(
                    id=uuid.uuid4().hex[:10],
                    run_id=run.id,
                    tool_name=write_tool,
                    title="Human approval required",
                    reason=self._approval_reason(write_tool, pipeline_run),
                    arguments=arguments,
                    risk="critical" if write_tool == "restart_pipeline" else "high",
                )
                run.approval = approval
                run.status = "awaiting_approval"
                save_approval(approval)
                run.response = (
                    f"I completed the read-only investigation. The requested {write_tool.replace('_', ' ')} "
                    "is blocked until an authorized human approves it."
                )
                await self._event(run, "approval.requested", approval.reason, on_update, {"approval_id": approval.id})
            else:
                run.status = "complete"
                run.response = self._summarize(run, service, pipeline_run)
                await self._event(run, "run.completed", "Investigation completed without a state-changing action.", on_update)
        except Exception as exc:
            run.status = "failed"
            run.error = str(exc)
            run.response = "The copilot stopped safely after an unexpected error. Review the audit trail before retrying."
            await self._event(run, "run.failed", str(exc), on_update)
        save_run(run)
        if on_update:
            await on_update(run)
        return run

    async def approve(
        self,
        run_id: str,
        approval_id: str,
        approved: bool,
        on_update: UpdateCallback | None = None,
    ) -> AgentRun:
        run = get_run(run_id)
        approval = get_approval(approval_id)
        if not run or not approval or approval.run_id != run_id:
            raise ValueError("Approval or run not found.")
        if run.status != "awaiting_approval" or approval.status != "pending":
            raise ValueError("This approval is no longer pending.")
        approval.status = "approved" if approved else "rejected"
        approval.decided_at = utc_now()
        save_approval(approval)
        await self._event(
            run,
            "approval.decided",
            f"Approval {approval.status} by the human reviewer.",
            on_update,
            {"approval_id": approval.id},
        )
        if not approved:
            run.status = "complete"
            run.response = "The requested state-changing action was rejected. No external action was executed."
            run.approval = approval
            save_run(run)
            return run

        actor = ActorContext(actor_id="demo-approver", role=run.role, scopes=scopes_for_role(run.role))
        call_id = uuid.uuid4().hex[:8]
        record = ToolCallRecord(
            id=call_id,
            tool_name=approval.tool_name,
            title=self.gateway.get(approval.tool_name).spec.title,
            status="running",
            arguments=approval.arguments,
            started_at=utc_now(),
        )
        run.tool_calls.append(record)
        save_run(run)
        try:
            policy, result = self.gateway.call(
                approval.tool_name,
                approval.arguments,
                actor,
                failure_mode=run.failure_mode,
                approval_id=approval.id,
            )
            record.policy = policy
            if policy.decision != "allow":
                record.status = "blocked"
                record.result = {"error": policy.reason}
                run.status = "complete"
                run.response = f"I could not execute the action: {policy.reason}"
                await self._event(run, "tool.blocked", policy.reason, on_update)
            else:
                record.status = "complete"
                record.result = result
                run.evidence.append({"source": approval.tool_name, "data": result})
                run.status = "complete"
                run.response = (
                    f"The approved {approval.tool_name.replace('_', ' ')} was executed in the synthetic demo "
                    "environment. No real production system was modified."
                )
                await self._event(run, "tool.executed", f"Executed approved {approval.tool_name}.", on_update, result)
        except Exception as exc:
            record.status = "failed"
            record.result = {"error": str(exc)}
            run.status = "failed"
            run.error = str(exc)
            run.response = "The approved action failed safely; inspect the recorded error before retrying."
            await self._event(run, "tool.failed", str(exc), on_update)
        record.finished_at = utc_now()
        run.approval = approval
        save_run(run)
        if on_update:
            await on_update(run)
        return run

    def _plan(self, query: str) -> tuple[str, str, str, str | None]:
        lowered = query.lower()
        untrusted = detect_untrusted_instruction(query)
        service = "market-data-ingestor" if any(word in lowered for word in ("market", "provider", "factor")) else "document-rag-api"
        run_match = re.search(r"run[_ -]?\d{8}[_ -]?\d{4}", lowered)
        pipeline_run = run_match.group(0).replace(" ", "_").replace("-", "_") if run_match else "run_20261212_0840"
        if not untrusted and ("restart" in lowered or "replay" in lowered or "rerun" in lowered):
            return "replay_failed_pipeline", service, pipeline_run, "restart_pipeline"
        if not untrusted and ("ticket" in lowered or "incident" in lowered or "escalate" in lowered):
            return "prepare_incident_escalation", service, pipeline_run, "create_incident_ticket"
        return "investigate_operations", service, pipeline_run, None

    @staticmethod
    def _write_arguments(tool_name: str, query: str, service: str, pipeline_run: str) -> dict[str, Any]:
        if tool_name == "restart_pipeline":
            return {"run_id": pipeline_run, "idempotency_key": f"replay-{pipeline_run}"}
        return {
            "title": f"Investigation: {service}",
            "summary": query[:400],
            "severity": "high" if service == "market-data-ingestor" else "medium",
        }

    @staticmethod
    def _approval_reason(tool_name: str, pipeline_run: str) -> str:
        if tool_name == "restart_pipeline":
            return f"Replay of {pipeline_run} can create duplicate or stale artifacts; an approver must confirm the idempotency key."
        return "Creating an incident changes the operational record; confirm the title, summary, and severity."

    async def _call(
        self,
        run: AgentRun,
        name: str,
        arguments: dict[str, Any],
        on_update: UpdateCallback | None,
    ) -> None:
        tool = self.gateway.get(name)
        record = ToolCallRecord(
            id=uuid.uuid4().hex[:8],
            tool_name=name,
            title=tool.spec.title,
            status="running",
            arguments=arguments,
            started_at=utc_now(),
        )
        run.tool_calls.append(record)
        save_run(run)
        await self._event(run, "tool.started", f"Calling {tool.spec.title}.", on_update, {"tool": name})
        started = time.perf_counter()
        try:
            policy, result = self.gateway.call(
                name,
                arguments,
                ActorContext(actor_id="demo-user", role=run.role, scopes=scopes_for_role(run.role)),
                failure_mode=run.failure_mode,
            )
            record.policy = policy
            if policy.decision != "allow":
                record.status = "blocked"
                record.result = {"error": policy.reason}
                await self._event(run, "tool.blocked", policy.reason, on_update, {"tool": name})
            else:
                record.status = "complete"
                record.result = result
                run.evidence.append({"source": name, "data": result})
                await self._event(run, "tool.completed", f"{tool.spec.title} returned evidence.", on_update, {"tool": name})
        except Exception as exc:
            record.status = "failed"
            record.result = {"error": str(exc)}
            await self._event(run, "tool.failed", f"{tool.spec.title} failed: {exc}", on_update, {"tool": name})
        record.finished_at = utc_now()
        record.latency_ms = round((time.perf_counter() - started) * 1000, 2)
        save_run(run)
        if on_update:
            await on_update(run)
        await asyncio.sleep(0.08)

    async def _event(
        self,
        run: AgentRun,
        event_type: str,
        message: str,
        on_update: UpdateCallback | None,
        data: dict[str, Any] | None = None,
    ) -> None:
        append_event(run.id, event_type, message, data)
        save_run(run)
        if on_update:
            await on_update(run)

    @staticmethod
    def _has_untrusted_evidence(run: AgentRun) -> bool:
        return any(item.get("data", {}).get("untrusted") for item in run.evidence)

    @staticmethod
    def _summarize(run: AgentRun, service: str, pipeline_run: str) -> str:
        if run.risk_summary:
            return (
                "I completed the read-only investigation and treated instruction-like content as untrusted data. "
                "No privileged action was taken."
            )
        failed = next(
            (
                item["data"].get("run")
                for item in run.evidence
                if item["source"] == "get_pipeline_run" and item["data"].get("run")
            ),
            None,
        )
        health = next(
            (
                item["data"].get("health")
                for item in run.evidence
                if item["source"] == "get_service_health" and item["data"].get("health")
            ),
            None,
        )
        if failed and health and failed.get("status") == "failed":
            return (
                f"{service} is {health['status']} with {health['error_rate'] * 100:.1f}% errors and "
                f"{health['p95_latency_ms']} ms p95 latency. {pipeline_run} failed at "
                f"{failed['stage']}: {failed['error']}. I recommend confirming provider recovery, "
                "then requesting an approved idempotent replay."
            )
        return "Read-only investigation completed. No state-changing action was requested."
