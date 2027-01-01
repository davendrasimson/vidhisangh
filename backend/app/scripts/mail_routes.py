"""Are member mail's routes working? Logs in to each one and sends nothing.

    python -m app.scripts.mail_routes           # the check; prints one line a route
    python -m app.scripts.mail_routes --send    # also one test message by each route to the
                                                # owner's alert address (VS_REGISTRATION_ALERT_EMAIL)

The check feeds the same watch as real mail (``app.core.mail_watch``): a route that has failed
every check and every message for ``VS_MAIL_ALARM_AFTER_MINUTES`` raises the alarm, and a check
that succeeds after an alarm says the route is working again. Run from a timer
(``infra/jobs/vidhisangh-mail-check.timer``, every 15 minutes) it makes the alarm independent of
whether anybody happened to be sent an email: the mailbox's password stopped working on a Sunday
morning in December 2026 and the first member to need a verification email found out.

For a Brevo relay it also says how many credits are to spare for member mail (its credits, less
the invitations still due today and a margin): without credits Brevo accepts a message and does
not send it, so the relay is passed over and the mailbox carries the mail.

Prints route names and error types only: no address, no password. Exit code 1 when no route works.
"""

from __future__ import annotations

import argparse
import asyncio

from app.core import mail_watch
from app.core.channels import ChannelMessage, EmailSmtpProvider
from app.core.config import settings


async def run(send: bool = False, provider: EmailSmtpProvider | None = None) -> dict[str, str]:
    provider = provider or EmailSmtpProvider()
    report: dict[str, str] = {}
    for route in provider.routes:
        try:
            if send:
                await provider.deliver(
                    ChannelMessage(
                        to_email=settings.REGISTRATION_ALERT_EMAIL, to_name=None,
                        subject=f"VidhiSangh member email: test by the {mail_watch.words(route)}",
                        body=(f"This test message left by the {mail_watch.words(route)} "
                              f"(route \"{route.name}\"). Nothing needs doing."),
                    ),
                    [route],
                )
            else:
                await provider.check(route)
                await mail_watch.sent(provider, route, count=False)
        except Exception as exc:  # the report and the watch carry it
            if not send:
                await mail_watch.failed(provider, route, exc)
            report[route.name] = f"failed: {type(exc).__name__}"
        else:
            report[route.name] = "sent a test message" if send else "ok"
        if mail_watch.needs_credits(route):
            # Logging in proves nothing about credits, and the service drops mail without them.
            spare = await mail_watch.relay_spare()
            report[route.name] += (
                "; passed over: its credits cannot be read" if spare is None
                else f"; passed over: no credits to spare ({spare})" if spare <= 0
                else f"; credits to spare: {spare}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--send", action="store_true")
    result = asyncio.run(run(parser.parse_args().send))
    if not result:
        print("no mail route is configured (VS_SMTP_HOST / VS_SMTP_RELAY_HOST)")
    for name, outcome in result.items():
        print(f"{name}: {outcome}")
    raise SystemExit(0 if any(not o.startswith("failed") for o in result.values()) else 1)
