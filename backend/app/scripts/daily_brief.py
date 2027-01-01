"""Send VidhiSangh Daily (systemd timer vidhisangh-daily-brief, 07:30 IST Mon-Sat).

    python -m app.scripts.daily_brief            # post today's official items if not yet posted, then
                                                 # push to members with the app, send the WhatsApp
                                                 # template to members who said yes to it, and email
                                                 # the brief to members without the app
    python -m app.scripts.daily_brief --dry-run  # what today's message would say and to how many; nothing written or sent

Each channel is skipped (and says so) when it is not configured: push needs
VS_FCM_CREDENTIALS_FILE, WhatsApp the number's token and VS_WA_DAILY_TEMPLATE,
email the notifications SMTP (VS_SMTP_HOST).
"""

from __future__ import annotations

import argparse
import asyncio

from app.core.channels import EmailSmtpProvider
from app.core.config import settings
from app.core.database import session_scope
from app.core.push import get_push_sender
from app.core.whatsapp import get_whatsapp_sender
from app.modules.brief import digest, service
from app.modules.network import official


async def run(dry_run: bool) -> dict:
    day = service.today_ist()
    report: dict = {"day": day.isoformat(), "lead": service.lead_for(day), "pushes": service.pushes_on(day)}
    if settings.NETWORK_ONLY:
        return await run_network(day, report, dry_run)
    async with session_scope(bypass_rls=True) as session:
        if dry_run:
            brief = await service.compose(session, day, None)
            report["members_with_app"] = len(await service.recipients(session))
            report["whatsapp_opted_in"] = len(await service.whatsapp_recipients(session))
            report["email_recipients"] = len(await service.email_recipients(session))
            report["message"] = service._message(service.lead_for(day), brief, {"joined_7d": 0, "in_city": 0, "city": None})
            return report
        push = get_push_sender()
        if push is None:
            report["push"] = "skipped: push is not configured (VS_FCM_CREDENTIALS_FILE)"
            await service.post_daily(session)  # the official items still go up on time
        else:
            report["push"] = await service.send_briefs(session, push, day)
        whatsapp = get_whatsapp_sender()
        if whatsapp is None or not settings.WA_DAILY_TEMPLATE:
            report["whatsapp"] = "skipped: WhatsApp is not configured (token, VS_WA_PHONE_NUMBER_ID, VS_WA_DAILY_TEMPLATE)"
        else:
            report["whatsapp"] = await service.send_whatsapp_briefs(session, whatsapp, day)
        email = EmailSmtpProvider()
        if not email.configured:
            report["email"] = "skipped: the notifications SMTP is not configured (VS_SMTP_HOST)"
        else:
            report["email"] = await service.send_email_briefs(session, email, day)
    return report


async def run_network(day, report: dict, dry_run: bool) -> dict:
    """The network only (30 Dec 2026): legal news from the official account, then the network digest by
    notification (members with the app) and by email (the rest). No WhatsApp: the approved template is Daily's."""
    report["product"] = "network digest"
    del report["lead"]
    async with session_scope(bypass_rls=True) as session:
        if dry_run:
            members = {u.id: u for u in [*await service.recipients(session), *await service.email_recipients(session)]}
            due = 0
            for user_id in members:
                due += digest.due(await digest.compose(session, user_id, day), day)
            report.update(members_with_app=len(await service.recipients(session)),
                          email_recipients=len(await service.email_recipients(session)), would_hear_today=due)
            return report
        report["official"] = await official.post_daily(session)
        await service._commit(session)
        push = get_push_sender()
        report["push"] = ("skipped: push is not configured (VS_FCM_CREDENTIALS_FILE)" if push is None
                          else await digest.send_pushes(session, push, day))
        email = EmailSmtpProvider()
        report["email"] = ("skipped: the notifications SMTP is not configured (VS_SMTP_HOST)" if not email.configured
                           else await digest.send_emails_in_passes(session, email, day))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    print(asyncio.run(run(parser.parse_args().dry_run)))
