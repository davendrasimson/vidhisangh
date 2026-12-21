"""Hold queued invitation contacts that are likely to bounce (20 Dec 2026). See app/modules/outreach/screen.py.

    python -m app.scripts.outreach_screen --dry-run   # counts only, changes nothing
    python -m app.scripts.outreach_screen             # marks them held (status held, reason in last_error)
    python -m app.scripts.outreach_screen --fix-typos [--dry-run]
        # held misspelt addresses whose domain is clearly a misspelling (gamil.com → gmail.com, see
        # screen.corrected_domain) get the corrected address and go back to the queue, unless the corrected
        # address is already listed, a member, or on the do-not-email list; the rest stay held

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
from app.modules.outreach.service import _member_id, _suppressed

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


async def fix_typos(session, dry_run: bool) -> dict:  # noqa: ANN001
    """Correct the clear misspellings among held contacts and queue them again. Counts only."""
    report: Counter[str] = Counter()
    held = list(await session.scalars(select(OutreachContact).where(
        OutreachContact.status == OutreachStatus.HELD, OutreachContact.last_error.like("held: misspelt domain%"),
        OutreachContact.deleted_at.is_(None))))
    taken = set(await session.scalars(select(OutreachContact.email)))
    for c in held:
        fixed = screen.corrected_email(c.email)
        if fixed is None:
            report["left held: not clear"] += 1
        elif fixed in taken:
            report["left held: corrected address already listed"] += 1
        elif await _suppressed(session, fixed):
            report["left held: corrected address on the do-not-email list"] += 1
        elif await _member_id(session, fixed):
            report["left held: corrected address is a member"] += 1
        else:
            report["corrected and queued"] += 1
            taken.add(fixed)
            if not dry_run:
                old_domain = c.email.rsplit("@", 1)[-1]
                c.email, c.status, c.last_error = fixed, OutreachStatus.QUEUED, f"corrected from @{old_domain}"
    return {"dry_run": dry_run, "held_misspelt": len(held), **dict(report)}


async def run_fix(dry_run: bool) -> dict:
    async with session_scope(bypass_rls=True) as session:
        report = await fix_typos(session, dry_run)
        if dry_run:
            await session.rollback()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="count only, change nothing")
    parser.add_argument("--fix-typos", action="store_true", help="correct clear misspellings among held contacts")
    args = parser.parse_args()
    print(asyncio.run(run_fix(args.dry_run) if args.fix_typos else run(args.dry_run)))
