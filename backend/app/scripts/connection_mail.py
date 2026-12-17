"""Email members about connection requests they have not been told of (timer vidhisangh-connection-mail).

    python -m app.scripts.connection_mail              # send to the next batch of recipients
    python -m app.scripts.connection_mail --dry-run    # how many emails and requests are due
    python -m app.scripts.connection_mail --limit 20   # a larger batch (Titan: 50 messages an hour)

One email per recipient covering all their pending requests, each with a one-tap Accept link.
Needs the notifications SMTP (VS_SMTP_HOST and the password credential). Prints counts only.
"""

from __future__ import annotations

import argparse
import asyncio

from app.core.channels import EmailSmtpProvider
from app.core.database import session_scope
from app.modules.network import connection_mail


async def run(dry_run: bool, limit: int) -> dict:
    async with session_scope(bypass_rls=True) as session:
        if dry_run:
            return await connection_mail.send_pending(session, EmailSmtpProvider(), limit=limit, dry_run=True)
        email = EmailSmtpProvider()
        if not email.configured:
            return {"skipped": "the notifications SMTP is not configured (VS_SMTP_HOST)"}
        return await connection_mail.send_pending(session, email, limit=limit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=connection_mail.BATCH, help="recipients per run")
    args = parser.parse_args()
    print(asyncio.run(run(args.dry_run, args.limit)))
