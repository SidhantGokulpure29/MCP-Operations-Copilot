# Architecture

~~~text
Browser dashboard
        |
        v
FastAPI API  ----->  SQLite run + audit history
        |
        v
Copilot orchestrator
  plan -> read evidence -> policy -> approval -> action
        |
        v
Tool gateway
  schema metadata + role scopes + risk + failure handling
        |
        +--> read-only operational tools
        |      health, pipeline run, incidents, runbooks
        |
        +--> approval-gated tools
               create ticket, replay pipeline

MCP server
  exposes the same safe tool boundary to MCP hosts
~~~

The orchestrator does not treat a model or retrieved text as an authorization layer. Policy is checked at the gateway immediately before every tool call. This keeps the security property true even if a future LLM planner makes a bad recommendation.
