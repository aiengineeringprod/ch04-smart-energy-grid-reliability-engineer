export interface Term {
  term: string;
  category: 'Grid' | 'Agentic' | 'Safety' | 'Data & ML' | 'Platform';
  definition: string;
}

export const GLOSSARY: Term[] = [
  { term: 'SCADA', category: 'Grid', definition: 'Supervisory control and data acquisition: operational telemetry from substations and field devices. This platform reads only synthetic SCADA-shaped data.' },
  { term: 'AMI', category: 'Grid', definition: 'Advanced metering infrastructure: smart meter readings. Used here as a load signal source; no customer data is included.' },
  { term: 'Substation', category: 'Grid', definition: 'A site where voltage is transformed and feeders are energised. Each demo tenant has one primary substation.' },
  { term: 'Feeder', category: 'Grid', definition: 'A distribution circuit fed from a substation. Carries operating constraints such as rated capacity, maximum transfer and minimum voltage.' },
  { term: 'Grid asset', category: 'Grid', definition: 'A transformer, line section or breaker tracked for condition, age, maintenance and failure history.' },
  { term: 'Topology version', category: 'Grid', definition: 'The version of the signed network model used for a conclusion. Every hypothesis records the version it was based on.' },
  { term: 'Asset health score', category: 'Grid', definition: 'A 0 to 100 score where higher is healthier. It is the sum of weighted, named risk factors, so each point can be explained.' },
  { term: 'Thermal z-score', category: 'Data & ML', definition: 'How far the last three hours of winding temperature sit from a seven-day baseline, measured in standard deviations.' },
  { term: 'Telemetry gap', category: 'Data & ML', definition: 'Hours in which an asset produced no samples. Gaps are a data-quality problem first, not evidence of a healthy asset.' },
  { term: 'Stale data', category: 'Data & ML', definition: 'Telemetry older than the freshness threshold (60 minutes by default). Stale data caps confidence at low.' },
  { term: 'Data-quality score', category: 'Data & ML', definition: 'A 0 to 1 score combining completeness and freshness. It limits how confident any conclusion may be.' },
  { term: 'P10 / P50 / P90', category: 'Data & ML', definition: 'Forecast percentiles: P50 is the central estimate; P10 and P90 bound an 80 percent uncertainty band.' },
  { term: 'MAE and MAPE', category: 'Data & ML', definition: 'Mean absolute error (in kW) and mean absolute percentage error. Used to compare the model with a baseline on a holdout window.' },
  { term: 'Seasonal-naive baseline', category: 'Data & ML', definition: 'A forecast that repeats the last 24 hours. A model must be at least as accurate as this to justify its complexity.' },
  { term: 'Agent', category: 'Agentic', definition: 'A bounded module with one responsibility and a typed output. Agents here never execute model output and never change equipment.' },
  { term: 'Orchestrator (LangGraph)', category: 'Agentic', definition: 'The state graph that runs the agents in order, validates every transition and persists it before the next step.' },
  { term: 'Hypothesis', category: 'Agentic', definition: 'A ranked explanation of an incident, such as thermal stress or a storm-driven line fault, with evidence and a confidence label.' },
  { term: 'Evidence reference', category: 'Agentic', definition: 'A pointer to a source record (alarm, telemetry, weather, forecast, document chunk) that supports a claim.' },
  { term: 'Mitigation proposal', category: 'Agentic', definition: 'A suggested inspection, maintenance window or load-transfer advisory with constraints, risks and uncertainty. It always requires approval.' },
  { term: 'Advisory', category: 'Safety', definition: 'A recommendation for operators to evaluate under their own approved procedure. The platform never issues switching instructions.' },
  { term: 'Work order (draft)', category: 'Safety', definition: 'A maintenance request that stays a draft until a different supervisor approves it.' },
  { term: 'Approval token', category: 'Safety', definition: 'A single-use secret, shown once to the approver, that is required to execute an approved work order. Only its hash is stored.' },
  { term: 'Separation of duties', category: 'Safety', definition: 'The requester of an action cannot approve or execute that same action.' },
  { term: 'Unknown outcome', category: 'Platform', definition: 'A state entered when a side effect may have happened but no response arrived. Work must be reconciled, never blindly retried.' },
  { term: 'Idempotency key', category: 'Platform', definition: 'A client-supplied key that makes a repeated request return the first result instead of repeating the side effect.' },
  { term: 'Emergency stop', category: 'Safety', definition: 'An admin switch that forces read-only mode. Every mutation is refused until it is released.' },
  { term: 'Read-only mode', category: 'Safety', definition: 'The safe state produced by the emergency stop. Reads still work so operators can see what happened.' },
  { term: 'Prompt injection', category: 'Agentic', definition: 'Instructions hidden in untrusted content, such as a maintenance note, that try to change an agent’s behaviour.' },
  { term: 'Untrusted content', category: 'Agentic', definition: 'Documents, notes and tool output. They are wrapped in explicit delimiters and treated as data only.' },
  { term: 'Allowlist', category: 'Platform', definition: 'The fixed set of tools an agent or MCP client may call. Anything else is refused with a 403.' },
  { term: 'MCP tool', category: 'Platform', definition: 'A tool exposed through the Model Context Protocol with an input schema, a permission and a side-effect class.' },
  { term: 'pgvector', category: 'Data & ML', definition: 'A PostgreSQL extension that stores embeddings and supports nearest-neighbour search inside the same database.' },
  { term: 'RAG (retrieval-augmented generation)', category: 'Agentic', definition: 'Fetching relevant passages and giving them to a model as data. Here it retrieves engineering guides for evidence.' },
  { term: 'Tenant isolation', category: 'Platform', definition: 'Every query is scoped to the caller’s tenant. Cross-tenant identifiers return 404, which reveals nothing about existence.' },
  { term: 'Hash chain', category: 'Platform', definition: 'Each audit event stores the hash of the one before it, so any edit breaks verification. Combined with a database trigger it makes the trail append-only.' },
  { term: 'OIDC / JWT', category: 'Platform', definition: 'OpenID Connect identity and signed JSON Web Tokens. Production validates RS256 tokens from the configured issuer; the demo issuer is refused there.' },
];
