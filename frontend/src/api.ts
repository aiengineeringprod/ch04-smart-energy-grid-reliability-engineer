export interface Problem {
  type?: string;
  title: string;
  status: number;
  detail?: unknown;
  code?: string;
  correlation_id?: string;
}

export class ApiError extends Error {
  status: number;
  problem: Problem;
  constructor(problem: Problem) {
    super(problem.title);
    this.status = problem.status;
    this.problem = problem;
  }
}

export const API_BASE = '/api';
let currentToken: string | null = null;

export function setToken(token: string | null): void {
  currentToken = token;
}

export function getToken(): string | null {
  return currentToken;
}

export interface ApiOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE';
  body?: unknown;
  headers?: Record<string, string>;
  allowStatus?: number[];
}

export async function api<T>(path: string, opts: ApiOptions = {}): Promise<T> {
  const headers: Record<string, string> = { accept: 'application/json', ...(opts.headers ?? {}) };
  if (opts.body !== undefined) headers['content-type'] = 'application/json';
  if (currentToken) headers.authorization = `Bearer ${currentToken}`;
  const res = await fetch(API_BASE + path, {
    method: opts.method ?? 'GET',
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok && !(opts.allowStatus ?? []).includes(res.status)) {
    throw new ApiError(
      data && typeof data === 'object' && 'title' in data
        ? (data as Problem)
        : { title: res.statusText || 'Request failed', status: res.status },
    );
  }
  return data as T;
}

export function newIdempotencyKey(): string {
  const random = Math.random().toString(16).slice(2);
  return `ui-${Date.now().toString(16)}-${random}`.padEnd(12, '0');
}

export function describeError(err: unknown): string {
  if (err instanceof ApiError) {
    const code = err.problem.code ? ` [${err.problem.code}]` : '';
    const detail = typeof err.problem.detail === 'string' ? `: ${err.problem.detail}` : '';
    return `${err.problem.title}${code}${detail}`;
  }
  return err instanceof Error ? err.message : 'Unexpected error';
}
