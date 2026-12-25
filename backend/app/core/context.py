"""Request-scoped context (correlation and trace identifiers) shared by logs, audit and traces."""

from __future__ import annotations

from contextvars import ContextVar

correlation_id_var: ContextVar[str | None] = ContextVar("correlation_id", default=None)
trace_id_var: ContextVar[str | None] = ContextVar("trace_id", default=None)
actor_var: ContextVar[str | None] = ContextVar("actor", default=None)
