"""Structured JSON logs, Prometheus metrics and OpenTelemetry spans.

Every log line carries trace_id, correlation_id, workflow_id, agent_name, tool_name and outcome
when they are known. Sensitive fields are redacted before they are emitted.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from prometheus_client import Counter, Histogram

from app.core.config import get_settings
from app.core.context import actor_var, correlation_id_var, trace_id_var
from app.core.redaction import redact_mapping

LOG_FIELDS = ("workflow_id", "agent_name", "tool_name", "outcome", "event")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": trace_id_var.get(),
            "correlation_id": correlation_id_var.get(),
            "actor": actor_var.get(),
        }
        for field in LOG_FIELDS:
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)[-2000:]
        return json.dumps(redact_mapping(payload), default=str)


def configure_logging() -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(get_settings().log_level.upper())


_provider_installed = False


def build_tracer_provider(
    settings=None, features=None, extra_processors=(), otlp_exporter=None,  # type: ignore[no-untyped-def]
) -> TracerProvider:
    """Create a TracerProvider. With FEATURE_OTEL_EXPORTER=true an OTLP/HTTP exporter is attached to
    OTEL_EXPORTER_OTLP_ENDPOINT. ``otlp_exporter`` lets tests inject an exporter without network I/O.
    Processors are added to the provider; the global provider is set by ``configure_tracing``."""
    from app.core.features import get_features

    settings = settings or get_settings()
    features = features or get_features()
    provider = TracerProvider(resource=Resource.create({"service.name": "smart-energy-grid-api"}))
    if settings.otel_console:
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    if features.otel_exporter:
        exporter = otlp_exporter
        if exporter is None:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint)
        provider.add_span_processor(BatchSpanProcessor(exporter))
    for processor in extra_processors:
        provider.add_span_processor(processor)
    return provider


def configure_tracing() -> None:
    global _provider_installed
    if _provider_installed:
        return
    trace.set_tracer_provider(build_tracer_provider())
    _provider_installed = True


def tracer() -> trace.Tracer:
    return trace.get_tracer("smart-energy-grid")


HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
HTTP_LATENCY = Histogram("http_request_duration_seconds", "HTTP latency", ["route"])
WORKFLOW_DURATION = Histogram("workflow_duration_seconds", "Workflow duration", ["kind", "outcome"])
AGENT_TRANSITIONS = Counter("workflow_transitions_total", "Workflow state transitions", ["from_status", "to_status"])
APPROVALS = Counter("approvals_total", "Approval decisions", ["decision"])
POLICY_DENIALS = Counter("policy_denials_total", "Policy denials", ["rule"])
TOOL_FAILURES = Counter("tool_failures_total", "Tool or adapter failures", ["tool", "kind"])
UNKNOWN_OUTCOMES = Counter("unknown_outcomes_total", "Side effects with unknown outcome", ["adapter"])
RETRIES = Counter("retries_total", "Retries", ["operation"])
