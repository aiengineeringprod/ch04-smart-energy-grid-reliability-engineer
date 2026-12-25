# Feature flags

Every capability that is disabled, simulated or needs an external account is an explicit flag. The
single source of truth is `backend/app/core/features.py` (`FLAG_SPECS`). `backend/tests/unit/test_features.py`
checks that this page lists exactly the flags the code implements.

## Rules

- Flags are read from environment variables named `FEATURE_<NAME>`. **All flags default to OFF.**
- Accepted true values: `1`, `true`, `yes`, `on`. Accepted false values: `0`, `false`, `no`, `off` (case-insensitive).
- An unknown `FEATURE_*` name or a malformed value **fails startup** (`FeatureFlagError`).
- A flag that needs an external account with no configuration **fails startup** (`ConfigurationError`), in every environment.
- In production (`APP_ENV=production`) the startup guards in `backend/app/core/config.py` apply on top of this. See
  [`production-readiness.md`](production-readiness.md).

## Flags

Columns: default, what it enables, what it requires, and what is still unverified when it is ON.

| Flag | Default | What it enables | What it requires | Still unverified when ON |
|---|---|---|---|---|
| `FEATURE_OIDC_JWKS` | OFF | Validates RS256 tokens against `OIDC_JWKS_URL`. Checks issuer, audience, expiry and required claims, and needs a `kid` the JWKS publishes. The HS256 demo issuer is not accepted. | `OIDC_ISSUER`, `OIDC_JWKS_URL`. Required when `AUTH_MODE=oidc` and always in production. | Not tested against a live identity provider. Tests use locally generated RSA keys and a mocked JWKS. |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | OFF | Uses the Azure OpenAI embedding adapter for ingestion and search. The response vector count and width must match `EMBEDDING_DIM`. | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`. | No live call. Tests use an `httpx` mock transport. Vectors from hashing and Azure are not interchangeable, so switching requires re-ingestion. |
| `FEATURE_AZURE_OPENAI_CHAT` | OFF | Uses the Azure OpenAI chat adapter for the diagnosis narrative behind the LLM interface. Output is narrative text only and cannot authorise an action. | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_CHAT_DEPLOYMENT`. | No live call. Tests use a mock transport. Model output quality is not evaluated. |
| `FEATURE_OTEL_EXPORTER` | OFF | Adds an OTLP/HTTP span exporter. Every HTTP request produces an `http.request` span, which is exported. | `OTEL_EXPORTER_OTLP_ENDPOINT`. | Export is tested with an in-memory exporter. Delivery to a real collector is not verified. |
| `FEATURE_RLS` | OFF | PostgreSQL row-level security on all 23 tenant tables. Each transaction runs as the non-owner role `grid_rls_app` and sets `app.tenant_id` with `SET LOCAL`. Without a tenant no row is visible. | Migration `5a1c7e9b2d40` (applied by default). The app connects as a role that can `SET ROLE grid_rls_app`. | The Compose stack connects as the owner (superuser), so the flag is enforced only through the role switch. A separate non-superuser login is the stronger setup and is not provided. |
| `FEATURE_SHARED_RATE_LIMIT` | OFF | Rate-limit counters in Redis (sliding window, one atomic Lua script) shared by all replicas. On a Redis error the in-process window is used and a warning is logged. | `REDIS_URL`. Start the service with `docker compose --profile shared-rate-limit up -d redis`. | Redis is a single unreplicated container. The fallback means a Redis outage weakens the shared budget. |
| `FEATURE_LANGGRAPH_CHECKPOINTS` | OFF | LangGraph PostgreSQL checkpointer (`langgraph-checkpoint-postgres`). A run whose thread has a pending node re-enters that node from its checkpoint. Otherwise the run starts at its next node. The durable run rows are still written. | The Alembic migration `6b2f0d3c8e11` (creates the checkpoint tables, applied by default). The API lifespan opens the checkpointer. | Resume is tested for a node that is interrupted mid-run, using a simulated interruption on the real database. It is not tested with a process kill. |
| `FEATURE_REQUIRE_DB_TLS` | OFF | Refuses to start unless `DATABASE_URL` requests TLS (`ssl=require`, `verify-ca`, `verify-full`, or the `sslmode` equivalents). Production requires it. | A TLS parameter in `DATABASE_URL`. | Server-side TLS enforcement and certificate validation depend on the database setup, which is not provisioned here. |
| `FEATURE_EXPOSE_DOCS` | OFF | In production only: serves `/docs`, `/redoc` and `/openapi.json`. When OFF they return 404 in production. In development they are always served. | Nothing. | Serving them in production relies on network controls, which are not configured here. |
| `FEATURE_EXPOSE_METRICS` | OFF | In production only: mounts `/metrics`. When OFF it returns 404 in production. In development it is always served. | Nothing. | Same as above. Prometheus scraping is not configured. |

## Setting flags

Local (Compose), in `.env`:

```bash
FEATURE_SHARED_RATE_LIMIT=true
```

Then `docker compose --profile shared-rate-limit up -d --build`. Startup fails with a message that names the missing
configuration if a flag is set without it.

## Test coverage per flag

| Flag | OFF test | ON test |
|---|---|---|
| OIDC_JWKS | `test_flag_off_keeps_the_demo_dev_issuer` | `tests/unit/test_oidc.py` (valid token, wrong issuer, audience, expiry, missing or unknown kid, HS256 rejected, missing tenant claim) |
| AZURE_OPENAI_EMBEDDINGS | `test_embedder_selection_follows_the_flag` | `test_azure_embedder_posts_to_deployment_with_dimensions_and_sorts_by_index`, `test_azure_embedder_rejects_a_vector_of_the_wrong_width` |
| AZURE_OPENAI_CHAT | `test_llm_selection_follows_the_flag` | `test_azure_chat_returns_message_content_and_sends_system_and_user_roles` |
| OTEL_EXPORTER | `test_otel_flag_off_adds_no_exporter` | `test_otel_flag_on_exports_spans_to_the_configured_exporter` |
| RLS | `test_rls_off_keeps_the_owner_view_unchanged` | `test_rls_on_tenant_sees_only_its_rows_and_others_see_none`, `test_rls_blocks_cross_tenant_writes`, `test_every_tenant_table_has_rls_enabled_and_a_policy`, `test_rls_migration_is_idempotent_when_applied_twice` |
| SHARED_RATE_LIMIT | in-process limiter, existing `test_audit_and_rate_limit.py` | `test_shared_limit_outage_falls_back_to_in_process_window` (unit); `tests/integration/test_shared_rate_limit.py` (real Redis, opt-in) |
| LANGGRAPH_CHECKPOINTS | `test_checkpoints_flag_off_path_does_not_touch_the_checkpointer` | `test_checkpointed_run_resumes_from_its_pending_node` |
| REQUIRE_DB_TLS | default (no TLS check) | `test_refuses_production_without_db_tls_flag`, `test_flag_that_needs_an_external_account_refuses_without_configuration[...REQUIRE_DB_TLS...]`, `test_tls_detection_reads_ssl_and_sslmode` |
| EXPOSE_DOCS / EXPOSE_METRICS | `test_development_always_serves_docs`, `test_production_hides_docs_and_metrics_by_default` | `test_production_serves_docs_and_metrics_when_flags_are_on` |
