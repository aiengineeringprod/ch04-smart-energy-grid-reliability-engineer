"""Incident Diagnosis Agent: ranks plausible hypotheses from alarms, weather, forecast and quality.

Every hypothesis carries evidence references (alarm, telemetry, weather, forecast, document chunk,
maintenance note), the topology version and the observation window. Confidence is capped at
"low" when the evidence depends on stale or low-quality telemetry (stale-data fail-safe).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import provenance
from app.core.security import Principal
from app.db.repositories import alarms_in_window, weather_in_window
from app.llm.client import get_llm
from app.tools.registry import ToolContext, call_tool

NO_SIGNAL = "no_significant_anomaly"


def _label(score: float) -> str:
    if score >= 0.8:
        return "high"
    if score >= 0.6:
        return "medium"
    return "low"


def _cap(label: str, capped: bool) -> str:
    return "low" if capped else label


class IncidentDiagnosisAgent:
    name = "incident_diagnosis_agent"

    async def run(
        self,
        session: AsyncSession,
        principal: Principal,
        feeder: Any,
        asset_ids: dict[str, uuid.UUID],
        as_of: dt.datetime,
        window_hours: int,
        quality: dict[str, Any],
        forecast: dict[str, Any] | None,
        health: list[dict[str, Any]],
        correlation_id: str,
    ) -> dict[str, Any]:
        tenant = principal.tenant_id
        start = as_of - dt.timedelta(hours=window_hours)
        feeder_asset_ids = list(asset_ids.values())
        code_by_id = {v: k for k, v in asset_ids.items()}
        alarms = await alarms_in_window(session, tenant, feeder_asset_ids, start, as_of)
        weather = await weather_in_window(session, tenant, feeder.region, start, as_of)
        stale = set(quality.get("stale_assets", []))
        gap_codes = {g["asset_code"] for g in quality.get("gap_assets", [])}
        ctx = ToolContext(session=session, principal=principal, correlation_id=correlation_id)

        async def knowledge(query: str) -> dict[str, Any] | None:
            result = await call_tool("search_knowledge", ctx, {"query": query, "k": 1})
            hits = result.model_dump()["hits"]  # type: ignore[union-attr]
            return hits[0] if hits else None

        hypotheses: list[dict[str, Any]] = []
        health_by_code = {h["asset_code"]: h for h in health}

        # H1: winding thermal stress on a transformer (temperature trend and TEMP_HIGH alarms).
        thermal_candidates = []
        for code, h in health_by_code.items():
            if not code.startswith("TX-"):
                continue
            z = float(h.get("data_quality", {}).get("thermal_z", 0.0))
            temp_alarms = [a for a in alarms if code_by_id.get(a.asset_id) == code and a.code == "TEMP_HIGH"]
            if z >= 2.0 or temp_alarms:
                thermal_candidates.append((code, z, temp_alarms))
        if thermal_candidates:
            code, z, temp_alarms = max(thermal_candidates, key=lambda c: (len(c[2]), c[1]))
            score = min(0.95, 0.5 + 0.1 * len(temp_alarms) + 0.05 * max(z, 0.0))
            evidence = [
                {"kind": "alarm", "ref_id": f"alarm:{a.id}", "observed_at": a.event_time.isoformat(),
                 "summary": f"{code} {a.code}: {a.message}", "trusted": True}
                for a in temp_alarms
            ]
            evidence.append({"kind": "telemetry", "ref_id": f"{code}:temperature_c",
                             "observed_at": as_of.isoformat(),
                             "summary": f"{code} temperature trend z-score {z:.2f} over last 3h vs prior 21h",
                             "trusted": True})
            hit = await knowledge("transformer winding temperature thermal stress cooling inspection")
            if hit:
                evidence.append({"kind": "chunk", "ref_id": f"{hit['document_id']}#{hit['chunk_index']}",
                                 "observed_at": None, "summary": f"Engineering guide {hit['source']} (retrieved)",
                                 "trusted": True})
            capped = code in stale or code in gap_codes
            hypotheses.append({"key": "thermal_stress", "title": f"Winding thermal stress on {code}", "score": round(score, 3),
                               "confidence": _cap(_label(score), capped), "evidence": evidence, "asset_code": code,
                               "_z": z})

        # H2: storm-driven line fault (fault current plus high wind inside the window).
        fault_alarms = [a for a in alarms if a.code == "FAULT_CURRENT"]
        max_wind = max(weather, key=lambda w: w.wind_kmh) if weather else None
        if fault_alarms and max_wind is not None and max_wind.wind_kmh >= 50:
            fa = fault_alarms[0]
            code = code_by_id.get(fa.asset_id, "unknown")
            score = min(0.9, 0.6 + max_wind.wind_kmh / 400.0)
            evidence = [
                {"kind": "alarm", "ref_id": f"alarm:{fa.id}", "observed_at": fa.event_time.isoformat(),
                 "summary": f"{code} {fa.code}: {fa.message}", "trusted": True},
                {"kind": "weather", "ref_id": f"weather:{max_wind.region}:{max_wind.observed_at.isoformat()}",
                 "observed_at": max_wind.observed_at.isoformat(),
                 "summary": f"Peak wind {max_wind.wind_kmh:.0f} km/h in {max_wind.region}", "trusted": True},
            ]
            hit = await knowledge("overhead line fault storm vegetation contact wind inspection")
            if hit:
                evidence.append({"kind": "chunk", "ref_id": f"{hit['document_id']}#{hit['chunk_index']}",
                                 "observed_at": None, "summary": f"Engineering guide {hit['source']} (retrieved)",
                                 "trusted": True})
            capped = code in stale or code in gap_codes
            hypotheses.append({"key": "line_fault_weather", "title": f"Storm-related line fault on {code}",
                               "score": round(score, 3), "confidence": _cap(_label(score), capped),
                               "evidence": evidence, "asset_code": code})

        # H3: feeder loading watch (forecast upper band against rated capacity).
        if forecast is not None:
            ratio = float(forecast.get("peak_p90_ratio", 0.0))
            if ratio >= 0.6:
                score = min(0.85, ratio)
                hypotheses.append({"key": "feeder_loading_watch",
                                   "title": f"Feeder {feeder.code} loading approaching rated capacity",
                                   "score": round(score, 3), "confidence": _label(score),
                                   "evidence": [{"kind": "forecast", "ref_id": forecast["forecast_id"],
                                                 "observed_at": as_of.isoformat(),
                                                 "summary": f"P90 peak is {ratio:.0%} of rated capacity", "trusted": True}],
                                   "asset_code": None, "_ratio": ratio})

        # H4: telemetry quality (always evaluated; stale data is a first-class hypothesis).
        if stale or gap_codes:
            score = min(0.75, 0.45 + 0.1 * len(stale) + 0.02 * len(gap_codes))
            evidence = [{"kind": "telemetry", "ref_id": f"quality:{feeder.code}", "observed_at": as_of.isoformat(),
                         "summary": f"stale={sorted(stale)} gaps={sorted(gap_codes)} score={quality.get('score')}",
                         "trusted": True}]
            hypotheses.append({"key": "telemetry_quality", "title": "Telemetry staleness or gaps may distort conclusions",
                               "score": round(score, 3), "confidence": "low", "evidence": evidence,
                               "asset_code": min(stale) if stale else None})

        if not hypotheses:
            hypotheses.append({"key": NO_SIGNAL, "title": "No significant anomaly in the window",
                               "score": 0.1, "confidence": "low",
                               "evidence": [{"kind": "telemetry", "ref_id": f"quality:{feeder.code}",
                                             "observed_at": as_of.isoformat(),
                                             "summary": "no alarm, forecast or quality trigger fired", "trusted": True}],
                               "asset_code": None})

        hypotheses.sort(key=lambda h: h["score"], reverse=True)
        topology_version = int(feeder.topology_version)
        out_h = []
        for rank, h in enumerate(hypotheses, start=1):
            h.pop("_z", None)
            h.pop("_ratio", None)
            out_h.append({
                "key": h["key"], "title": h["title"], "rank": rank, "score": h["score"], "confidence": h["confidence"],
                "evidence": h["evidence"], "topology_version": topology_version,
                "observation_window": {"start": start.isoformat(), "end": as_of.isoformat()},
                "asset_code": h.get("asset_code"),
            })
        facts = [f"FACT: rank {h['rank']} {h['title']} score {h['score']:.2f} confidence {h['confidence']}"
                 for h in out_h[:3]]
        narrative = await get_llm().complete(system="Summarise structured facts only.", user="\n".join(facts))
        return {
            "hypotheses": out_h,
            "narrative": narrative,
            "topology_version": topology_version,
            "window": {"start": start.isoformat(), "end": as_of.isoformat()},
            "alarm_count": len(alarms),
            "weather_samples": len(weather),
            "provenance": provenance(self.name, as_of, topology_version=topology_version),
        }
