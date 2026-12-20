"""Hold queued invitation contacts that are likely to bounce (20 Dec 2026). See app/modules/outreach/screen.py.

    python -m app.scripts.outreach_screen --dry-run   # counts only, changes nothing
    python -m app.scripts.outreach_screen             # marks them held (status held, reason in last_error)

Besides the address rules it asks DNS whether each less common domain has a mail server (MX, or an A record
as the fallback mail servers use); a domain that does not exist or has a "null MX" is held. A DNS error that
is not a clear "no" (timeout, server failure) never holds anything. Prints counts only, never addresses.
"""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter

import dns.asyncresolver
import dns.exception
import dns.resolver
from sqlalchemy import select

from app.core.database import session_scope
from app.modules.outreach import screen
from app.modules.outreach.models import OutreachContact, OutreachStatus

# Providers known to receive mail: no need to ask DNS.
_KNOWN = frozenset({"gmail.com", "hotmail.com", "outlook.com", "live.com", "icloud.com", "msn.com", "aol.com",
                    "mail.com", "zoho.com", "protonmail.com", "proton.me", "yandex.com", "gmx.com"})


async def _no_mail_server(resolver: dns.asyncresolver.Resolver, domain: str) -> bool | None:
    """True: the domain clearly cannot receive mail. False: it can. None: DNS did not give a clear answer."""
    try:
        answer = await resolver.resolve(domain, "MX")
        hosts = [str(r.exchange).rstrip(".") for r in answer]
        return hosts == [""] or not hosts  # RFC 7505 null MX ("0 .")
    except dns.resolver.NXDOMAIN:
        return True
    except dns.resolver.NoAnswer:
        try:
            await resolver.resolve(domain, "A")
            return False
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return True
        except dns.exception.DNSException:
            return None
    except dns.exception.DNSException:
        return None


async def run(dry_run: bool) -> dict:
    resolver = dns.asyncresolver.Resolver()
    resolver.lifetime = 6.0
    report: Counter[str] = Counter()
    async with session_scope(bypass_rls=True) as session:
        contacts = list(await session.scalars(select(OutreachContact).where(
            OutreachContact.status == OutreachStatus.QUEUED, OutreachContact.deleted_at.is_(None))))
        report["queued_before"] = len(contacts)
        reasons: dict[OutreachContact, str] = {}
        for c in contacts:
            if reason := screen.screen_reason(c.email):
                reasons[c] = reason
        domains = sorted({c.email.rsplit("@", 1)[-1].lower() for c in contacts if c not in reasons} - _KNOWN)
        dead: set[str] = set()
        sem = asyncio.Semaphore(20)

        async def check(domain: str) -> None:
            async with sem:
                verdict = await _no_mail_server(resolver, domain)
            report["dns_unclear" if verdict is None else "dns_no_mail" if verdict else "dns_ok"] += 1
            if verdict:
                dead.add(domain)

        await asyncio.gather(*(check(d) for d in domains))
        for c in contacts:
            if c not in reasons and c.email.rsplit("@", 1)[-1].lower() in dead:
                reasons[c] = f"held: {c.email.rsplit('@', 1)[-1].lower()} has no mail server"
        for c, reason in reasons.items():
            report[reason.split(" (")[0] if "misspelt" in reason else
                   "held: no mail server" if "no mail server" in reason else reason] += 1
            if not dry_run:
                c.status, c.last_error = OutreachStatus.HELD, reason
        report["held_total"] = len(reasons)
        report["queued_after"] = len(contacts) - len(reasons)
        if dry_run:
            await session.rollback()
    return {"dry_run": dry_run, **dict(report)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="count only, change nothing")
    print(asyncio.run(run(parser.parse_args().dry_run)))
