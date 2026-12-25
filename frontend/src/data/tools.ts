export interface ToolEntry {
  name: string;
  category: 'Backend' | 'Agents' | 'Data' | 'Frontend' | 'Platform' | 'Quality';
  version: string;
  role: string;
}

/**
 * Versions are the declared ranges from backend/pyproject.toml, mcp_server/Dockerfile and frontend/package.json.
 * The exact resolved versions used in the build are recorded in docs/test-report.md.
 */
export const TOOLS: ToolEntry[] = [
  { name: 'Python', category: 'Backend', version: '3.12', role: 'Runtime for the API, agents, workflows and MCP server (python:3.12-slim image).' },
  { name: 'FastAPI', category: 'Backend', version: '>=0.115', role: 'HTTP API, dependency injection, OpenAPI and Swagger UI.' },
  { name: 'Pydantic', category: 'Backend', version: '>=2.9', role: 'Request, response and agent-output validation. Every agent output is a typed model.' },
  { name: 'SQLAlchemy', category: 'Data', version: '>=2.0 (async)', role: 'Async ORM with tenant-scoped queries; NullPool for the demo.' },
  { name: 'asyncpg', category: 'Data', version: 'driver', role: 'PostgreSQL driver used by SQLAlchemy.' },
  { name: 'Alembic', category: 'Data', version: '>=1.13', role: 'Schema migrations, including the audit immutability trigger and HNSW index.' },
  { name: 'PostgreSQL + pgvector', category: 'Data', version: 'pg16, pgvector image', role: 'Relational store and vector index for knowledge chunks (cosine distance).' },
  { name: 'LangChain core and text splitters', category: 'Agents', version: '>=0.3', role: 'RecursiveCharacterTextSplitter for document chunking in the ingestion pipeline.' },
  { name: 'LangGraph', category: 'Agents', version: '>=0.2 (locked 1.3.6)', role: 'StateGraph for the incident workflow: quality, context, forecast, health, diagnose, mitigate, finalize.' },
  { name: 'LangGraph PostgreSQL checkpointer', category: 'Agents', version: '>=2.0 (locked 3.3.0)', role: 'Optional checkpoints in PostgreSQL behind FEATURE_LANGGRAPH_CHECKPOINTS. Off by default.' },
  { name: 'MCP (FastMCP)', category: 'Agents', version: '>=1.6,<2', role: 'Model Context Protocol server exposing the allowlisted tools. Pinned to 1.x because 2.x renamed the API.' },
  { name: 'PyJWT', category: 'Platform', version: '>=2.9 (locked 2.15.1)', role: 'HS256 demo tokens; RS256 with issuer, audience, expiry and kid checks behind FEATURE_OIDC_JWKS.' },
  { name: 'Redis', category: 'Platform', version: '>=5.0 (locked 8.2.1)', role: 'Shared rate-limit window behind FEATURE_SHARED_RATE_LIMIT. Compose profile only.' },
  { name: 'psycopg', category: 'Data', version: '>=3.2 (locked 3.3.11)', role: 'PostgreSQL driver for the LangGraph checkpointer.' },
  { name: 'prometheus-client', category: 'Platform', version: '>=0.21', role: 'Counters and histograms exposed at /metrics.' },
  { name: 'OpenTelemetry SDK', category: 'Platform', version: '>=1.27 (locked 1.46.2)', role: 'Request spans; OTLP/HTTP export behind FEATURE_OTEL_EXPORTER.' },
  { name: 'Docker Compose', category: 'Platform', version: 'v2', role: 'Runs postgres, api, mcp and web with healthchecks.' },
  { name: 'nginx (unprivileged)', category: 'Platform', version: '1.27-alpine, non-root', role: 'Serves the built SPA on port 8080 with a read-only root filesystem, proxies /api and exposes /docs and /openapi.json.' },
  { name: 'Azure Bicep', category: 'Platform', version: 'compiled with Bicep CLI 0.49.2, not deployed', role: 'Container Apps with managed identities, Key Vault references, PostgreSQL Flexible Server with pgvector and TLS, Azure OpenAI embedding deployment.' },
  { name: 'React', category: 'Frontend', version: '^18.3.1', role: 'UI components and routing state.' },
  { name: 'react-router-dom', category: 'Frontend', version: '^7.18.8', role: 'Client-side routes for domain screens and the Knowledge Base. Upgraded from 6.x in phase 2 to clear npm audit advisories.' },
  { name: 'Recharts', category: 'Frontend', version: '^2.13.3', role: 'Charts for health scores and forecast bands.' },
  { name: 'Vite', category: 'Frontend', version: '^5.4.11', role: 'Dev server and production build.' },
  { name: 'TypeScript', category: 'Frontend', version: '^5.6.3', role: 'Strict type checking across the UI.' },
  { name: 'Vitest + Testing Library', category: 'Quality', version: '^2.1.8', role: 'Frontend unit tests in jsdom.' },
  { name: 'pytest', category: 'Quality', version: '>=8 (locked 9.2.0)', role: 'Backend unit, integration, security, failure, contract and eval suites.' },
  { name: 'Ruff', category: 'Quality', version: '>=0.6 (locked 0.17.8)', role: 'Backend lint. Run as ruff check app tests alembic.' },
  { name: 'pip-audit and npm audit', category: 'Quality', version: 'run on demand', role: 'Dependency vulnerability checks on the backend lock file and on the production npm tree.' },
  { name: 'Playwright', category: 'Quality', version: 'capture script only', role: 'Drives the running stack to capture screenshots into docs/screenshots.' },
];
