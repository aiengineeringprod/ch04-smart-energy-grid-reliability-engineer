# Production readiness

**Status: NOT production ready.** This checklist records what phase 2 changed, what is still behind a flag,
and what can only be verified in a real environment. Every "Done" row cites the test, command or file that backs it.
Nothing here should be read as a readiness claim for the demo or for Azure.

Status values:
- **Done**: implemented and verified by a run recorded in [`test-report.md`](test-report.md).
- **Flagged OFF**: implemented, default OFF, and tested in both states.
- **Not verifiable here**: needs an account, subscription, network or hardware this build does not have.

| Item | Status | Evidence | What remains in a real environment |
|---|---|---|---|
| **Feature flags: central registry, default OFF, strict parsing** | Done | `backend/app/core/features.py`; `tests/unit/test_features.py` (20 tests, including parametrised cases) | None |
| Flags documented in `.env.example`, README and `docs/feature-flags.md` | Done | `test_feature_flags_doc_lists_exactly_the_implemented_flags` (runs in the mounted check) | None |
| `FEATURE_OIDC_JWKS`: RS256, issuer, audience, expiry, required claims, kid | Flagged OFF | `tests/unit/test_oidc.py` (10 tests, locally generated RSA keys, mocked JWKS) | Test against a real identity provider; JWKS rotation and outage behaviour; token revocation is not implemented |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | Flagged OFF | `tests/unit/test_azure_otel_ratelimit.py` (mock transport; dimension check) | Live Azure call; re-ingest the knowledge base after switching, because hashing and Azure vectors are not comparable |
| `FEATURE_AZURE_OPENAI_CHAT` | Flagged OFF | `test_azure_chat_returns_message_content_and_sends_system_and_user_roles` (mock transport) | Live call; output quality and cost are not evaluated |
| `FEATURE_OTEL_EXPORTER` | Flagged OFF | `test_otel_flag_on_exports_spans_to_the_configured_exporter` (in-memory exporter) | Delivery to a real collector; sampling policy |
| `FEATURE_RLS`: row-level security on 23 tenant tables, `SET LOCAL` per transaction | Flagged OFF | `tests/integration/test_rls_and_checkpoints.py` (real PostgreSQL: own tenant sees rows, no tenant sees none, cross-tenant read and write blocked, migration idempotent). Full backend suite also run with `FEATURE_RLS=true`: 204 passed, 6 skipped | The Compose stack connects as the table owner (superuser), so enforcement depends on the role switch. Needs a non-superuser login and a separate migration role; load test with RLS on not done |
| `FEATURE_SHARED_RATE_LIMIT`: Redis sliding window, fallback to in-process | Flagged OFF | `test_shared_limit_outage_falls_back_to_in_process_window` (unit); `tests/integration/test_shared_rate_limit.py` (4 tests against a real Redis container) | Redis is a single unreplicated container; the fallback weakens the shared budget during an outage; Redis authentication and TLS are not configured |
| `FEATURE_LANGGRAPH_CHECKPOINTS`: PostgreSQL checkpointer, resume from pending node | Flagged OFF | `test_checkpointed_run_resumes_from_its_pending_node` (interrupts a node, resumes from the checkpoint, each node runs once); live smoke run with the flag on | Resume after a real process kill; checkpoint retention and cleanup; checkpoint rows are keyed by run id, not tenant (see threat model risk) |
| `FEATURE_REQUIRE_DB_TLS` | Flagged OFF; required in production | `test_refuses_production_without_db_tls_flag`; `test_tls_detection_reads_ssl_and_sslmode` | Server-side TLS and certificate chain. Bicep sets `require_secure_transport` and TLS 1.2 minimum, but nothing is deployed |
| `FEATURE_EXPOSE_DOCS`, `FEATURE_EXPOSE_METRICS` | Flagged OFF (production hides both) | `test_production_hides_docs_and_metrics_by_default`; `test_production_serves_docs_and_metrics_when_flags_are_on`; `test_development_always_serves_docs` | Network-level protection of `/metrics` and `/docs` when the flags are ON |
| **Project gap: LangGraph checkpointer (ch04)** | Flagged OFF | See `FEATURE_LANGGRAPH_CHECKPOINTS` above and `docs/build-log.md` phase 2 | As above |
| **Production guard: dev token issuer refused** | Done | `test_refuses_dev_token_issuer_in_production`; `create_dev_token` refuses in production (existing test) | None |
| **Production guard: demo or placeholder secrets refused** | Done | `test_refuses_demo_jwt_secret`; `test_refuses_placeholder_secret_and_short_secret`; `test_refuses_demo_database_password` | Real secret management (Key Vault references in Bicep; not deployed) |
| **Production guard: `AUTH_MODE=dev` refused** | Done | `test_refuses_dev_token_issuer_in_production`, `test_refuses_production_without_the_oidc_flag` | None |
| **Production guard: missing DB TLS setting refused** | Done | `test_refuses_production_without_db_tls_flag` | None |
| **Production guard: flag needing an account but no configuration refused** | Done | `test_flag_that_needs_an_external_account_refuses_without_configuration` (6 cases) | None |
| **Production guard: demo seed data refused** | Done | `test_refuses_demo_seed_data_in_production` (existing test kept) | None |
| **Production guard: `create_app` refuses an invalid production config** | Done | `tests/unit/test_app_production_mode.py::test_create_app_refuses_an_invalid_production_configuration` | None |
| **Containers: non-root** | Done | Image users: `appuser` uid 10001 (api, mcp); `nginx-unprivileged` uid 101 (web). `docker compose exec` reports uid 10001 and 101 | Postgres runs the stock `pgvector/pgvector:pg16` image as its own user; not hardened further |
| **Containers: read-only root filesystem** | Done | `docker inspect`: `ReadonlyRootfs=true` for api, mcp, web, redis; a write to `/` fails with "Read-only file system" | Postgres is not read-only (it needs its data volume) |
| **Containers: no secrets baked into images** | Done | `docker run ... ls /srv/backend/.env` reports no such file; `.dockerignore` excludes `.env` at root and in `backend/` | Secrets must be injected at run time; none are provided by this repo |
| **Containers: resource limits** | Done | `docker inspect`: api 1 GiB / 1 CPU, mcp 512 MiB / 0.5 CPU, web 256 MiB / 0.5 CPU, redis 128 MiB / 0.5 CPU, postgres 768 MiB / 1 CPU | Limits are local-Compose values, not tuned for load |
| **Containers: capabilities dropped, no-new-privileges** | Done | `docker inspect`: `CapDrop=[ALL]`, `SecurityOpt=[no-new-privileges:true]` on api, mcp, web, redis | Postgres not changed |
| **Containers: health checks retained** | Done | `docker compose ps`: postgres, api, mcp, web and redis `healthy` after the rebuild | None |
| **Dependency pinning** | Done | `backend/requirements.lock.txt` (81 pinned packages from the built image); Dockerfiles install from the lock first | Lock was generated from a local build; regenerate when dependencies change |
| **Backend vulnerability audit** | Done | `pip-audit -r backend/requirements.lock.txt`: no known vulnerabilities (81 dependencies) | Re-run on each lock change; the audit database is a point-in-time snapshot |
| **Backend lint** | Done | `ruff check app tests alembic`: 88 findings before, 0 after | None |
| **Frontend production dependency audit** | Done | `npm audit --omit=dev`: 2 findings before (react-router, 1 high and 1 moderate); react-router-dom upgraded to 7.18.8; 0 after. Frontend tests, typecheck and build still pass | UI not re-reviewed beyond the existing test suite and the running stack |
| **Container image scan** | Not verifiable here | `trivy` not installed. `docker scout` requires a Docker Hub login that this environment does not have. No scan result is claimed | Run `trivy image` or `docker scout cves` on each image before release |
| **Load test (local, single host)** | Done (local only) | `scripts/load_test.py`; numbers in `docs/test-report.md` (c=8 and c=16, 0 server errors) | Real capacity, multi-replica behaviour, and the RLS-on and Redis-on paths under load are not measured |
| **Structured logs with redaction** | Done | Existing redaction and audit tests re-run in the full suite (default flags and `FEATURE_RLS=true`) | Log shipping and retention are not configured |
| **Azure: managed identity per Container App** | Done (compiled only) | `deploy/azure/main.bicep`; `bicep build` exit 0 | Not deployed. Confirm the role assignments in a real subscription |
| **Azure: Key Vault, secrets referenced by identity, no `listKeys` for credentials** | Done (compiled only) | `main.bicep` (`keyVaultUrl` + `identity`; Key Vault Secrets User role per app identity) | Not deployed. Secret values must be loaded by an operator. The Azure OpenAI key is supplied as a secure parameter, not read from the account |
| **Azure: PostgreSQL with pgvector allow-listed, TLS enforced** | Done (compiled only) | `main.bicep`: `azure.extensions=VECTOR,PGCRYPTO`, `require_secure_transport=ON`, `ssl_min_protocol_version=TLSv1.2` | Not deployed. Public network access is enabled; a private endpoint is not configured |
| **Azure: diagnostic settings** | Done (compiled only) | `main.bicep`: diagnostic settings for Key Vault and PostgreSQL to Log Analytics | Not deployed |
| **Azure: validated by `bicep build`** | Done | `bicep build deploy/azure/main.bicep` exit 0 (Bicep CLI 0.49.2) | `az bicep build` and `az deployment group what-if` need the Azure CLI and a subscription |
| **CI workflow (`.github/workflows/ci.yml`)** | Not verifiable here | File written; runs the same commands as `test-report.md` plus ruff and pip-audit. YAML not run through GitHub Actions | First run in GitHub Actions |
| **Forecast quality and triage quality** | Unchanged | `tests/eval/`, golden dataset | The model is not better than the seasonal-naive baseline on every feeder (documented since phase 1) |
| **Threat model updated** | Not done in phase 2 | `docs/threat-model.md` is the phase-1 version | Add rows for RLS, Redis, checkpoints and OIDC before any review |
| **Penetration test, privacy review, operational runbooks** | Not verifiable here | None | Required before any real use |

## Summary of what remains before any production use

1. Deploy to a real Azure subscription, with a non-superuser database login, RLS enabled, and Key Vault populated.
2. Validate OIDC against the real identity provider used by the organisation.
3. Replace the single-container Redis and Postgres with managed, replicated services, and decide the failure behaviour of the rate limiter.
4. Run the load test against the deployed environment with the flags that will be used in production.
5. Complete a threat-model review, a penetration test, and the image scans listed above.
