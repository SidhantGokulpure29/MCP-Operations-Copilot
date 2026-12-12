import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.orchestrator import CopilotOrchestrator
from app.storage import init_db


async def main() -> None:
    init_db()
    copilot = CopilotOrchestrator()
    run = await copilot.execute(
        "Investigate why the daily factor inference failed and recommend the next safe step.",
        role="operator",
        failure_mode=None,
    )
    print(run.status)
    print(run.response)
    print(f"tool_calls={len(run.tool_calls)} evidence={len(run.evidence)}")


if __name__ == "__main__":
    asyncio.run(main())
