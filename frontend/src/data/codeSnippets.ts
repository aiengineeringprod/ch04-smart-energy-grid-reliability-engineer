/**
 * Verbatim excerpts from the repository, shown on the Explain the Code page.
 * backend/tests/unit/test_docs_consistency.py checks that every line of every excerpt
 * still appears in the named source file, so these cannot drift silently.
 */
export interface CodeSnippet {
  id: string;
  title: string;
  file: string;
  why: string;
  lines: string[];
}

export const CODE_SNIPPETS: CodeSnippet[] = [
  {
    id: 'separation-of-duties',
    title: 'Separation of duties on approval',
    file: 'backend/app/services/work_orders.py',
    why: 'The requester can never approve their own work order. The check runs on the server, not in the UI.',
    lines: [
      'if principal.subject == approval.requested_by:',
      'raise ProblemError(403, "separation_of_duties", "Requester cannot approve their own request")',
    ],
  },
  {
    id: 'single-use-token',
    title: 'Single-use approval token stored as a hash',
    file: 'backend/app/services/work_orders.py',
    why: 'The token is returned once. Only its SHA-256 hash is stored, so a database leak does not expose a usable token.',
    lines: [
      'token = secrets.token_urlsafe(32)',
      'approval.token_hash = token_hash(token)',
    ],
  },
  {
    id: 'tool-dispatch',
    title: 'Tool dispatch: allowlist, schema, policy, timeout',
    file: 'backend/app/tools/registry.py',
    why: 'Agents and MCP clients can only call registered tools. Each call is validated, authorized and time-boxed.',
    lines: [
      'spec = ALLOWLIST.get(name)',
      'payload = spec.input_model.model_validate(arguments)',
      'await authorize(',
      'result = await asyncio.wait_for(spec.handler(ctx, payload), timeout=spec.timeout_s)',
    ],
  },
  {
    id: 'hash-chain',
    title: 'Hash-chained audit events',
    file: 'backend/app/core/audit.py',
    why: 'Each event hashes its predecessor. Editing one row breaks every later hash, and verify_chain reports it.',
    lines: [
      'return hashlib.sha256(_canonical(prev_hash, fields).encode()).hexdigest()',
    ],
  },
  {
    id: 'injection-quarantine',
    title: 'Prompt-injection quarantine during ingestion',
    file: 'backend/app/ingestion/pipeline.py',
    why: 'Document chunks that look like instructions to models or control systems are quarantined, not embedded.',
    lines: [
      'return any(p.search(text) for p in INJECTION_PATTERNS)',
    ],
  },
];
