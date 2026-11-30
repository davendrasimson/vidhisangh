"""Email a service announcement to every member, once (unit vidhisangh-announce.service).

    python -m app.scripts.member_announcement --key ios_launch --dry-run        # who would get it, and the text
    python -m app.scripts.member_announcement --key ios_launch --to me@x.com    # a preview to one member's address
    python -m app.scripts.member_announcement --key ios_launch                  # everyone not yet sent
    python -m app.scripts.member_announcement --key ios_launch --retry-failed   # ... and those whose send failed

Needs the notifications SMTP (VS_SMTP_HOST and the password credential). Titan accepts 50
messages an hour from one account; a larger run fails the rest with 550 5.4.6 and a later
``--retry-failed`` run (the unit always passes it) finishes them.
"""

from __future__ import annotations

import argparse
import asyncio
import os

from app.core.channels import EmailSmtpProvider
from app.core.database import session_scope
from app.modules.notifications import announcements


async def run(key: str, dry_run: bool, to: str | None, retry_failed: bool = False) -> dict:
    if key not in announcements.ANNOUNCEMENTS:
        raise SystemExit(f"unknown announcement {key!r}; known: {sorted(announcements.ANNOUNCEMENTS)}")
    async with session_scope(bypass_rls=True) as session:
        if dry_run:
            people = await announcements.recipients(session)
            sample = announcements.ANNOUNCEMENTS[key](people[0]) if people else None
            return {"key": key, "recipients": len(people),
                    "subject": sample.subject if sample else None, "text": sample.body if sample else None}
        email = EmailSmtpProvider()
        if not email.configured:
            return {"key": key, "email": "skipped: the notifications SMTP is not configured (VS_SMTP_HOST)"}
        return {"key": key, "email": await announcements.send_announcement(
            session, email, key, only_email=to, retry_failed=retry_failed)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--key", default=os.environ.get("VS_ANNOUNCEMENT", ""), help="announcement key, e.g. ios_launch")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--to", help="send only to this member's address (a preview)")
    parser.add_argument("--retry-failed", action="store_true", help="also resend where the earlier attempt failed")
    args = parser.parse_args()
    if not args.key:
        parser.error("--key (or VS_ANNOUNCEMENT) is required")
    print(asyncio.run(run(args.key, args.dry_run, args.to, args.retry_failed)))
