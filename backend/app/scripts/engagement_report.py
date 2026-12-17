"""Email the owner the weekly engagement numbers (timer vidhisangh-engagement-report).

    python -m app.scripts.engagement_report             # compute and send
    python -m app.scripts.engagement_report --dry-run   # print the numbers, send nothing

Needs the notifications SMTP (VS_SMTP_HOST and the password credential). Prints counts only.
"""

from __future__ import annotations

import argparse
import asyncio

from app.core.channels import EmailSmtpProvider
from app.core.database import session_scope
from app.modules.support import engagement


async def run(dry_run: bool) -> dict:
    async with session_scope(bypass_rls=True) as session:
        if dry_run:
            stats = await engagement.compute(session)
            return {"subject": engagement.render(stats).subject, **{k: v for k, v in stats.items() if k != "as_of"}}
        email = EmailSmtpProvider()
        if not email.configured:
            return {"skipped": "the notifications SMTP is not configured (VS_SMTP_HOST)"}
        return await engagement.send(session, email)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    print(asyncio.run(run(parser.parse_args().dry_run)))
