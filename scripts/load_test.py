"""Fixed-concurrency load test for the primary read endpoints and one write path.

Run against the local compose stack (single host). The numbers are local single-host measurements, not capacity
claims for any production environment.

    python scripts/load_test.py --base-url http://localhost:8004 --concurrency 8 --requests 400

Each worker logs in with its own demo subject, so the per-token rate limit (RATE_LIMIT_PER_MINUTE) applies per
worker. 429 responses are counted separately and are not treated as server errors.
Uses only synthetic demo data; the write path ingests one telemetry batch per request with a unique batch_id.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import sys
import time
import uuid
from dataclasses import dataclass, field

import httpx


@dataclass
class Stats:
    latencies_ms: dict[str, list[float]] = field(default_factory=dict)
    status: dict[str, dict[int, int]] = field(default_factory=dict)
    transport_errors: int = 0

    def record(self, name: str, status: int | None, elapsed_ms: float) -> None:
        if status is None:
            self.transport_errors += 1
            return
        self.latencies_ms.setdefault(name, []).append(elapsed_ms)
        bucket = self.status.setdefault(name, {})
        bucket[status] = bucket.get(status, 0) + 1


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return ordered[index]


async def login(client: httpx.AsyncClient, subject: str) -> dict[str, str]:
    r = await client.post("/v1/auth/dev-token", json={"subject": subject, "tenant": "north-utility",
                                                       "roles": ["operator"]})
    r.raise_for_status()
    return {"authorization": f"Bearer {r.json()['access_token']}"}


async def discover_asset(client: httpx.AsyncClient, headers: dict[str, str]) -> str:
    r = await client.get("/v1/assets", params={"limit": 1}, headers=headers)
    r.raise_for_status()
    return r.json()["items"][0]["code"]


async def one_request(client: httpx.AsyncClient, stats: Stats, name: str, method: str, path: str,
                      headers: dict[str, str], body: dict | None = None, params: dict | None = None) -> None:
    started = time.perf_counter()
    try:
        r = await client.request(method, path, headers=headers, json=body, params=params)
        status: int | None = r.status_code
    except httpx.HTTPError:
        status = None
    stats.record(name, status, (time.perf_counter() - started) * 1000)


def telemetry_body(asset_code: str) -> dict:
    now = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=2)
    return {
        "batch_id": f"load-{uuid.uuid4().hex}",
        "samples": [{"asset_code": asset_code, "metric": "load_kw", "value": 420.0, "unit": "kW",
                     "event_time": now.isoformat(), "source": "scada", "sampling_interval_s": 3600}],
    }


async def worker(client: httpx.AsyncClient, stats: Stats, subject: str, quota: int, asset_code_holder: list[str]) -> None:
    headers = await login(client, subject)
    if not asset_code_holder:
        asset_code_holder.append(await discover_asset(client, headers))
    asset = asset_code_holder[0]
    for i in range(quota):
        if i % 4 == 0:
            await one_request(client, stats, "write POST /v1/telemetry/batches", "POST", "/v1/telemetry/batches",
                              headers, body=telemetry_body(asset))
        elif i % 4 == 1:
            await one_request(client, stats, "read GET /v1/assets", "GET", "/v1/assets", headers,
                              params={"limit": 50})
        elif i % 4 == 2:
            await one_request(client, stats, "read GET /v1/incidents", "GET", "/v1/incidents", headers,
                              params={"limit": 20})
        else:
            await one_request(client, stats, "read GET /v1/assets/{code}/health", "GET",
                              f"/v1/assets/{asset}/health", headers)


async def run(base_url: str, concurrency: int, requests: int, timeout: float) -> dict:
    stats = Stats()
    asset_holder: list[str] = []
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(base_url=base_url, timeout=timeout, limits=limits) as client:
        quota = max(1, requests // concurrency)
        started = time.perf_counter()
        tasks = [asyncio.create_task(worker(client, stats, f"load.operator{n}@demo.local", quota, asset_holder))
                 for n in range(concurrency)]
        await asyncio.gather(*tasks)
        elapsed = time.perf_counter() - started

    total = sum(sum(s.values()) for s in stats.status.values()) + stats.transport_errors
    server_errors = sum(count for s in stats.status.values() for code, count in s.items() if code >= 500)
    throttled = sum(count for s in stats.status.values() for code, count in s.items() if code == 429)
    timeouts_and_transport = stats.transport_errors
    report = {
        "base_url": base_url,
        "concurrency": concurrency,
        "requests": total,
        "duration_s": round(elapsed, 2),
        "throughput_rps": round(total / elapsed, 1) if elapsed else None,
        "error_rate_5xx_or_transport": round((server_errors + timeouts_and_transport) / total, 4) if total else None,
        "throttled_429": throttled,
        "per_endpoint": {},
    }
    for name in sorted(set(stats.latencies_ms) | set(stats.status)):
        lat = stats.latencies_ms.get(name, [])
        report["per_endpoint"][name] = {
            "count": sum(stats.status.get(name, {}).values()),
            "status": {str(k): v for k, v in sorted(stats.status.get(name, {}).items())},
            "p50_ms": round(percentile(lat, 50), 1),
            "p95_ms": round(percentile(lat, 95), 1),
        }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://localhost:8004")
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--requests", type=int, default=400)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--output", help="optional path for the JSON report")
    args = parser.parse_args()
    report = asyncio.run(run(args.base_url, args.concurrency, args.requests, args.timeout))
    text = json.dumps(report, indent=2)
    print(text)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
