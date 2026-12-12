import pytest


@pytest.mark.asyncio
async def test_mcp_tools_are_discoverable():
    from mcp import Client
    from app.mcp_server import mcp

    async with Client(mcp) as client:
        tools = await client.list_tools()
        names = {tool.name for tool in tools.tools}
        assert {"search_incidents", "get_service_health", "get_pipeline_run", "get_runbook"} <= names
        result = await client.call_tool(
            "get_service_health",
            {"service_name": "market-data-ingestor"},
        )
        payload = result.structured_content
        if "result" in payload:
            payload = payload["result"]
        assert payload["health"]["status"] == "degraded"
