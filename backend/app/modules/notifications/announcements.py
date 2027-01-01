"""Service announcements to every member, by email (30 Nov 2026).

One announcement is a key in ``ANNOUNCEMENTS`` with a builder that renders the
message for one member. ``send_announcement`` claims a ``member_announcement_sends``
row per member before sending, so a rerun never emails anyone twice. Members who
switched the email channel off in Settings are not written to; demo and
anonymised accounts are skipped. A notice the Terms oblige us to give (a key in
``NOTICES``: a change to the Terms) goes to every member whatever that setting.

    python -m app.scripts.member_announcement --key ios_launch --dry-run
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date
from html import escape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelMessage, ChannelProvider, MailQuotaReached
from app.core.config import settings
from app.core.database import apply_rls_context
from app.modules.identity.models import User
from app.modules.notifications.models import (
    MemberAnnouncementSend,
    NotificationChannel,
    NotificationPreference,
)
from app.modules.notifications.whatsapp_updates import first_name

log = logging.getLogger("vidhisangh.announcements")

PLAY_URL = "https://play.google.com/store/apps/details?id=com.vidhisangh.app"
APP_STORE_URL = "https://apps.apple.com/in/app/vidhisangh-legal-network/id6837590731"
# Accounts that exist for store reviewers and tests, never real members.
SKIP_DOMAINS = ("vidhisangh.com", "anonymised.invalid", "example.com")


def base_url() -> str:
    return settings.PUBLIC_APP_URL.rstrip("/") or "https://vidhisangh.com"


def _shell(*, greeting: str, paragraphs: list[str], buttons: list[tuple[str, str]], closing: str,
           footer: str, title: str) -> tuple[str, str]:
    """Plain text and HTML around a short message: paragraphs, one or two buttons, the footer."""
    text = greeting + "\n\n" + "\n\n".join(paragraphs) + "\n\n" + "\n".join(f"{label}: {url}" for label, url in buttons) \
        + f"\n\n{closing}\n\n—\n{footer}\n"
    e = escape
    paras = "".join(f'<p style="margin:0 0 16px;font-size:15px;line-height:24px;color:#1f2937;">{e(p)}</p>' for p in paragraphs)
    btns = "".join(
        f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:6px 12px 10px 0;display:inline-table;"><tr><td style="border-radius:999px;background:#215dcc;">'
        f'<a href="{e(url)}" style="display:inline-block;padding:12px 24px;font-size:15px;font-weight:bold;color:#ffffff;text-decoration:none;border-radius:999px;">{e(label)}</a>'
        f'</td></tr></table>' for label, url in buttons)
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title></head>
<body style="margin:0;padding:0;background:#f3f5f9;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f5f9;padding:24px 12px;"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border-radius:14px;overflow:hidden;font-family:Arial,Helvetica,sans-serif;">
  <tr><td style="padding:22px 28px;border-bottom:1px solid #e5e7eb;">
    <img src="{e(base_url())}/icons/icon-192.png?v=4" width="36" height="36" alt="VidhiSangh" style="vertical-align:middle;border:0;border-radius:8px;">
    <span style="vertical-align:middle;margin-left:8px;font-family:Georgia,'Times New Roman',serif;font-size:22px;font-weight:bold;color:#111827;">Vidhi<span style="color:#d71920;">Sangh</span></span>
  </td></tr>
  <tr><td style="padding:28px 28px 8px;">
    <p style="margin:0 0 14px;font-size:16px;line-height:24px;color:#111827;">{e(greeting)}</p>
    {paras}
    <div style="margin:0 0 18px;">{btns}</div>
    <p style="margin:0 0 24px;font-size:15px;line-height:24px;color:#1f2937;">{e(closing).replace(chr(10), "<br>")}</p>
  </td></tr>
  <tr><td style="padding:18px 28px;background:#f9fafb;border-top:1px solid #e5e7eb;font-size:12px;line-height:19px;color:#6b7280;">{footer_html(footer)}</td></tr>
</table></td></tr></table>
</body></html>"""
    return text, html


def footer_html(footer: str) -> str:
    """Links in the plain footer become anchors."""
    out = escape(footer)
    for url in (f"{base_url()}/app/settings/notifications",):
        out = out.replace(escape(url), f'<a href="{escape(url)}" style="color:#215dcc;">{escape(url)}</a>')
    return out.replace("grievance@vidhisangh.com", '<a href="mailto:grievance@vidhisangh.com" style="color:#215dcc;">grievance@vidhisangh.com</a>')


def _greeting(user: User) -> str:
    name = first_name(user.full_name, "en")
    return f"Dear {name}," if name else "Dear Colleague,"


def _footer() -> str:
    return (f"You receive this because you are a member of VidhiSangh. Email preferences: {base_url()}/app/settings/notifications\n"
            f"{settings.OUTREACH_SENDER_LINE}. Grievance officer: grievance@vidhisangh.com")


def ios_launch(user: User) -> ChannelMessage:
    """30 Nov 2026: the app is on the App Store."""
    subject = "VidhiSangh is now on iPhone and iPad"
    text, html = _shell(
        greeting=_greeting(user),
        paragraphs=[
            "VidhiSangh is now on the App Store. iPhone and iPad members get the same app Android members have had: "
            "the fraternity feed, your court's group, direct messages, VidhiSangh Daily every morning, and your court's cause lists.",
            "If you already use the app, nothing changes. If you read VidhiSangh on the web or by email, the app brings "
            "the morning brief as a notification and keeps you signed in.",
            "Many colleagues use iPhones. Tell one today: in the app, open the menu and tap Tell a friend; your personal "
            "invitation goes out with both links.",
        ],
        buttons=[("iPhone and iPad app", APP_STORE_URL), ("Android app", PLAY_URL)],
        closing="With regards,\nDavendra Singh\nVidhiSangh",
        footer=_footer(), title=subject,
    )
    return ChannelMessage(to_email=user.email, to_name=user.full_name, subject=subject, body=text, html=html, bulk=True)


def terms_2026_12(user: User) -> ChannelMessage:
    """31 Dec 2026: Terms and Privacy Notice 2026-12-31: the network first, practice tools kept and free.
    The Terms promise 30 days' notice of a material change; this email is that notice (the app also asks)."""
    from app.modules.privacy.config import privacy_setting

    effective = date.fromisoformat(str(privacy_setting("TERMS_EFFECTIVE_DATE")))
    when = f"{effective.day} {effective:%B %Y}"
    subject = "VidhiSangh's Terms and Privacy Notice have changed"
    text, html = _shell(
        greeting=_greeting(user),
        paragraphs=[
            "VidhiSangh now puts the professional network first: your profile, your connections, posts, groups and "
            "messages. Members told us this is what they come for.",
            "We have rewritten the Terms of Service and the Privacy Notice to match. In short:",
            "1. My desk, matters and the other practice tools stay exactly as they were, and they are free. Paid plans are no longer offered.",
            "2. Legal research, case search, the Bare Acts reader, Daily and the news page inside the app were retired on "
            "30 December 2026, and the public judgment pages have been withdrawn. The Bare Acts pages on vidhisangh.com stay open to everyone.",
            "3. The terms about posting, messaging and professional conduct on the network are set out more fully, and the "
            "Privacy Notice now explains what we hold about people who are not members.",
            f"The new versions apply to you from {when}, or earlier if you accept them when the app asks. Until then the "
            "previous Terms continue to apply. If you would rather not continue, you can delete your account at any time "
            "in Settings, under Privacy & data.",
        ],
        buttons=[("Read the Terms", f"{base_url()}/terms"), ("Read the Privacy Notice", f"{base_url()}/privacy")],
        closing="With regards,\nDavendra Singh\nVidhiSangh",
        footer=(f"You receive this because you are a member of VidhiSangh. It concerns the terms of your account, so it goes to "
                f"every member whatever their email preferences.\n{settings.OUTREACH_SENDER_LINE}. Grievance officer: grievance@vidhisangh.com"),
        title=subject,
    )
    return ChannelMessage(to_email=user.email, to_name=user.full_name, subject=subject, body=text, html=html, bulk=True)


ANNOUNCEMENTS: dict[str, Callable[[User], ChannelMessage]] = {"ios_launch": ios_launch, "terms_2026_12": terms_2026_12}
# Notices we are bound to give: sent even to members who switched the email channel off.
NOTICES = frozenset({"terms_2026_12"})


async def recipients(session: AsyncSession, key: str | None = None) -> list[User]:
    """Active members with an address, minus those who switched email off (unless ``key`` is a notice),
    demo and anonymised accounts. Needs RLS bypass."""
    email_off = set() if key in NOTICES else set(await session.scalars(select(NotificationPreference.user_id).where(
        NotificationPreference.channel == NotificationChannel.EMAIL, NotificationPreference.enabled.is_(False))))
    users = await session.scalars(select(User).where(
        User.deleted_at.is_(None), User.is_active.is_(True), User.email.is_not(None)).order_by(User.created_at))
    out = []
    for user in users:
        domain = (user.email or "").rsplit("@", 1)[-1].lower()
        if user.id in email_off or domain in SKIP_DOMAINS:
            continue
        out.append(user)
    return out


async def _commit(session: AsyncSession) -> None:
    """The RLS bypass is transaction-local: re-apply it after every commit (see brief/service._commit)."""
    await session.commit()
    await apply_rls_context(session, None, bypass=True)


async def send_announcement(session: AsyncSession, sender: ChannelProvider, key: str, *,
                            only_email: str | None = None, retry_failed: bool = False,
                            limit: int | None = None) -> dict[str, int]:
    """Emails one announcement to every recipient once. ``only_email`` sends a preview to that
    one address (recorded like any other send, so the real run skips it). ``retry_failed`` sends
    again to members whose earlier attempt failed (the SMTP hourly quota, 30 Nov 2026). ``limit``
    stops the run after that many attempts, so a run stays inside the hourly quota and leaves room
    for verification mail; the next run carries on."""
    build = ANNOUNCEMENTS[key]
    report = {"sent": 0, "already": 0, "failed": 0, "skipped": 0}
    if not sender.configured or sender.name != "email":
        report["skipped"] = -1
        return report
    for user in await recipients(session, key):
        if only_email and user.email.lower() != only_email.lower():
            continue
        if limit is not None and report["sent"] + report["failed"] >= limit:
            break
        row = await session.scalar(select(MemberAnnouncementSend).where(
            MemberAnnouncementSend.announcement == key, MemberAnnouncementSend.user_id == user.id))
        if row is not None and not (retry_failed and row.status == "failed"):
            report["already"] += 1
            continue
        if row is None:
            row = MemberAnnouncementSend(announcement=key, user_id=user.id, status="sending")
            session.add(row)
        else:
            row.status, row.detail = "sending", None
        await _commit(session)
        message = build(user)
        try:
            await sender.send(message)
        except MailQuotaReached as exc:
            # No route has room this hour: stop here; a later run with retry_failed carries on.
            row.status, row.detail = "failed", f"waiting: {exc}"[:200]
            report["failed"] += 1
            await _commit(session)
            break
        except Exception as exc:  # noqa: BLE001 — the next member still gets theirs
            row.status, row.detail = "failed", f"{type(exc).__name__}: {exc}"[:200]
            report["failed"] += 1
            log.warning("announcement_failed key=%s error=%s", key, type(exc).__name__)
        else:
            row.status, row.detail = "sent", message.subject[:200]
            report["sent"] += 1
        await _commit(session)
    log.info("announcement key=%s %s", key, report)
    return report
