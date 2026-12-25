# Threat model (STRIDE)

Scope: the demo stack in `docker-compose.yml`, the API, MCP server, web app, ingestion pipeline and the Azure reference template. Assets: tenant telemetry and maintenance records (synthetic here), approval authority over work orders, the audit trail, and the integrity of advisory outputs. Out of scope: any operational technology network. The platform has no path to switching, protection or dispatch, and that is a stated non-goal.

Every control below names the code that implements it and the test that exercises it. Test names refer to files under `backend/tests/` unless marked otherwise. Counts are in `docs/test-report.md`.

| STRIDE | Threat | Control | Code | Test |
|---|---|---|---|---|
| Spoofing | Forged bearer token | HS256 demo issuer with audience and issuer checks; RS256 via JWKS when OIDC is configured; demo issuer refused when `APP_ENV=production` | `app/core/security.py`, `app/core/config.py` | `unit/test_security_and_policy.py`, `security/test_isolation_and_authz.py` |
| Spoofing | Requester approves own request | Separation of duties on approval | `app/services/work_orders.py` (`separation_of_duties`) | `integration/test_work_order_lifecycle.py`, `security/` |
| Tampering | Edited or deleted audit rows | Hash chain (`prev_hash`, `hash`), advisory lock on append, Postgres trigger rejects UPDATE/DELETE | `app/core/audit.py`, `alembic/versions/28e6304f4d9a_initial_schema.py` | `unit/test_audit_and_rate_limit.py`, `security/test_isolation_and_authz.py` (`test_audit_trail_is_append_only_at_the_database`) |
| Tampering | Work order changed after approval | `params_hash` bound at request time; mismatch returns 409 | `app/services/work_orders.py` (`approval_binding_mismatch`) | `integration/test_work_order_lifecycle.py` |
| Tampering | Prompt injection through documents or maintenance notes | Chunks that look like instructions are quarantined; retrieved text is wrapped in `<<UNTRUSTED source=...>>` delimiters; maintenance notes marked `trusted: false` | `app/ingestion/pipeline.py`, `app/llm/prompting.py` | `unit/test_seed_and_ingestion.py`, `security/` |
| Tampering | Control language in mitigation text | Planner rejects control verbs (`assert_no_control_language`); proposals are advisories with constraints | `app/agents/mitigation_planner_agent.py` | `unit/test_agents_and_tools.py` |
| Repudiation | Denied or failed actions leave no trace | Denials are audited and committed before the 403 is raised; every mutation writes an audit event with correlation ID | `app/core/guard.py`, `app/core/audit.py` | `unit/test_security_and_policy.py`, `security/` |
| Information disclosure | Cross-tenant read | Every query filters by the principal's tenant; a foreign resource returns 404 | `app/db/repositories.py`, `app/api/deps.py` | `security/test_isolation_and_authz.py` (north and south tenants) |
| Information disclosure | Stack traces or internals in 500 responses | Problem+json handler with no traceback; the leak test uses a client that does not re-raise | `app/core/errors.py` | `security/test_isolation_and_authz.py`, `failure/test_failure_injection.py` |
| Information disclosure | Credentials or personal data in logs | JSON logger redacts configured keys; demo users are synthetic `*@demo.local` | `app/core/redaction.py`, `app/core/telemetry.py` | `unit/test_security_and_policy.py` (`test_redaction_masks_sensitive_keys_and_values`) |
| Information disclosure | Real secrets committed | `.env` is gitignored; `.env.example` holds placeholders only; demo JWT secret is labelled as a demo value | `.gitignore`, `.env.example` | manual review |
| Denial of service | Request flooding | Sliding-window rate limit returns 429 (per process, in memory) | `app/core/middleware.py` | `unit/test_audit_and_rate_limit.py` |
| Denial of service | Hung adapter or tool | Timeouts: tool timeout returns 503; adapter timeout records `unknown_outcome` and is never retried blind | `app/tools/registry.py`, `app/adapters/cmms_adapter.py` | `failure/test_failure_injection.py` |
| Denial of service | Runaway workflow | Workflow timeout marks the run `timed_out`; cancel honored between nodes | `app/workflows/runner.py` | `failure/test_failure_injection.py`, `integration/test_primary_workflow.py` |
| Elevation of privilege | Viewer or operator performs admin action | Role-to-permission table; emergency stop restricted to admin; read-only mode blocks mutations | `app/core/policy.py`, `app/api/ops.py` | `security/test_isolation_and_authz.py`, `integration/test_knowledge_and_ops.py` |
| Elevation of privilege | Agent or MCP client calls an unlisted tool | Allowlist of 7 tools; unlisted name returns 403 `tool_not_allowlisted`; MCP gateway verifies bearer before dispatch | `app/tools/registry.py`, `mcp_server/gateway.py` | `mcp_server/tests/test_mcp_contract.py` (10 tests), `contract/` |
| Elevation of privilege | Approval token reused or guessed | 32-byte `secrets.token_urlsafe`; only SHA-256 hash stored; single-use (`consumed`); bound to the work order | `app/services/work_orders.py` | `integration/test_work_order_lifecycle.py`, `security/` |
| Input validation | Out-of-range, wrong-unit or skewed telemetry | Unit and range checks, clock-skew limit, rejected samples counted | `app/domain/units.py`, `app/services/telemetry.py` | `unit/test_domain.py`, `integration/test_telemetry_and_assets.py` |
| Input validation | Oversized or malformed requests | Pydantic models on every route; batch and page size limits | `app/domain/schemas.py` | `contract/test_openapi_contract.py`, `integration/` |

## Residual risks

- **Demo identity.** Dev tokens are minted without a password. Anyone who can reach the API can obtain a token for any demo subject. Real deployments must use OIDC; the OIDC path has validation code but has not been tested against a live identity provider.
- **Rate limiting is per process.** Multiple replicas multiply the effective limit.
- **Secrets in the Bicep template.** Passwords and keys are secure parameters and Container Apps secrets, but the template has not been validated or deployed.
- **Prompt injection is mitigated, not solved.** Delimiters and quarantine reduce risk; the deterministic demo model does not exercise a real LLM.
- **Audit chain verification is on demand.** Tampering is detected when `verify_chain` runs, not continuously.
- **Simulated CMMS.** The adapter and its ledger are simulated; there is no real maintenance system integration to test.
