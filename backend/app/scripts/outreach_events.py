"""Record invitation events from Brevo's statistics API (timer vidhisangh-outreach-events, hourly).

    python -m app.scripts.outreach_events             # the last 2 days (idempotent)
    python -m app.scripts.outreach_events --days 30   # a backfill

Needs the Brevo v3 key: VS_BREVO_API_KEY_FILE (systemd credential) or BREVO_API_KEY. Prints counts only.
"""

from __future__ import annotations

import argparse
import asyncio

from app.core.database import session_scope
from app.modules.outreach import provider_events


async def run(days: int) -> dict:
    key = provider_events.api_key()
    if not key:
        return {"skipped": "no Brevo API key (VS_BREVO_API_KEY_FILE / BREVO_API_KEY)"}
    async with session_scope(bypass_rls=True) as session:
        return await provider_events.pull(session, key, days=days)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=2, help="how far back to read (Brevo keeps 90)")
    print(asyncio.run(run(parser.parse_args().days)))
