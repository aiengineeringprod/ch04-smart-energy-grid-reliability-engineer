# Architecture

Modular monolith: one FastAPI service, one LangGraph workflow module, one MCP server process, one React SPA behind nginx, and PostgreSQL with pgvector as the single source of truth. No Redis, Kafka or Kubernetes.

## Containers

```mermaid
flowchart LR
  user([Operator / supervisor / admin]) --> web[web: nginx + React SPA<br/>:3004]
  web -- "/api (prefix stripped)" --> api[api: FastAPI + LangGraph<br/>:8004]
  web -- "/docs, /openapi.json" --> api
  agent([MCP client / agent]) --> mcp[mcp: FastMCP gateway<br/>:9004]
  mcp -- "verify bearer, then call_tool" --> registry[(Tool allowlist<br/>7 tools)]
  api --> registry
  api --> pg[(PostgreSQL 16 + pgvector<br/>:5504)]
  mcp --> pg
  api -. optional .-> aoai[Azure OpenAI embeddings<br/>not exercised]
  api --> cmms[Simulated CMMS adapter<br/>ledger table only]
```

## Backend modules

```mermaid
flowchart TB
  subgraph api[app/api - routers, one per resource]
    r1[incidents / workflows / assets / forecasts]
    r2[work_orders / approvals / audit / ops]
    r3[telemetry / ingestion / meta / auth / health]
  end
  subgraph core[app/core]
    sec[security: JWT, Principal]
    pol[policy: role to permission, PolicyEngine]
    guard[guard.authorize: denials audited]
    aud[audit: hash chain, advisory lock]
    idem[idempotency]
  end
  subgraph agents[app/agents - one file per agent]
    a1[signal_quality] --> a2[load_forecast] --> a3[asset_health] --> a4[incident_diagnosis] --> a5[mitigation_planner]
    a6[work_order]
  end
  wf[workflows/incident_graph.py<br/>LangGraph StateGraph] --> agents
  wr[workflows/runner.py<br/>persisted transitions, pause, cancel, timeout] --> wf
  tools[tools/registry.py<br/>allowlist, schema, authorize, timeout] --> agents
  mcpsrv[mcp_server/tools/*.py] --> tools
  api --> core
  api --> wr
  svc[services/*] --> pg[(db/models.py + repositories)]
  ing[ingestion/pipeline.py<br/>LangChain splitter, quarantine, pgvector]
  api --> ing
```

## Incident diagnosis sequence

```mermaid
sequenceDiagram
  autonumber
  actor Op as Operator (UI)
  participant API as api
  participant RUN as workflow runner
  participant G as LangGraph nodes
  participant DB as PostgreSQL
  Op->>API: POST /v1/incidents/diagnose {feeder}
  API->>API: authorize incident:diagnose (audit allow)
  API->>RUN: create workflow_run (created)
  loop each node: quality, context, forecast, health, diagnose, mitigate, finalize
    RUN->>DB: SELECT ... FOR UPDATE, honor cancel/pause
    RUN->>G: run node with validated input
    G-->>RUN: typed output (Pydantic)
    RUN->>DB: workflow_transition + step status
  end
  G->>DB: Incident, MitigationProposal rows, audit event
  API-->>Op: 201 incident (awaiting_review), or 202 when start_paused
  Op->>API: POST /v1/incidents/{id}/mitigations (idempotent)
  Op->>API: POST /v1/work-orders/drafts (Idempotency-Key)
```

## Approval and execution sequence

```mermaid
sequenceDiagram
  autonumber
  actor Req as Operator (requester)
  actor Sup as Supervisor (different person)
  participant API as api
  participant DB as PostgreSQL
  participant CMMS as Simulated CMMS
  Req->>API: create draft work order
  API->>DB: work_order pending_approval, approval (params_hash)
  Sup->>API: POST /v1/approvals/{id}/decision approve
  API->>API: separation of duties check (403 if same subject)
  API->>API: params_hash still matches? else 409
  API->>DB: token_hash stored; token returned once
  Sup->>API: POST /v1/work-orders/{id}/execute {approval_token}
  API->>DB: token consumed, status executing
  API->>CMMS: submit (timeout -> unknown_outcome, no retry)
  CMMS-->>API: ack or rejection
  API->>DB: succeeded / failed / unknown_outcome + audit event
```

## Data model (key tables)

```mermaid
erDiagram
  SUBSTATION ||--o{ FEEDER : has
  FEEDER ||--o{ GRID_ASSET : serves
  GRID_ASSET ||--o{ TELEMETRY_SAMPLE : reports
  GRID_ASSET ||--o{ ALARM : raises
  GRID_ASSET ||--o{ MAINTENANCE_RECORD : has
  FEEDER ||--o{ FORECAST : forecast
  WORKFLOW_RUN ||--o{ WORKFLOW_TRANSITION : records
  WORKFLOW_RUN ||--o| INCIDENT : produces
  INCIDENT ||--o{ MITIGATION_PROPOSAL : proposes
  MITIGATION_PROPOSAL ||--o| WORK_ORDER : drafts
  WORK_ORDER ||--o{ WORK_ORDER_EVENT : history
  WORK_ORDER ||--o| APPROVAL : needs
  WORK_ORDER ||--o| ADAPTER_LEDGER : submits
  DOCUMENT_CHUNK }o--|| INGESTION_JOB : written_by
  AUDIT_EVENT }o--|| INCIDENT : references
```

Every tenant-owned table carries `tenant_id`. `audit_events` has an `AFTER UPDATE OR DELETE` trigger that raises an exception (Alembic revision `28e6304f4d9a`). `document_chunks.embedding` is `vector(256)` with an HNSW cosine index.

## Design choices

- **Workflow durability** is provided by `workflow_runs` and `workflow_transitions` rows written by the runner. A LangGraph PostgreSQL checkpointer is available behind `FEATURE_LANGGRAPH_CHECKPOINTS` (off by default). See `docs/feature-flags.md` and `docs/build-log.md`.
- **Agents do not call each other directly.** The orchestrator passes typed state; each agent file exposes one function and one output model.
- **Tools are the only path to side effects.** Agents and MCP clients go through `tools/registry.py`, which checks the allowlist, validates input, authorizes, and applies a timeout.
- **Explainability:** health scores are sums of named factors; hypotheses carry evidence references with observation windows and topology version.
