# MCP Operations Copilot

MCP Operations Copilot is a portfolio-grade, permission-aware agent for production ML operations. It investigates failures through typed MCP tools, treats retrieved records as untrusted data, and requires human approval before any state-changing action.

This project is intentionally honest: the demo environment is synthetic and write actions are simulated. The system is fully runnable locally, while the design mirrors the boundaries needed before connecting real monitoring, ticketing, or deployment systems.

## What it demonstrates

- Official MCP Python SDK server exposing typed tools.
- Bounded agent loop: plan, gather evidence, apply policy, request approval, execute or stop.
- Role-based scopes for viewer, operator, and approver actors.
- Read-only-by-default tool registry with input schemas and risk metadata.
- Prompt-injection defense for untrusted incident and runbook text.
- Failure simulation for an unavailable health provider.
- Persistent SQLite runs, approvals, and ordered audit events.
- Live browser dashboard with timeline, evidence cards, tool registry, and approval gate.

## Run locally

From this folder in PowerShell:

~~~powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
~~~

Open http://127.0.0.1:8000.

If activation is blocked:

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
~~~

To inspect the MCP server with the MCP Inspector:

~~~powershell
.\.venv\Scripts\python.exe -m mcp dev app\mcp_server.py
~~~

## Demo scenarios

1. Investigate the failed daily factor inference. The copilot reads service health, pipeline status, incidents, and the relevant runbook.
2. Request an incident ticket. The read-only investigation completes, then the ticket action pauses for approval.
3. Select the approver role and ask to replay the failed run. The action is approved only after the human gate and carries an idempotency key.
4. Run the prompt-injection scenario. The malicious instruction is treated as untrusted data and cannot change the plan or permissions.
5. Select Health provider outage to observe partial evidence and a safe failure path.

## Tests

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q
~~~

## Suggested resume positioning

Only use this after reviewing the implementation and measured results:

> Built a permission-aware MCP operations copilot with typed tool contracts, role-based authorization, human approval gates, prompt-injection handling, failure simulation, and SQLite audit trails; shipped a live dashboard for evidence-first investigation of ML pipeline incidents.

Do not claim live production integrations or real infrastructure changes: this repository uses synthetic records and explicitly simulates write actions.
