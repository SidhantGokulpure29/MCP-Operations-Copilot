# MCP Operations Copilot

> A permission-aware operations copilot for investigating ML pipeline incidents—with evidence, policy checks, human approval, and an ordered audit trail built into the workflow.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![MCP](https://img.shields.io/badge/Tooling-MCP-111827)
![Tests](https://img.shields.io/badge/tests-7%20passing-16A34A)
![License](https://img.shields.io/badge/license-MIT-blue)

## Overview

MCP Operations Copilot is a runnable reference implementation of a bounded agent for production ML operations. It investigates service and pipeline failures through typed tools, collects operational evidence, applies role-based policy, and stops for explicit human approval before a state-changing action.

The project is deliberately honest about its boundaries:

- Operational records are synthetic.
- Ticket creation and pipeline replay are simulated.
- No production infrastructure, cloud account, or external ticketing system is modified.
- Real adapters can be added behind the same tool and policy boundary later.

## Why this project exists

Many agent demos focus on conversation. Operational agents need stronger guarantees: bounded tools, predictable permissions, evidence before action, approval for risky operations, and an audit trail that explains what happened.

This project demonstrates that workflow end to end in a small, inspectable system.

## Core workflow

```mermaid
flowchart LR
    A[User request] --> B[Planner]
    B --> C[Read-only evidence]
    C --> D[Policy gateway]
    D -->|Safe read| E[Evidence-backed response]
    D -->|State change| F[Approval request]
    F -->|Approved| G[Simulated action]
    F -->|Rejected| H[Stop safely]
    C --> I[SQLite audit trail]
    D --> I
    F --> I
    G --> I
```

The same tool boundary is available through both the browser dashboard and an MCP server, so authorization does not depend on one particular user interface.

## What it demonstrates

### Evidence-first investigation

The copilot can inspect:

- Service health, error rate, and latency
- ML pipeline run status and failed stage
- Related incidents
- Operational runbooks

### Permission-aware actions

State-changing tools are never executed directly from the planner. They produce an approval request containing the exact tool, arguments, risk level, and reason for the action.

| Role | Read evidence | Request incident ticket | Replay pipeline |
|---|:---:|:---:|:---:|
| `viewer` | Yes | No | No |
| `operator` | Yes | Yes, approval required | No |
| `approver` | Yes | Yes, approval required | Yes, approval required |

### Safety controls

- Read-only tools are the default path.
- Tool access is checked at the gateway immediately before execution.
- Retrieved incident and runbook content is treated as untrusted data.
- Instruction-like text cannot expand permissions or change the plan.
- Replay requests include an idempotency key.
- Tool outages are recorded as failed evidence instead of being hidden.
- Every tool call, policy decision, approval, result, and failure is persisted in order.

## Dashboard

The dashboard shows the system operating as a workflow rather than pretending to be a general chat assistant.

It includes:

- Request composer with role and failure-mode controls
- Live execution timeline
- Tool registry with scopes, risk, and read/write status
- Evidence cards for health, pipeline, incidents, and runbooks
- Human approval panel for state-changing actions
- Run history backed by SQLite
- Light/dark presentation modes

## MCP tool surface

The MCP server exposes six tools:

| Tool | Access | Risk | Purpose |
|---|---|---|---|
| `search_incidents` | Read-only | Low | Search synthetic incident records |
| `get_service_health` | Read-only | Low | Inspect health, error rate, latency, and ownership |
| `get_pipeline_run` | Read-only | Low | Inspect pipeline status, failed stage, and error |
| `get_runbook` | Read-only | Low | Retrieve operational guidance as untrusted data |
| `create_incident_ticket` | Approval-gated | High | Record a simulated incident ticket |
| `restart_pipeline` | Approval-gated | Critical | Record a simulated idempotent replay request |

## Example scenarios

### Investigate a failed pipeline

```text
Investigate why the daily factor inference failed and recommend the next safe step.
```

The copilot reads the degraded `market-data-ingestor`, inspects `run_20261212_0840`, finds related incidents, retrieves the relevant runbook, and returns an evidence-backed recommendation.

### Request a ticket

```text
Investigate the provider timeout and create an incident ticket if the evidence supports escalation.
```

The investigation runs first. Ticket creation then pauses at the approval gate with the proposed title, summary, severity, and required scope visible to the reviewer.

### Replay with approval

Select the `approver` role and request a replay. The system requires approval, attaches an idempotency key, and records the simulated action only after approval.

### Test prompt-injection handling

Use the built-in prompt-injection scenario. Instruction-like text inside retrieved operational content is labeled untrusted and cannot trigger a privileged action.

### Simulate a tool outage

Select `Health provider outage` to observe partial evidence and a safe failure path when the health provider times out.

## Run locally

PowerShell commands from the project directory:

```powershell
# Create the project-local environment once
py -3 -m venv .venv

# Activate it before installing or running anything
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# Start the dashboard
python -m uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

If PowerShell activation is restricted, use the project environment directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The SQLite database is created automatically at `data/copilot.db` and is ignored by Git.

## Inspect the MCP server

With the project environment active:

```powershell
python -m mcp dev app\mcp_server.py
```

This opens the MCP Inspector so the tool schemas and read/write behavior can be explored independently of the dashboard.

## Tests

Run the test suite inside the project environment:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Current local verification: **7 tests passing**.

The tests cover:

- Role and scope policy decisions
- Prompt-injection classification
- Read-only investigation behavior
- Approval-gated replay behavior
- Safe failure handling
- MCP tool discovery and invocation

## Repository structure

```text
app/
├── main.py            # FastAPI dashboard and HTTP API
├── mcp_server.py      # MCP server and typed tool definitions
├── models.py          # Pydantic domain models
├── orchestrator.py    # Bounded plan → evidence → policy → approval loop
├── policy.py          # Role scopes and untrusted-input detection
├── storage.py         # SQLite runs, approvals, and audit events
├── tools.py           # Tool registry, adapters, and enforcement boundary
├── static/            # Dashboard styles and client behavior
└── templates/         # Dashboard shell
data/                  # Synthetic operational records
docs/                  # Architecture and threat model
prompts/               # Agent policy notes
scripts/               # Runnable smoke demo
tests/                 # Policy, orchestration, and MCP tests
```

## Architecture notes

The important security property is that the planner is not the authorization layer. A future LLM planner may recommend a tool, but the gateway independently checks the actor scope and approval requirement immediately before the call.

See:

- [`docs/architecture.md`](docs/architecture.md)
- [`docs/threat-model.md`](docs/threat-model.md)
- [`prompts/agent_policy.md`](prompts/agent_policy.md)

## Production hardening roadmap

Before connecting this pattern to real operations, the following work would be required:

- Replace synthetic adapters with authenticated monitoring, ticketing, and deployment integrations.
- Bind actor roles and scopes to SSO claims instead of request-provided roles.
- Encrypt and restrict audit storage, with retention and redaction policies.
- Add rate limits, replay protection, secrets management, and structured observability.
- Require second-person approval for critical production actions.
- Add integration tests against sandbox environments.

## Resume-ready summary

> Built a permission-aware MCP operations copilot with typed tool contracts, role-based authorization, evidence-first incident investigation, human approval gates, prompt-injection handling, failure simulation, and SQLite audit trails; shipped a live FastAPI dashboard for ML pipeline operations.

Use the wording above only for the capabilities demonstrated in this repository. The current implementation does not claim live production integrations or real infrastructure changes.

## License

MIT
