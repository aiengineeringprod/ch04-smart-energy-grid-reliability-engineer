"""Versioned Pydantic v2 schemas for every API boundary and every agent output (PRD section 8)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Metric = Literal["load_kw", "temperature_c", "oil_gas_ppm"]
Source = Literal["scada", "ami"]
WorkflowStatus = Literal[
    "created",
    "quality_checked",
    "context_loaded",
    "forecast_ready",
    "health_scored",
    "diagnosed",
    "mitigations_proposed",
    "awaiting_review",
    "completed",
    "cancelled",
    "failed",
    "timed_out",
]
WorkOrderStatus = Literal[
    "draft", "pending_approval", "rejected", "approved", "executing", "succeeded", "failed", "unknown_outcome"
]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


# ---- Telemetry ---------------------------------------------------------------------------
class TelemetrySampleIn(Model):
    asset_code: str = Field(min_length=1, max_length=40, examples=["TX-N1-01"])
    metric: Metric
    value: float
    unit: str = Field(max_length=16, examples=["kW"])
    event_time: dt.datetime = Field(description="Business/event time, timezone-aware (UTC)")
    source: Source = "scada"
    sampling_interval_s: int = Field(default=3600, ge=1, le=86400)


class TelemetryBatchIn(Model):
    batch_id: str = Field(min_length=1, max_length=80, description="Idempotency key for the batch")
    samples: list[TelemetrySampleIn] = Field(min_length=1, max_length=5000)


class RejectedSample(Model):
    index: int
    asset_code: str
    reason: str


class TelemetryBatchOut(Model):
    batch_id: str
    accepted: int
    duplicates: int
    rejected: list[RejectedSample]
    replayed: bool = Field(description="True when the same batch_id was submitted before")


# ---- Assets, health, forecast ---------------------------------------------------------------
class FactorOut(Model):
    name: str
    weight: float
    contribution: float
    detail: str


class AssetOut(Model):
    id: uuid.UUID
    code: str
    asset_type: str
    feeder_code: str
    install_year: int
    rated_kva: int
    condition_index: float
    failure_count_24m: int
    last_maintenance_at: dt.datetime | None


class AssetHealthOut(Model):
    asset_code: str
    health_score: float = Field(description="0..100, higher is healthier")
    risk_band: Literal["low", "elevated", "high"]
    confidence: Literal["low", "medium", "high"]
    factors: list[FactorOut]
    model_version: str
    as_of: dt.datetime
    data_quality: dict[str, Any]
    evidence_refs: list[dict[str, Any]]


class ForecastIn(Model):
    feeder_code: str = Field(min_length=1, max_length=40)
    horizon_hours: int = Field(default=24, ge=1, le=48)
    as_of: dt.datetime | None = None


class ForecastPoint(Model):
    at: dt.datetime
    p10: float
    p50: float
    p90: float


class ForecastOut(Model):
    id: uuid.UUID
    feeder_code: str
    as_of: dt.datetime
    horizon_hours: int
    model: str
    baseline: str
    points: list[ForecastPoint]
    metrics: dict[str, Any]
    provenance: dict[str, Any]


# ---- Incidents / workflows -------------------------------------------------------------
class IncidentIn(Model):
    feeder_code: str = Field(min_length=1, max_length=40)
    as_of: dt.datetime | None = None
    window_hours: int = Field(default=24, ge=1, le=168)
    start_paused: bool = Field(default=False, description="Create the run paused; resume it explicitly")


class EvidenceRef(Model):
    kind: Literal["alarm", "telemetry", "weather", "maintenance", "chunk", "forecast"]
    ref_id: str
    observed_at: dt.datetime | None = None
    summary: str
    trusted: bool = True


class Hypothesis(Model):
    key: str
    title: str
    rank: int
    score: float
    confidence: Literal["low", "medium", "high"]
    evidence: list[EvidenceRef]
    topology_version: int
    observation_window: dict[str, dt.datetime]
    asset_code: str | None = None


class StepOut(Model):
    name: str
    status: str
    started_at: dt.datetime | None = None
    finished_at: dt.datetime | None = None


class WorkflowRunOut(Model):
    id: uuid.UUID
    kind: str
    status: WorkflowStatus
    current_node: str | None
    paused: bool
    cancel_requested: bool
    feeder_code: str | None
    steps: list[StepOut]
    error: str | None
    correlation_id: str
    trace_id: str
    created_at: dt.datetime
    updated_at: dt.datetime


class TransitionOut(Model):
    from_status: str
    to_status: str
    node: str | None
    at: dt.datetime
    detail: dict[str, Any]


class IncidentOut(Model):
    id: uuid.UUID
    run_id: uuid.UUID
    feeder_code: str
    status: str
    as_of: dt.datetime
    window_start: dt.datetime
    topology_version: int
    hypotheses: list[Hypothesis]
    data_quality: dict[str, Any]
    narrative: str
    provenance: dict[str, Any]
    created_at: dt.datetime


class MitigationIn(Model):
    hypothesis_key: str | None = None


class MitigationOut(Model):
    id: uuid.UUID
    incident_id: uuid.UUID
    hypothesis_key: str
    kind: Literal["inspection", "maintenance_window", "load_transfer_advisory"]
    title: str
    description: str
    asset_code: str | None
    constraints: list[str]
    risks: list[str]
    evidence_refs: list[dict[str, Any]]
    confidence: float
    uncertainty: str
    requires_approval: bool
    status: str


# ---- Work orders and approvals -------------------------------------------------------
class WorkOrderDraftIn(Model):
    mitigation_id: uuid.UUID
    priority: Literal["routine", "urgent"] = "routine"


class WorkOrderOut(Model):
    id: uuid.UUID
    mitigation_id: uuid.UUID
    incident_id: uuid.UUID
    title: str
    asset_code: str | None
    priority: str
    status: WorkOrderStatus
    ack_ref: str | None
    last_error: str | None
    requested_by: str
    approval_id: uuid.UUID | None
    created_at: dt.datetime
    updated_at: dt.datetime


class ApprovalOut(Model):
    id: uuid.UUID
    work_order_id: uuid.UUID
    action: str
    target_id: str
    params_hash: str
    requested_by: str
    status: Literal["pending", "approved", "rejected", "expired"]
    approver: str | None
    decision_reason: str | None
    expires_at: dt.datetime
    consumed: bool
    created_at: dt.datetime


class ApprovalDecisionIn(Model):
    decision: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=500)


class ApprovalDecisionOut(ApprovalOut):
    approval_token: str | None = Field(
        default=None, description="Returned once to the approver. Required to execute. Stored only as a hash."
    )


class ExecuteIn(Model):
    approval_token: str = Field(min_length=16, max_length=200)


class ReconcileOut(Model):
    work_order_id: uuid.UUID
    status: WorkOrderStatus
    reconciled: bool
    detail: str


# ---- Audit, ops, ingestion, knowledge ---------------------------------------------------
class AuditEventOut(Model):
    id: int
    actor: str
    action: str
    resource_type: str
    resource_id: str
    policy_decision: str
    approval_id: uuid.UUID | None
    outcome: str
    correlation_id: str
    details: dict[str, Any]
    prev_hash: str
    hash: str
    created_at: dt.datetime


class AuditIncidentOut(Model):
    incident_id: uuid.UUID
    chain_valid: bool
    events: list[AuditEventOut]


class EmergencyStopIn(Model):
    enabled: bool
    reason: str = Field(default="", max_length=240)


class OpsStatusOut(Model):
    emergency_stop: bool
    read_only: bool
    reason: str
    updated_by: str
    updated_at: dt.datetime | None
    adapter_fault_mode: str
    embedding_provider: str


class IngestionJobOut(Model):
    id: uuid.UUID
    source: str
    status: str
    documents: int
    chunks_written: int
    chunks_quarantined: int
    embedder: str
    error: str | None
    started_at: dt.datetime
    finished_at: dt.datetime | None


class KnowledgeHit(Model):
    document_id: str
    source: str
    chunk_index: int
    content: str
    score: float
    trusted: bool
    delimited_content: str = Field(description="Content wrapped as untrusted data for prompts")


class ProblemOut(Model):
    type: str
    title: str
    status: int
    detail: Any | None = None
    instance: str | None = None
    correlation_id: str | None = None
    code: str | None = None
