"""Pull invitation events (delivered, bounced, complained, opened, clicked…) from Brevo's
statistics API and record them like webhook posts.

Brevo's webhook (id 2692244) was registered on 21 Nov 2026 and has not delivered a single
event since (the live endpoint answers 204 to a test post with the right secret, so the
loss is on the relay's side). Without these events a hard bounce or a spam complaint is
never recorded, so the one reminder a week later could go to an address that bounced or
complained. This pull is idempotent: `apply_provider_event` only fills empty timestamps.

Brevo API: GET /v3/smtp/statistics/events?event=<type>&days=<n>&limit=100&offset=<n>
(the account allows API calls from the server's IP only).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.outreach.service import apply_provider_event

log = structlog.get_logger(__name__)

BASE = "https://api.brevo.com/v3/smtp/statistics/events"
PAGE = 100
MAX_PAGES = 50  # 5,000 events of one type per run: far above a day's sending
TAG = "invitation"

# Brevo's statistics event names → the webhook names `apply_provider_event` understands.
EVENT_TYPES = {
    "delivered": "delivered",
    "hardBounces": "hard_bounce",
    "invalid": "invalid_email",
    "blocked": "blocked",
    "softBounces": "soft_bounce",
    "deferred": "deferred",
    "spam": "spam",
    "unsubscribed": "unsubscribed",
    "opened": "opened",
    "clicks": "click",
}

Fetch = Callable[[str, str, int, int], Awaitable[list[dict]]]


def api_key() -> str | None:
    """From the systemd credential (VS_BREVO_API_KEY_FILE) or the environment (BREVO_API_KEY)."""
    import os

    path = os.environ.get("VS_BREVO_API_KEY_FILE")
    if path and Path(path).exists():
        return Path(path).read_text(encoding="utf-8").strip() or None
    return os.environ.get("BREVO_API_KEY") or None


PAUSE = 0.6  # seconds between pages: Brevo answered 429 after six quick pages (17 Dec 2026)
RETRIES = 6


async def fetch_events(key: str, event: str, days: int, offset: int) -> list[dict]:
    import httpx

    params = {"event": event, "days": days, "limit": PAGE, "offset": offset, "tags": TAG, "sort": "desc"}
    for attempt in range(RETRIES):
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.get(BASE, params=params, headers={"api-key": key, "accept": "application/json"})
        if r.status_code == 404:  # Brevo answers 404 when there are no events for the window
            return []
        if r.status_code == 429 and attempt < RETRIES - 1:
            try:
                wait = min(60.0, float(r.headers.get("retry-after") or 0)) or 5.0 * (attempt + 1)
            except ValueError:
                wait = 5.0 * (attempt + 1)
            await asyncio.sleep(wait)
            continue
        r.raise_for_status()
        return list(r.json().get("events") or [])
    return []


def _when(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


async def pull(session: AsyncSession, key: str, days: int = 2, fetch: Fetch = fetch_events) -> dict[str, int]:
    """Record every event of every type from the last `days` days. Returns counts by outcome."""
    report: dict[str, int] = {"fetched": 0}
    for brevo_name, our_name in EVENT_TYPES.items():
        for page in range(MAX_PAGES):
            events = await fetch(key, brevo_name, days, page * PAGE)
            if not events:
                break
            report["fetched"] += len(events)
            for e in events:
                if e.get("tag") and e.get("tag") != TAG:
                    continue
                result = await apply_provider_event(
                    session, {"event": our_name, "email": e.get("email"), "reason": e.get("reason")},
                    now=_when(e.get("date")),
                )
                report[result] = report.get(result, 0) + 1
            if len(events) < PAGE:
                break
            await asyncio.sleep(PAUSE)
    log.info("outreach_events_pulled", **report)
    return report
