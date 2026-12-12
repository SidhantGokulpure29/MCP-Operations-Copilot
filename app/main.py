from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.requests import Request

from .models import ApprovalDecision, RunRequest
from .orchestrator import CopilotOrchestrator
from .storage import get_approval, get_run, init_db, list_events, list_runs
from .tools import ToolGateway


ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(title="MCP Operations Copilot", version="1.0.0")
app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")
templates = Jinja2Templates(directory=ROOT / "app" / "templates")
gateway = ToolGateway()
orchestrator = CopilotOrchestrator(gateway)


@app.on_event("startup")
async def startup() -> None:
    init_db()


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/overview")
async def overview():
    runs = list_runs(50)
    return {
        "runs": [run.model_dump() for run in runs],
        "tools": [tool.model_dump() for tool in gateway.specs()],
        "stats": {
            "runs": len(runs),
            "approvals": sum(run.approval is not None for run in runs),
            "blocked": sum(
                call.status == "blocked"
                for run in runs
                for call in run.tool_calls
            ),
            "tool_calls": sum(len(run.tool_calls) for run in runs),
        },
    }


@app.post("/api/runs")
async def create_run(request: RunRequest):
    run_id = uuid.uuid4().hex[:12]

    async def update(_run):
        return None

    asyncio.create_task(
        orchestrator.execute(
            query=request.query,
            role=request.role,
            failure_mode=request.failure_mode,
            on_update=update,
            run_id=run_id,
        )
    )
    return {"run_id": run_id}


@app.get("/api/runs/{run_id}")
async def run_detail(run_id: str):
    run = get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return {"run": run.model_dump(), "events": list_events(run_id)}


@app.post("/api/approvals/{approval_id}")
async def decide_approval(approval_id: str, decision: ApprovalDecision):
    approval = get_approval(approval_id)
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
    return (
        await orchestrator.approve(approval.run_id, approval_id, decision.approved)
    ).model_dump()


@app.get("/api/runs/{run_id}/stream")
async def stream_run(run_id: str):
    if not get_run(run_id):
        raise HTTPException(status_code=404, detail="Run not found")

    async def events():
        last_payload = ""
        while True:
            run = get_run(run_id)
            if not run:
                yield "event: error\ndata: {}\n\n"
                return
            payload = json.dumps(
                {"run": run.model_dump(), "events": list_events(run_id)},
                default=str,
            )
            if payload != last_payload:
                yield f"data: {payload}\n\n"
                last_payload = payload
            if run.status in {"complete", "failed"}:
                return
            await asyncio.sleep(0.25)

    return StreamingResponse(events(), media_type="text/event-stream")
