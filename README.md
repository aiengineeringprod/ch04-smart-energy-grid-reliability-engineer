# Smart Energy Grid Reliability Engineer

Chapter 04 companion project. An agentic decision-support platform for grid reliability engineers. It correlates telemetry, forecasts load stress, scores asset health, ranks incident hypotheses with evidence, proposes constrained mitigations, and routes approved maintenance work orders through a human approval gate.

It never controls physical equipment. There is no switching, protection, dispatch or set-point path, and that is a stated non-goal.

**Demo data only.** All telemetry, assets, users and documents are synthetic. Not production ready. See the limitations below.

## Quick start (docker compose)

Requirements: Docker with Compose v2.

```bash
cp .env.example .env            # optional: the defaults run without it
docker compose up -d --build
docker compose ps               # wait until postgres, api, mcp and web show (healthy)
```

| Service | URL | Purpose |
|---|---|---|
| Web app | http://localhost:3004 | Domain screens and the Knowledge Base |
| API Swagger UI | http://localhost:3004/docs or http://localhost:8004/docs | Interactive API documentation |
| OpenAPI schema | http://localhost:3004/openapi.json | Machine-readable contract |
| MCP server | http://localhost:9004 | Allowlisted tools (Streamable HTTP, bearer token) |
| PostgreSQL + pgvector | localhost:5504 | Database (user `grid`, dev password in `.env.example`) |

The API container runs migrations and seeds demo data on start. The header of the web app has role and tenant selectors. Switch roles to try the approval gate: the operator requests, the supervisor approves, and the requester cannot approve their own work order.

Stop the stack with `docker compose down`. Add `-v` to remove the database volume.

The containers run as non-root users with read-only root filesystems, dropped Linux capabilities, memory and CPU
limits, and health checks. The web container is `nginxinc/nginx-unprivileged` and listens on 8080 inside the
container; Compose maps it to `WEB_PORT` (3004). Optional Redis for the shared rate limit starts with
`docker compose --profile shared-rate-limit up -d redis`.

## Walkthrough

1. **Dashboard:** asset health, approvals waiting, latest incidents.
2. **Incidents & workflow:** run a diagnosis for FDR-N1. Six agents run in order, each validated and stored before the next. The result is ranked hypotheses with evidence, a data-quality panel, and mitigation proposals.
3. **Approvals & work orders:** create a draft from a mitigation, approve it as a different supervisor, and execute it through the simulated CMMS adapter.
4. **Audit trail:** verify the hash chain for an incident. The database rejects edits to audit rows.
5. **Knowledge Base:** glossary, about this project, tools and frameworks, a code walkthrough of the safety controls, the API reference, and a nine-question check of understanding.

## Screenshots

Captured from the running stack by `scripts/capture_screenshots.py`.

**Domain screens**

| | |
|---|---|
| ![Dashboard](docs/screenshots/01-dashboard.png) | ![Assets and health](docs/screenshots/02-assets-health.png) |
| Dashboard | Assets and health |
| ![Load forecast](docs/screenshots/03-forecast-bands.png) | ![Incident hypotheses](docs/screenshots/04-incident-hypotheses.png) |
| Load forecast with P10/P50/P90 bands | Incident workflow and ranked hypotheses |
| ![Mitigations and draft](docs/screenshots/05-mitigations-and-draft.png) | ![Approval gate](docs/screenshots/06-approval-gate.png) |
| Mitigation proposals and draft work order | Approval gate |
| ![Execution after approval](docs/screenshots/07-execution-after-approval.png) | ![Audit chain](docs/screenshots/08-audit-chain.png) |
| Execution after approval | Audit trail and chain verification |
| ![Operations and safety](docs/screenshots/09-operations-safety.png) | ![Ingestion and knowledge](docs/screenshots/10-ingestion-knowledge.png) |
| Operations, emergency stop, allowlisted tools | Ingestion and knowledge search |

**Knowledge Base**

| | |
|---|---|
| ![Glossary](docs/screenshots/11-kb-glossary.png) | ![About](docs/screenshots/12-kb-about.png) |
| Term glossary | About this Project |
| ![Tools and frameworks](docs/screenshots/13-kb-tools-frameworks.png) | ![Explain the code](docs/screenshots/14-kb-explain-code.png) |
| Tools & Frameworks | Explain the Code |
| ![API reference](docs/screenshots/15-kb-api-reference.png) | ![Check my understanding](docs/screenshots/16-kb-check-understanding.png) |
| API Reference | Check My Understanding |
| ![Swagger UI](docs/screenshots/17-swagger-ui.png) | |
| Swagger UI | |

To regenerate the screenshots, bring the stack up, then:

```bash
pip install playwright && python -m playwright install chromium
python scripts/capture_screenshots.py      # BASE_URL defaults to http://localhost:3004
```

## API

Every endpoint is documented in three places: the in-app API Reference page, Swagger UI at `/docs`, and [`docs/api.md`](docs/api.md) (generated from the live OpenAPI document). Authenticate with `POST /v1/auth/dev-token` (demo issuer, refused when `APP_ENV=production`) and send `Authorization: Bearer <token>`.

## Tests

Run from the project root with the stack up (`docker compose up -d --build`).

```bash
# Backend: unit, integration, security, failure injection, contract, eval
docker compose run --rm --no-deps api python -m pytest -p no:cacheprovider tests -q

# MCP server contract tests
docker compose run --rm --no-deps mcp pytest mcp_server/tests -c mcp_server/pytest.ini -q

# Frontend: unit tests, typecheck and production build (Node 22 container, no local Node needed)
docker run --rm -v "$PWD/frontend:/app" -w /app node:22-alpine sh -c "npx vitest run && npx tsc --noEmit && npx vite build"

# Lint and dependency audit (backend lock file)
docker compose run --rm --no-deps api ruff check app tests alembic

# Redis-backed rate limit (opt-in, needs the redis profile)
docker compose --profile shared-rate-limit up -d redis
docker compose run --rm --no-deps -e TEST_REDIS_URL=redis://redis:6379/0 api python -m pytest -p no:cacheprovider tests/integration/test_shared_rate_limit.py -q

# Local load test against the running API (single host, synthetic data)
python scripts/load_test.py --base-url http://localhost:8004 --concurrency 8 --requests 400
```

Exact counts, audits and load numbers are in [`docs/test-report.md`](docs/test-report.md). CI is defined in
[`.github/workflows/ci.yml`](.github/workflows/ci.yml); it was written but has not been run.

## Documentation

- [`docs/architecture.md`](docs/architecture.md): Mermaid diagrams for containers, modules, the diagnosis sequence, the approval sequence and the data model.
- [`docs/api.md`](docs/api.md): every endpoint with auth, parameters, responses and curl examples.
- [`docs/threat-model.md`](docs/threat-model.md): STRIDE mapped to controls, code and tests.
- [`docs/test-report.md`](docs/test-report.md): exact commands and counts.
- [`docs/feature-flags.md`](docs/feature-flags.md): every `FEATURE_*` flag with default, requirements and unverified parts.
- [`docs/production-readiness.md`](docs/production-readiness.md): what is done, flagged off or not verifiable here.
- [`docs/build-log.md`](docs/build-log.md): phases, decisions, fixes, limitations and risks (phase 2 included).

## Azure (authored, not deployed)

[`deploy/azure/main.bicep`](deploy/azure/main.bicep) describes Container Apps for the API, MCP server and web app, each with a user-assigned managed identity; a Key Vault whose secrets the apps read through those identities; PostgreSQL Flexible Server with pgvector allow-listed and TLS required; an Azure OpenAI `text-embedding-3-small` deployment; and diagnostic settings. It compiles with the Bicep CLI (`bicep build`). It has not been deployed, and the Azure CLI (`az`) is not installed here, so `az bicep build` was not run. Compile it with:

```bash
bicep build deploy/azure/main.bicep --outfile <scratch>/main.json
```

Supply the secure parameters at deploy time from a secure source. Do not commit them.

## Security boundaries

- Tenant isolation: every query is tenant-scoped. Another tenant's resource returns 404.
- Roles are checked in code through a policy engine. Viewers cannot mutate. Only admins can engage the emergency stop.
- Separation of duties: the requester cannot approve their own work order.
- Approval tokens are single-use, stored only as hashes, and bound to the work-order parameters.
- The audit trail is hash-chained and append-only at the database level.
- Documents and maintenance notes are untrusted text. Injected instructions are quarantined during ingestion and wrapped in delimiters at retrieval.
- Only the seven allowlisted tools can be called, from the API or the MCP server.
- With `FEATURE_RLS=true`, PostgreSQL row-level security enforces the tenant on every tenant table, set per transaction.
- With `FEATURE_OIDC_JWKS=true`, tokens must be RS256 with a known `kid`, the expected issuer and audience, and an unexpired `exp`.
- Production startup refuses the dev issuer, demo or placeholder secrets, demo seed data and, by default, plaintext database connections.

## Limitations

- Demo data only. Demo authentication issues tokens without a password.
- Workflows run inside the API request. The workflow tables are the durable record. The LangGraph checkpointer is available behind `FEATURE_LANGGRAPH_CHECKPOINTS` and is not the default.
- The work-order adapter is simulated and touches no equipment.
- Embeddings are deterministic hashing by default. The Azure OpenAI path (`FEATURE_AZURE_OPENAI_EMBEDDINGS`) is covered by mock-transport tests only.
- Rate limiting is in process by default. `FEATURE_SHARED_RATE_LIMIT` moves it to Redis.
- The forecast model does not beat the seasonal-naive baseline on every golden feeder (see the test report).
- Not production ready. Load numbers are single-host local measurements only. No privacy, penetration or operational validation has been performed.

## Configuration

Copy `.env.example` to `.env` to override ports, the authentication mode or a feature flag. Never commit `.env`.
Every value in `.env.example` is a demo placeholder, and production startup refuses them.

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `production` turns on the startup guards and hides `/docs` and `/metrics` unless their flags are on |
| `AUTH_MODE` | `dev` | `dev` issues demo tokens; `oidc` needs `FEATURE_OIDC_JWKS=true` |
| `DATABASE_URL` | compose default | PostgreSQL connection; add `ssl=require` for TLS (required by `FEATURE_REQUIRE_DB_TLS`) |
| `JWT_SECRET`, `JWT_AUDIENCE`, `OIDC_ISSUER`, `OIDC_JWKS_URL` | demo values / empty | Token validation settings |
| `SEED_DEMO_DATA` | `true` | Synthetic demo data; production requires `false` |
| `AZURE_OPENAI_*` | empty | Used only when an Azure feature flag is on |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | empty | Used only with `FEATURE_OTEL_EXPORTER` |
| `REDIS_URL` | `redis://redis:6379/0` | Used only with `FEATURE_SHARED_RATE_LIMIT` |
| `RATE_LIMIT_PER_MINUTE`, `WORKFLOW_TIMEOUT_SECONDS`, `ADAPTER_FAULT_MODE` | `600`, `30`, `none` | Operational settings |
| `FEATURE_*` | all `false` | Feature flags, documented in [`docs/feature-flags.md`](docs/feature-flags.md) |

## Feature flags

Every disabled or simulated capability is an explicit `FEATURE_<NAME>` flag, default OFF. An unknown or malformed flag
fails startup. The full table (default, what it enables, what it requires, what is still unverified when ON) is in
[`docs/feature-flags.md`](docs/feature-flags.md).

| Flag | What it switches on |
|---|---|
| `FEATURE_OIDC_JWKS` | RS256 validation against a JWKS URL (issuer, audience, expiry, kid) |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | Azure OpenAI embeddings for ingestion and search |
| `FEATURE_AZURE_OPENAI_CHAT` | Azure OpenAI chat behind the LLM interface (narrative only) |
| `FEATURE_OTEL_EXPORTER` | OTLP/HTTP span export |
| `FEATURE_RLS` | PostgreSQL row-level security, tenant set per transaction |
| `FEATURE_SHARED_RATE_LIMIT` | Redis-backed rate limit shared by replicas |
| `FEATURE_LANGGRAPH_CHECKPOINTS` | LangGraph PostgreSQL checkpointer and resume from checkpoint |
| `FEATURE_REQUIRE_DB_TLS` | Refuse to start without TLS in `DATABASE_URL` |
| `FEATURE_EXPOSE_DOCS`, `FEATURE_EXPOSE_METRICS` | Serve `/docs` and `/metrics` in production |

## Production readiness

This project is **not production ready**. The checklist of what is done, flagged off, or not verifiable here, with the
evidence for each item, is in [`docs/production-readiness.md`](docs/production-readiness.md). The Azure Bicep template
compiles but has not been deployed.

