# Test report

All results come from runs on this machine against the docker compose stack (postgres `pgvector/pgvector:pg16`,
api and mcp on `python:3.12-slim`, web on `nginxinc/nginx-unprivileged:1.27-alpine`, redis `redis:7.4-alpine` for the
opt-in tests). Nothing was run against a real utility system, a real identity provider, or a live Azure service.
Phase 2 numbers are in the "After" columns. The "Before" column is the phase-1 state, captured at the start of phase 2.

## Summary

| Check | Command | Before (phase 1) | After (phase 2) |
|---|---|---|---|
| Backend, real image, default flags | `docker compose run --rm --no-deps api python -m pytest -p no:cacheprovider tests -q -rs` | 133 passed, 1 skipped | **204 passed, 6 skipped** |
| Backend, mounted tree (frontend and docs present) | `docker compose run --rm --no-deps -v "$PWD:/project" -w /project/backend api python -m pytest -p no:cacheprovider tests -q` | 134 passed | **206 passed, 4 skipped** |
| Backend, all flags default, RLS on | `... -e FEATURE_RLS=true api python -m pytest ... tests -q` | not run | **204 passed, 6 skipped** |
| Redis shared rate limit (opt-in) | `docker compose --profile shared-rate-limit up -d redis` then `... -e TEST_REDIS_URL=redis://redis:6379/0 api python -m pytest ... tests/integration/test_shared_rate_limit.py -q` | not run | **4 passed** |
| MCP server | `docker compose run --rm --no-deps mcp pytest mcp_server/tests -c mcp_server/pytest.ini -q` | 10 passed | **10 passed** (1 pre-existing cache-directory warning) |
| Frontend unit | `npx vitest run` (node:22-alpine) | 18 passed (phase-1 report; the summary line was not captured at baseline) | **18 passed in 4 files** |
| Frontend typecheck | `npx tsc --noEmit` | clean | **clean** |
| Frontend build | `npx vite build` | built, 655 kB chunk warning | **built**, same chunk warning |
| Backend lint | `ruff check app tests alembic` (ruff 0.17.8, default rules) | **88 findings** | **0 findings** |
| Backend dependency audit | `pip-audit -r backend/requirements.lock.txt` | not run (no lock file) | **no known vulnerabilities** (81 pinned dependencies) |
| Frontend production dependency audit | `npm audit --omit=dev` | **2 findings** (react-router, 1 high, 1 moderate) | **0 findings** (react-router-dom 6 to 7.18.8) |
| Container image scan | `trivy image`, `docker scout cves` | not run | **not run**: trivy not installed; docker scout needs a Docker Hub login that this environment does not have |
| Bicep compile | `bicep build deploy/azure/main.bicep --outfile <scratch>/main.json` | not run | **exit 0** (Bicep CLI 0.49.2) |
| Azure CLI validation | `az bicep build` | not run | **not run**: `az` CLI not installed |
| Stack health | `docker compose ps` | all healthy | **all healthy** (postgres, api, mcp, web, redis when its profile is up) |
| Screenshots | `BASE_URL=http://localhost:3004 python scripts/capture_screenshots.py` (Playwright, Chromium) | 17 PNGs | **17 PNGs re-captured** into `docs/screenshots/`; the Tools and About pages were checked by eye |

Backend skips in the default run: four Redis tests (they need `TEST_REDIS_URL`, run separately above), plus the
docs-consistency and feature-flag-doc checks, which need the frontend and docs trees and run in the mounted command.

The backend tests run inside the `api` image. The mounted command is the only run that includes the Explain-the-Code
snippet check and the feature-flag documentation check.

## Phase 2 changes to test code

- Tests that read the database directly through `session_factory()` now bind a tenant with `tenant_session`. Without
  this, RLS (with the flag on) correctly hides their rows. With the flag off the binding is inert. Files:
  `tests/integration/test_work_order_lifecycle.py`, `tests/integration/test_primary_workflow.py`,
  `tests/security/test_isolation_and_authz.py`, `tests/failure/test_failure_injection.py`.
- `tests/failure/test_failure_injection.py` calls `runner.execute` with the tenant argument, because the runner now
  takes one.
- The phase-1 `Settings` production tests still pass. `ConfigurationError` subclasses `RuntimeError` and `ValueError`.

## New tests (phase 2)

| File | Tests | What it covers |
|---|---|---|
| `tests/unit/test_features.py` | 20 | Flag defaults, parsing, unknown and malformed values, flag accessors, feature-flag doc consistency (mounted) |
| `tests/unit/test_production_guards.py` | 20 | Every production refusal, flags needing an account without configuration, TLS detection |
| `tests/unit/test_oidc.py` | 10 | RS256 with locally generated keys and a mocked JWKS: valid token, issuer, audience, expiry, kid, signature, HS256 rejected, tenant claim, flag-off path |
| `tests/unit/test_azure_otel_ratelimit.py` | 9 | Azure embedder and chat with mock transports, dimension check, flag selection, OTLP builder with in-memory exporter, rate-limit fallback |
| `tests/unit/test_app_production_mode.py` | 5 | `create_app` refuses bad production config; `/docs`, `/openapi.json`, `/metrics` hidden by default and served when flagged |
| `tests/integration/test_rls_and_checkpoints.py` | 8 | RLS on real Postgres (tenant isolation, cross-tenant read and write, flag-off path, policies present, idempotent migration), LangGraph checkpoint resume, checkpoints flag-off path |
| `tests/integration/test_shared_rate_limit.py` | 4 | Redis sliding window on a real Redis (opt-in) |

## Live smoke test with flags on (phase 2)

API recreated with `FEATURE_RLS=true FEATURE_LANGGRAPH_CHECKPOINTS=true FEATURE_SHARED_RATE_LIMIT=true`, then
reverted to defaults.

| Request | Result |
|---|---|
| `POST /v1/incidents/diagnose` (North operator, FDR-N1) | 201, `awaiting_review`, 3 hypotheses |
| `GET /v1/incidents/{id}` (North) | 200 |
| `GET /v1/incidents/{id}` (South supervisor) | 404 |
| `GET /v1/assets` without a token | 401 |
| `GET /v1/assets` North / South | total 8 / total 3 (tenant-filtered by RLS) |
| Redis | `segrid:rl:*` keys written |
| Postgres | `checkpoints` rows written; `checkpoint_migrations` has 10 rows; 23 `tenant_isolation` policies; role `grid_rls_app` is NOLOGIN |

## Load test (local single-host measurements, synthetic demo data)

`python scripts/load_test.py --concurrency N --requests M`. Eight or sixteen workers, each with its own demo token.
Each request cycle is one telemetry write, then reads of `/v1/assets`, `/v1/incidents` and
`/v1/assets/{code}/health` (quarter each). Run against `http://localhost:8004`, default flags.

| Concurrency | Requests | Throughput | Server errors (5xx or transport) | 429 | Endpoint | p50 | p95 |
|---|---|---|---|---|---|---|---|
| 8 | 800 | 193.1 rps | 0 | 0 | `POST /v1/telemetry/batches` (201) | 51.7 ms | 76.5 ms |
| 8 | 800 | | | | `GET /v1/assets` (200) | 31.6 ms | 45.4 ms |
| 8 | 800 | | | | `GET /v1/assets/{code}/health` (200) | 33.8 ms | 56.1 ms |
| 8 | 800 | | | | `GET /v1/incidents` (200) | 33.8 ms | 47.2 ms |
| 16 | 1600 | 189.4 rps | 0 | 0 | `POST /v1/telemetry/batches` (201) | 140.3 ms | 179.2 ms |
| 16 | 1600 | | | | `GET /v1/assets` (200) | 59.3 ms | 84.2 ms |
| 16 | 1600 | | | | `GET /v1/assets/{code}/health` (200) | 60.6 ms | 85.2 ms |
| 16 | 1600 | | | | `GET /v1/incidents` (200) | 59.5 ms | 86.4 ms |

These are single-host numbers on a laptop-class Docker host, against a stack that also hosts the Postgres and Redis
containers. They are not capacity claims. Not measured: RLS-on, Redis-on, the diagnosis workflow under load,
multi-replica behaviour, and any deployed environment.

## Container hardening (observed on the running containers)

| Container | User | Read-only root FS | Memory | CPUs | Capabilities | No-new-privileges | Health |
|---|---|---|---|---|---|---|---|
| api | uid 10001 | yes | 1 GiB | 1.0 | all dropped | yes | healthy |
| mcp | uid 10001 | yes | 512 MiB | 0.5 | all dropped | yes | healthy |
| web | uid 101 (nginx-unprivileged) | yes | 256 MiB | 0.5 | all dropped | yes | healthy |
| redis (profile) | configured uid 999 | yes | 128 MiB | 0.5 | all dropped | yes | healthy |
| postgres | stock image | no (needs data volume) | 768 MiB | 1.0 | default | default | healthy |

## Azure Bicep

`bicep build deploy/azure/main.bicep` exits 0. Not deployed. The template has not been what-if'd against a subscription.

## Not run in phase 2

- `az bicep build` (Azure CLI not installed) and any deployment.
- Trivy or Docker Scout image scans (see the summary table).
- The GitHub Actions workflow `.github/workflows/ci.yml`. It was written and not executed.
- Live OIDC against an identity provider, live Azure OpenAI calls, live OTLP collector delivery.
- Process-kill recovery for the LangGraph checkpointer (the resume test uses a simulated interruption).
- Load tests with RLS or Redis enabled.

## Exact commands used in phase 2

```bash
docker compose build api mcp web
docker compose up -d
docker compose run --rm --no-deps api python -m pytest -p no:cacheprovider tests -q -rs
docker compose run --rm --no-deps -v "$PWD:/project" -w /project/backend api python -m pytest -p no:cacheprovider tests -q
docker compose run --rm --no-deps -e FEATURE_RLS=true api python -m pytest -p no:cacheprovider tests -q
docker compose --profile shared-rate-limit up -d redis
docker compose run --rm --no-deps -e TEST_REDIS_URL=redis://redis:6379/0 api python -m pytest -p no:cacheprovider tests/integration/test_shared_rate_limit.py -q
docker compose run --rm --no-deps mcp pytest mcp_server/tests -c mcp_server/pytest.ini -q
docker run --rm -v "$PWD/frontend:/app" -w /app node:22-alpine sh -c "npx vitest run && npx tsc --noEmit && npx vite build"
docker run --rm -v "$PWD/frontend:/app:ro" -w /app node:22-alpine npm audit --omit=dev
docker run --rm -v "$PWD/backend:/w" -w /w --entrypoint sh <api-image> -c "ruff check app tests alembic"
pip-audit -r backend/requirements.lock.txt
bicep build deploy/azure/main.bicep --outfile <scratch>/main.json
python scripts/load_test.py --concurrency 8 --requests 800
python scripts/load_test.py --concurrency 16 --requests 1600
```

The frontend upgrade was done with `npm install react-router-dom@^7.18.8` in a node:22-alpine container.

## Forecast eval (golden dataset, unchanged in phase 2)

Dataset: `backend/tests/eval/golden_forecast.json`, version 1.0.0, deterministic seed. Acceptance: model MAPE at most
12.0% and model MAE at most 1.02 times the seasonal-naive baseline MAE (non-inferiority margin).

| Feeder | Model MAE (kW) | Baseline MAE (kW) | Ratio | Model MAPE | Baseline MAPE | Outcome |
|---|---|---|---|---|---|---|
| FDR-N1 | 767.9 | 764.9 | 1.004 | 8.10% | 7.92% | within margin, not better |
| FDR-N2 | 178.4 | 208.1 | 0.857 | 4.16% | 4.84% | better than baseline |

The model does not beat the baseline on every feeder. The test asserts non-inferiority, not superiority.
