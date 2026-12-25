"""Capture README screenshots from the running docker compose stack.

Usage (stack must be up: docker compose up -d --build):

    pip install playwright && python -m playwright install chromium
    python scripts/capture_screenshots.py

Environment:
    BASE_URL   web origin, default http://localhost:3004

Drives the real primary workflow (diagnose, draft, approve, execute, audit) with synthetic demo data
and writes PNG files into docs/screenshots/. Nothing here talks to a real utility system.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:3004").rstrip("/")
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
VIEWPORT = {"width": 1440, "height": 900}
TIMEOUT = 60_000


def select_role(page: Page, role: str) -> None:
    page.select_option('select[aria-label="Role"]', role)
    page.wait_for_selector('[data-testid="session"]:has-text("signed in")', timeout=TIMEOUT)


def shot(page: Page, name: str) -> None:
    page.wait_for_timeout(900)  # let entrance animations settle
    page.screenshot(path=str(OUT / name), full_page=True)
    print(f"captured {name}")


def goto(page: Page, path: str) -> None:
    page.goto(f"{BASE}{path}", wait_until="networkidle")
    page.wait_for_selector('[data-testid="session"]:has-text("signed in")', timeout=TIMEOUT)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport=VIEWPORT)

        goto(page, "/")
        select_role(page, "operator")
        page.wait_for_selector(".kpi", timeout=TIMEOUT)
        shot(page, "01-dashboard.png")

        goto(page, "/assets")
        page.wait_for_selector('[data-testid="asset-table"]', timeout=TIMEOUT)
        shot(page, "02-assets-health.png")

        goto(page, "/forecasts")
        page.click("text=Run forecast")
        page.wait_for_selector('[data-testid="mae-delta"]', timeout=TIMEOUT)
        shot(page, "03-forecast-bands.png")

        goto(page, "/incidents")
        page.select_option('select[aria-label="Feeder"]', "FDR-N1")
        page.click("text=Run diagnosis")
        page.wait_for_selector('[data-testid^="hypothesis-"]', timeout=TIMEOUT)
        shot(page, "04-incident-hypotheses.png")

        page.wait_for_selector('[data-testid="mitigation-table"]', timeout=TIMEOUT)
        page.locator('[data-testid="mitigation-table"] button:has-text("Create draft")').first.click()
        page.wait_for_selector('[data-testid="mitigation-table"] >> text=Pending approval', timeout=TIMEOUT)
        shot(page, "05-mitigations-and-draft.png")

        goto(page, "/approvals")
        select_role(page, "supervisor")
        page.wait_for_selector('[data-testid="approval-table"]', timeout=TIMEOUT)
        shot(page, "06-approval-gate.png")

        page.locator('[data-testid="approval-table"] button:has-text("Approve")').first.click()
        page.wait_for_selector('[data-testid="approval-table"] >> text=Approved', timeout=TIMEOUT)
        page.locator('[data-testid="approval-table"] button:has-text("Execute via CMMS adapter")').first.click()
        page.wait_for_selector('[data-testid="approval-table"] >> text=Work order succeeded', timeout=TIMEOUT)
        shot(page, "07-execution-after-approval.png")

        goto(page, "/audit")
        select_role(page, "supervisor")
        page.wait_for_selector('select[aria-label="Incident"]', timeout=TIMEOUT)
        page.select_option('select[aria-label="Incident"]', index=1)
        page.wait_for_selector('[data-testid="chain-valid"]', timeout=TIMEOUT)
        shot(page, "08-audit-chain.png")

        goto(page, "/operations")
        shot(page, "09-operations-safety.png")

        goto(page, "/ingestion")
        shot(page, "10-ingestion-knowledge.png")

        goto(page, "/kb/glossary")
        page.wait_for_selector('[data-testid="glossary-list"]', timeout=TIMEOUT)
        shot(page, "11-kb-glossary.png")

        goto(page, "/kb/about")
        shot(page, "12-kb-about.png")

        goto(page, "/kb/tools")
        shot(page, "13-kb-tools-frameworks.png")

        goto(page, "/kb/code")
        shot(page, "14-kb-explain-code.png")

        goto(page, "/kb/api")
        page.wait_for_selector('[data-testid="api-count"]', timeout=TIMEOUT)
        shot(page, "15-kb-api-reference.png")

        goto(page, "/kb/quiz")
        shot(page, "16-kb-check-understanding.png")

        page.goto(f"{BASE}/docs", wait_until="networkidle")
        page.wait_for_selector("text=Smart Energy Grid Reliability Engineer API", timeout=TIMEOUT)
        shot(page, "17-swagger-ui.png")

        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
