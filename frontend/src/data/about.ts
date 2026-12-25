export const ABOUT = {
  title: 'Smart Energy Grid Reliability Engineer',
  chapter: {
    number: '04',
    book: 'Mastering Agentic AI Engineering: A Complete Reference',
    domain: 'Energy, utilities and critical infrastructure',
  },
  purpose:
    'An agentic decision-support platform for grid operators. It correlates telemetry, forecasts load stress, scores asset health, ranks incident hypotheses with evidence, proposes constrained mitigations and routes approved maintenance work orders. It never controls physical equipment.',
  users: ['Grid control-room operator', 'Distribution asset reliability engineer', 'Field maintenance planner', 'Grid operations supervisor and safety officer'],
  scope: [
    'Synthetic SCADA/AMI-shaped telemetry ingestion with unit, range and clock-skew validation',
    'Data-quality scoring: stale samples, gaps and confidence caps',
    'Hour-of-day load forecast with P10/P50/P90 bands and a seasonal-naive baseline',
    'Explainable asset health scores with named factors',
    'Incident diagnosis (LangGraph) with evidence, topology version and observation window',
    'Constrained mitigation proposals and approval-gated draft work orders',
    'Immutable, hash-chained audit trail, emergency stop, and an MCP server with an allowlist',
  ],
  nonGoals: [
    'No switching, protection, dispatch or set-point commands, now or in future versions of this demo',
    'No SCADA/OT write path and no connection to any operational network',
    'No real utility, customer, or credential data in the repository',
    'No autonomous action: every consequential step needs a different human approver',
  ],
  readiness: [
    { area: 'Domain rules and state machines', status: 'Implemented and unit-tested' },
    { area: 'REST API, auth, policy, audit', status: 'Implemented and integration-tested against PostgreSQL + pgvector' },
    { area: 'MCP server (FastMCP)', status: 'Implemented; contract-tested; exercised through the same registry' },
    { area: 'Docker Compose stack', status: 'Implemented; healthchecks verified locally' },
    { area: 'Azure deployment (Bicep)', status: 'Compiles with the Bicep CLI; not deployed; no Azure subscription or az CLI here' },
    { area: 'Feature flags and production guards', status: 'Implemented, default OFF, unit and integration tested; see docs/feature-flags.md and docs/production-readiness.md' },
    { area: 'Live Azure OpenAI embeddings', status: 'Adapter implemented, not exercised (no key, no network calls in tests)' },
    { area: 'OIDC with a real identity provider', status: 'Validation code present; not tested against a live IdP' },
    { area: 'Load, privacy and operational validation', status: 'Not performed. Not production ready.' },
  ],
  limitations: [
    'Workflows run inside the API request. A separate worker queue would be needed for long runs.',
    'The forecast model beats the seasonal-naive baseline on one feeder and is at parity on the other (see the test report).',
    'The work-order adapter is a simulated maintenance system with a ledger table; it touches no equipment.',
    'Rate limiting is per process (in memory). A shared store is needed for multiple replicas.',
  ],
};
