# API reference

Generated from the live OpenAPI document (`Smart Energy Grid Reliability Engineer API` v1.0.0, `/openapi.json`). Interactive Swagger UI: `http://localhost:3004/docs` (proxied from the API at `/docs`). Re-generate after changing a route; the contract test in `backend/tests/contract/` fails if the schema drifts from its snapshot.

## Conventions

- Base path: `/api` through the web container, or `http://localhost:8004` directly. Examples below use `http://localhost:3004/api`.
- Authentication: `Authorization: Bearer <token>`. Obtain a demo token with `POST /v1/auth/dev-token` (demo issuer, refused when `APP_ENV=production`). Health and metrics endpoints are unauthenticated.
- Tenant isolation: every query is scoped to the token's tenant. A resource in another tenant returns `404`, not `403`.
- Mutations are checked by the policy engine (role to permission). Read-only mode (emergency stop) rejects mutations with `403`.
- Mutating calls that create work take an `Idempotency-Key` header. The same key with the same body replays the stored response; the same key with a different body returns `409`.
- Errors are RFC 7807 `application/problem+json` with `type`, `title`, `status`, `code` and `correlation_id`. Stack traces are never returned.
- Rate limit: 600 requests per minute per process (in memory); exceeding it returns `429`.

## Endpoints

### `GET /v1/approvals`

**List approval requests (paged)**  
Tag: Approvals · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `limit` | query | no | integer |
| `offset` | query | no | integer |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/approvals" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/approvals/{approval_id}`

**Get one approval**  
Tag: Approvals · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `approval_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/approvals/<approval_id>" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/approvals/{approval_id}/decision`

**Approve or reject a work-order execution request (supervisor)**  
Tag: Approvals · Auth: Bearer

Separation of duties: the requester cannot decide. Approval issues a single-use token shown once.

| Parameter | In | Required | Type |
|---|---|---|---|
| `approval_id` | path | yes | string |

Request body: `ApprovalDecisionIn`

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/approvals/<approval_id>/decision" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `GET /v1/assets`

**List grid assets (paged, tenant-scoped)**  
Tag: Assets · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `feeder_code` | query | no | string | null |
| `limit` | query | no | integer |
| `offset` | query | no | integer |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/assets" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/assets/{asset_code}/health`

**Explainable asset health score with contributing factors**  
Tag: Assets · Auth: Bearer

Combines condition index, age, maintenance recency, failure history and a thermal anomaly z-score. Confidence is capped to low when telemetry is stale.

| Parameter | In | Required | Type |
|---|---|---|---|
| `asset_code` | path | yes | string |
| `as_of` | query | no | string | null |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/assets/<asset_code>/health" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/audit/events`

**Tenant audit events (paged)**  
Tag: Audit · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `limit` | query | no | integer |
| `offset` | query | no | integer |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/audit/events" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/audit/incidents/{incident_id}`

**Audit trail for one incident with chain verification**  
Tag: Audit · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `incident_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/audit/incidents/<incident_id>" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/auth/dev-token`

**Issue a DEMO bearer token (dev issuer, refused in production)**  
Tag: Auth · Auth: none

Issues an HS256 token signed with the demo secret for a synthetic tenant. Production deployments validate OIDC RS256 tokens and return 403 here.

Request body: `DevTokenIn`

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 403 | Dev issuer disabled in production |
| 422 | Validation Error |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/auth/dev-token" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `GET /v1/feeders`

**List feeders with operating constraints**  
Tag: Assets · Auth: Bearer

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/feeders" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/forecasts`

**Forecast feeder load with P10/P50/P90 bands and backtest metrics**  
Tag: Forecasts · Auth: Bearer

Hour-of-day profile model over 14 days of telemetry. Metrics compare the model with a seasonal-naive baseline on the last 24 hours (MAE and MAPE).

Request body: `ForecastIn`

| Status | Meaning |
|---|---|
| 201 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Insufficient history or invalid horizon |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/forecasts" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `GET /v1/health/live`

**Liveness probe**  
Tag: Health · Auth: none

| Status | Meaning |
|---|---|
| 200 | Process is up |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/health/live"
```

### `GET /v1/health/ready`

**Readiness probe (database and pgvector)**  
Tag: Health · Auth: none

| Status | Meaning |
|---|---|
| 200 | Database reachable and pgvector installed |
| 503 | Database or pgvector not ready |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/health/ready"
```

### `GET /v1/incidents`

**List incidents (paged)**  
Tag: Incidents · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `limit` | query | no | integer |
| `offset` | query | no | integer |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/incidents" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/incidents/diagnose`

**Run the incident diagnosis workflow (LangGraph) for a feeder**  
Tag: Incidents · Auth: Bearer

Runs quality -> context -> forecast -> health -> diagnose -> mitigate -> finalize. Returns 201 with the incident (awaiting operator review). With start_paused=true returns 202 with the paused run; resume it with POST /v1/workflows/{id}/resume.

Request body: `IncidentIn`

| Status | Meaning |
|---|---|
| 201 | Incident created |
| 202 | Run created and paused |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/incidents/diagnose" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `GET /v1/incidents/{incident_id}`

**Get one incident with hypotheses and evidence**  
Tag: Incidents · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `incident_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/incidents/<incident_id>" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/incidents/{incident_id}/mitigations`

**Generate constrained mitigation proposals for an incident (idempotent)**  
Tag: Incidents · Auth: Bearer

Runs the Mitigation Planner on the stored hypotheses and persists proposals that do not already exist. Every proposal requires approval. Control language is rejected, never emitted.

| Parameter | In | Required | Type |
|---|---|---|---|
| `incident_id` | path | yes | string |

Request body: `MitigationIn`

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/incidents/<incident_id>/mitigations" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `GET /v1/incidents/{incident_id}/mitigations`

**List mitigation proposals**  
Tag: Incidents · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `incident_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/incidents/<incident_id>/mitigations" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/ingestion/jobs`

**Run the ingestion pipeline (bundled guides or posted documents)**  
Tag: Ingestion and knowledge · Auth: Bearer

Chunks with LangChain's RecursiveCharacterTextSplitter, quarantines chunks that look like instructions aimed at models or control systems, embeds the rest and writes to pgvector idempotently.

Request body: `IngestionRequest`

| Status | Meaning |
|---|---|
| 201 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/ingestion/jobs" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `GET /v1/ingestion/jobs`

**List ingestion jobs (paged)**  
Tag: Ingestion and knowledge · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `limit` | query | no | integer |
| `offset` | query | no | integer |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/ingestion/jobs" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/knowledge/search`

**Semantic search over trusted guides (pgvector)**  
Tag: Ingestion and knowledge · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `q` | query | yes | string |
| `k` | query | no | integer |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/knowledge/search" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/meta/tools`

**Allowlisted tools with permission, side effect and schema names**  
Tag: Meta · Auth: Bearer

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/meta/tools" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/ops/emergency-stop`

**Engage or release the emergency stop (admin). Engaged = read-only, all mutations blocked**  
Tag: Operations · Auth: Bearer

No path from this platform issues switching, protection or dispatch commands. Engaging the stop blocks drafts, approvals, execution and ingestion for the tenant.

Request body: `EmergencyStopIn`

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/ops/emergency-stop" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `GET /v1/ops/status`

**Emergency-stop and read-only status**  
Tag: Operations · Auth: Bearer

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/ops/status" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/telemetry/batches`

**Ingest a telemetry batch (SCADA/AMI, synthetic in demo)**  
Tag: Telemetry · Auth: Bearer

Validates units (kW, degC, ppm), clock skew (max 5 min in the future), ranges and asset identity. Rejected samples are reported per index. Re-sending the same batch_id replays the stored result without inserting again.

Request body: `TelemetryBatchIn`

| Status | Meaning |
|---|---|
| 201 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/telemetry/batches" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `GET /v1/topology/latest`

**Latest signed, versioned topology snapshot**  
Tag: Assets · Auth: Bearer

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/topology/latest" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/work-orders`

**List work orders (paged)**  
Tag: Work orders · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `status` | query | no | string | null |
| `limit` | query | no | integer |
| `offset` | query | no | integer |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/work-orders" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/work-orders/drafts`

**Create a DRAFT work order from a mitigation and request approval**  
Tag: Work orders · Auth: Bearer

Requires an Idempotency-Key header. The work order stays a draft in pending_approval until a different supervisor approves it. Nothing is executed by this call.

| Parameter | In | Required | Type |
|---|---|---|---|
| `Idempotency-Key` | header | yes | string |

Request body: `WorkOrderDraftIn`

| Status | Meaning |
|---|---|
| 201 | Draft created, approval requested |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/work-orders/drafts" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `GET /v1/work-orders/{work_order_id}`

**Get one work order**  
Tag: Work orders · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `work_order_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/work-orders/<work_order_id>" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/work-orders/{work_order_id}/events`

**Status history of a work order**  
Tag: Work orders · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `work_order_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/work-orders/<work_order_id>/events" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/work-orders/{work_order_id}/execute`

**Execute an APPROVED work order through the maintenance adapter**  
Tag: Work orders · Auth: Bearer

Requires Idempotency-Key and the single-use approval token returned to the approver. The token is bound to the exact work-order parameters and expires. Returns status unknown_outcome when the adapter times out; reconcile instead of retrying.

| Parameter | In | Required | Type |
|---|---|---|---|
| `work_order_id` | path | yes | string |
| `Idempotency-Key` | header | yes | string |

Request body: `ExecuteIn`

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/work-orders/<work_order_id>/execute" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### `POST /v1/work-orders/{work_order_id}/reconcile`

**Reconcile an UNKNOWN_OUTCOME work order against the adapter ledger**  
Tag: Work orders · Auth: Bearer

Never re-submits. Marks succeeded when the external ledger holds the action, otherwise failed.

| Parameter | In | Required | Type |
|---|---|---|---|
| `work_order_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/work-orders/<work_order_id>/reconcile" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/workflows/{run_id}`

**Get a workflow run with node steps**  
Tag: Workflows · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `run_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/workflows/<run_id>" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/workflows/{run_id}/cancel`

**Cancel a run (immediate when paused, else before the next node)**  
Tag: Workflows · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `run_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/workflows/<run_id>/cancel" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/workflows/{run_id}/pause`

**Pause a run before its next node**  
Tag: Workflows · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `run_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/workflows/<run_id>/pause" \
  -H "Authorization: Bearer $TOKEN"
```

### `POST /v1/workflows/{run_id}/resume`

**Resume a paused run from its next node**  
Tag: Workflows · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `run_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X POST "http://localhost:3004/api/v1/workflows/<run_id>/resume" \
  -H "Authorization: Bearer $TOKEN"
```

### `GET /v1/workflows/{run_id}/transitions`

**Validated state transitions for a run**  
Tag: Workflows · Auth: Bearer

| Parameter | In | Required | Type |
|---|---|---|---|
| `run_id` | path | yes | string |

| Status | Meaning |
|---|---|
| 200 | Successful Response |
| 401 | Missing or invalid bearer token (problem+json) |
| 403 | Forbidden by policy, role, separation of duties or read-only mode |
| 404 | Not found in the caller's tenant (cross-tenant access is also 404) |
| 409 | Conflict: illegal state transition, expired approval, idempotency reuse |
| 422 | Validation failed (schema, units, ranges) |
| 429 | Rate limit exceeded; see Retry-After |
| 500 | Unexpected error; details are in logs under correlation_id |

```bash
curl -sS -X GET "http://localhost:3004/api/v1/workflows/<run_id>/transitions" \
  -H "Authorization: Bearer $TOKEN"
```

## Schemas

44 component schemas are defined in `/openapi.json` under `components.schemas`. Names used above map to those entries.

