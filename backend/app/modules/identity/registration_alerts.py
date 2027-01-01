"""Durable operational signup emails; no passwords or authentication tokens.

Rows are committed with registration. Workers lock one row at a time so multiple
API processes cannot send it concurrently. SMTP failures retry with backoff;
a process failure after SMTP accepts mail but before commit can cause a duplicate.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelMessage, get_channels
from app.core.config import settings
from app.core.database import session_scope
from app.modules.identity.models import PhoneOtpChallenge, RegistrationAlert, User
from app.modules.notifications.models import NotificationChannel
from app.modules.tenancy.models import Tenant

log = structlog.get_logger(__name__)


def verification_validity() -> str:
    """How long the activation link lasts, as the email says it: '30 days' (or 'N hours' when not whole days)."""
    hours = settings.EMAIL_VERIFICATION_EXPIRE_HOURS
    if hours >= 24 and hours % 24 == 0:
        days = hours // 24
        return f"{days} day{'s' if days != 1 else ''}"
    return f"{hours} hour{'s' if hours != 1 else ''}"


REMINDER_AFTER = (timedelta(hours=24), timedelta(hours=72), timedelta(days=10))  # after sign-up: first, second, last
REMINDER_GAP = timedelta(hours=48)  # at least this long between two reminders
REMINDER_MAX_AGE = timedelta(days=60)  # the last reminder never goes to an account older than this
REMINDER_PACE = timedelta(minutes=6)  # across members: ~10 an hour, inside the mailbox's hourly quota


def verification_message(user: User) -> ChannelMessage:
    """The email with the confirmation link: at sign-up, on resend, and as the two reminders."""
    from app.modules.notifications.announcements import _shell, base_url

    link = f"{settings.PUBLIC_APP_URL.rstrip('/')}/auth/verify-email/{user.email_verification_delivery_token}"
    validity = f"This link expires in {verification_validity()}."
    whatsapp = ("Prefer your mobile? Sign in and choose \"Use WhatsApp instead\" at the top of the page: "
                "a code on WhatsApp to your mobile confirms the account just the same.")
    if user.email_verification_reminders >= 3:
        # The last one (10 days in): the earlier two went unanswered, so lead with what is waiting.
        subject = "Your VidhiSangh account is waiting for you"
        paragraphs = [
            "You joined VidhiSangh, India's network for the legal fraternity, but have not confirmed your "
            "account yet. Sign in any time to read the Daily, cause-list posts and your court's group; "
            "confirm the account to post, connect with colleagues and message them.",
            whatsapp,
            f"{validity} This is the last reminder: if you did not register, ignore this email and nothing more will be sent.",
        ]
        buttons = [("Confirm my email", link), ("Sign in", f"{base_url()}/auth/login")]
    elif user.email_verification_reminders:
        subject = "Finish setting up your VidhiSangh account"
        paragraphs = [
            "You joined VidhiSangh but the email address on your account is not confirmed yet. "
            "Confirm it to post, connect with colleagues and message them. Reading is open already: "
            "sign in with your email and password any time.",
            whatsapp,
            f"{validity} If you did not register, ignore this email and nothing more will be sent.",
        ]
        buttons = [("Confirm my email", link), ("Sign in", f"{base_url()}/auth/login")]
    else:
        subject = "Verify your VidhiSangh email address"
        paragraphs = [
            "Open the link below to verify your email and activate your VidhiSangh account. "
            "You can sign in after verification.",
            f"{validity} If you did not register, ignore this email.",
        ]
        buttons = [("Verify my email", link)]
    text, html = _shell(greeting=f"Hello {user.full_name},", paragraphs=paragraphs, buttons=buttons,
                        closing="Warm regards,\nThe VidhiSangh team",
                        footer="VidhiSangh · India's legal fraternity · vidhisangh.com", title=subject)
    return ChannelMessage(to_email=user.email, to_name=user.full_name, subject=subject, body=text, html=html, link=link)


async def deliver_reminder_next(session: AsyncSession) -> bool:
    """Queue one "finish setting up" email: a day after sign-up, three days after and a last one ten
    days after (never past 60 days), to a member whose email is still unconfirmed. Paced at one every few minutes so a backlog never crowds the
    mailbox's hourly quota. Returns True when a reminder was queued."""
    from app.modules.identity.service import AuthService

    now = datetime.now(UTC)
    last = await session.scalar(select(func.max(User.email_verification_reminded_at)))
    if last is not None and (last.replace(tzinfo=UTC) if last.tzinfo is None else last) > now - REMINDER_PACE:
        return False
    alive = (User.deleted_at.is_(None), User.is_active.is_(True), User.email.is_not(None),
             User.is_email_verified.is_(False), User.is_phone_verified.is_(False), User.verification_required.is_(True))
    user = await session.scalar(
        select(User).where(*alive).where(
            ((User.email_verification_reminders == 0) & (User.created_at <= now - REMINDER_AFTER[0]))
            | ((User.email_verification_reminders == 1) & (User.created_at <= now - REMINDER_AFTER[1])
               & (User.email_verification_reminded_at <= now - REMINDER_GAP))
            | ((User.email_verification_reminders == 2) & (User.created_at <= now - REMINDER_AFTER[2])
               & (User.created_at > now - REMINDER_MAX_AGE)
               & (User.email_verification_reminded_at <= now - REMINDER_GAP))
        ).order_by(User.created_at).with_for_update(skip_locked=True).limit(1)
    )
    if user is None:
        return False
    user.email_verification_reminders += 1
    user.email_verification_reminded_at = now
    await AuthService(session).send_email_verification(user)  # fresh link; the delivery worker sends it
    log.info("verification_reminder_queued", user_id=str(user.id), reminder=user.email_verification_reminders)
    await session.flush()
    return True


def queue_registration_alert(session: AsyncSession, user: User, sample_data: bool) -> None:
    if settings.REGISTRATION_ALERT_EMAIL:
        session.add(
            RegistrationAlert(
                user_id=user.id,
                recipient=settings.REGISTRATION_ALERT_EMAIL,
                sample_data=sample_data,
                next_attempt_at=datetime.now(UTC),
            )
        )


async def deliver_next(session: AsyncSession) -> bool:
    now = datetime.now(UTC)
    alert = await session.scalar(
        select(RegistrationAlert)
        .where(RegistrationAlert.sent_at.is_(None), RegistrationAlert.next_attempt_at <= now)
        .order_by(RegistrationAlert.next_attempt_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if alert is None:
        return False
    user = await session.get(User, alert.user_id)
    tenant = await session.get(Tenant, user.tenant_id) if user is not None else None
    if user is None or tenant is None:
        # A stale row must not stop later registrations from being delivered.
        log.warning("registration_alert_orphaned", alert_id=str(alert.id))
        await session.delete(alert)
        await session.flush()
        return True
    registered = (
        alert.created_at.replace(tzinfo=UTC)
        if alert.created_at.tzinfo is None
        else alert.created_at
    )
    practice = "Individual practice" if tenant.type == "individual" else "Firm / chamber"
    registered_text = registered.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d/%m/%Y, %I:%M %p")
    message = ChannelMessage(
        to_email=alert.recipient,
        to_name=None,
        subject="New VidhiSangh registration",
        body=(
            "A new account has registered on VidhiSangh.\n\n"
            f"Name: {user.full_name}\nEmail: {user.email or 'Not provided'}\n"
            f"Mobile: {user.phone or 'Not provided'}\n"
            f"Practice type: {practice}\nWorkspace: {tenant.name}\n"
            f"Registered: {registered_text} IST\n"
            f"Plan: {tenant.plan}\n"
            f"Guided sample workspace: {'Yes' if alert.sample_data else 'No'}\n"
            f"User ID: {user.id}\nWorkspace ID: {tenant.id}\n"
            f"Email verification: {'pending' if user.email else 'not applicable'}\n"
            f"Mobile verified: {'Yes' if user.is_phone_verified else 'No'}\n"
        ),
        link="https://admin.vidhisangh.com/platform-admin",
    )
    alert.attempts += 1
    try:
        provider = get_channels().provider_for(NotificationChannel.EMAIL)
        if provider is None or not provider.configured or provider.name == "log":
            raise RuntimeError("SMTP is not configured")
        await provider.send(message)
    except Exception as exc:  # keep the row for a later retry
        alert.next_attempt_at = now + timedelta(
            seconds=min(60 * 2 ** min(alert.attempts - 1, 6), 3600)
        )
        log.warning(
            "registration_alert_retry", alert_id=str(alert.id), error_type=type(exc).__name__
        )
    else:
        alert.sent_at = datetime.now(UTC)
        log.info("registration_alert_sent", alert_id=str(alert.id))
    await session.flush()
    return True


SUMMARY_MOST = 500  # registrations listed in one email; more wait for the next pass


def summary_cut(now: datetime) -> datetime:
    """The latest summary hour (India time) that has passed: registrations made before it are due
    in a summary; later ones wait for tomorrow's, so there is one email a day."""
    local = now.astimezone(ZoneInfo("Asia/Kolkata"))
    cut = local.replace(hour=settings.REGISTRATION_ALERT_SUMMARY_HOUR, minute=0, second=0, microsecond=0)
    if cut > local:
        cut -= timedelta(days=1)
    return cut.astimezone(UTC)


async def deliver_summary(session: AsyncSession, now: datetime | None = None) -> bool:
    """One email listing every registration not yet reported (owner, 1 Jan 2027: one email per
    sign-up is 55-60 a day once the invitations grow, on the route verification mail needs).
    It lists the registrations made before the last summary hour (`summary_cut`), so it goes out
    once a day at that hour; a failed send leaves the rows for a later try, with the same back-off
    as before. Returns True when an email went out or rows were cleared."""
    now = now or datetime.now(UTC)
    alerts = (await session.scalars(
        select(RegistrationAlert)
        .where(RegistrationAlert.sent_at.is_(None), RegistrationAlert.next_attempt_at <= now,
               RegistrationAlert.created_at < summary_cut(now))
        .order_by(RegistrationAlert.created_at)
        .with_for_update(skip_locked=True)
        .limit(SUMMARY_MOST)
    )).all()
    if not alerts:
        return False
    ist = ZoneInfo("Asia/Kolkata")
    lines: list[str] = []
    listed: list[RegistrationAlert] = []
    for alert in alerts:
        user = await session.get(User, alert.user_id)
        tenant = await session.get(Tenant, user.tenant_id) if user is not None else None
        if user is None or tenant is None:
            await session.delete(alert)  # the account is gone; nothing to report
            continue
        registered = alert.created_at.replace(tzinfo=UTC) if alert.created_at.tzinfo is None else alert.created_at
        confirmed = ("email confirmed" if user.is_email_verified else
                     "mobile confirmed" if user.is_phone_verified else "not confirmed yet")
        lines.append(
            f"{len(listed) + 1}. {user.full_name}\n"
            f"   {user.email or 'no email'} · {user.phone or 'no mobile'}\n"
            f"   {'Individual practice' if tenant.type == 'individual' else 'Firm / chamber'}: {tenant.name}\n"
            f"   {registered.astimezone(ist).strftime('%d/%m/%Y, %I:%M %p')} IST · {confirmed}"
        )
        listed.append(alert)
    if not listed:
        await session.flush()
        return True
    count = len(listed)
    recipient = listed[0].recipient
    message = ChannelMessage(
        to_email=recipient,
        to_name=None,
        subject=f"VidhiSangh: {count} new registration{'s' if count != 1 else ''}",
        body=(f"{count} account{'s' if count != 1 else ''} registered on VidhiSangh since the last summary.\n\n"
              + "\n\n".join(lines)),
        link="https://admin.vidhisangh.com/platform-admin",
    )
    try:
        provider = get_channels().provider_for(NotificationChannel.EMAIL)
        if provider is None or not provider.configured or provider.name == "log":
            raise RuntimeError("SMTP is not configured")
        await provider.send(message)
    except Exception as exc:  # keep the rows for a later try
        for alert in listed:
            alert.attempts += 1
            alert.next_attempt_at = now + timedelta(seconds=min(60 * 2 ** min(alert.attempts - 1, 6), 3600))
        log.warning("registration_summary_retry", registrations=count, error_type=type(exc).__name__)
    else:
        for alert in listed:
            alert.attempts += 1
            alert.sent_at = datetime.now(UTC)
        log.info("registration_summary_sent", registrations=count)
    await session.flush()
    return True


async def deliver_verification_next(session: AsyncSession) -> bool:
    now = datetime.now(UTC)
    user = await session.scalar(
        select(User)
        .where(
            User.email_verification_delivery_token.is_not(None),
            User.email_verification_next_attempt_at <= now,
        )
        .order_by(User.email_verification_next_attempt_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if user is None:
        return False
    expires = user.email_verification_expires_at
    expired = (
        expires is None
        or (expires.replace(tzinfo=UTC) if expires.tzinfo is None else expires) <= now
    )
    if not user.email or user.deleted_at or user.is_email_verified or not user.is_active or expired:
        user.email_verification_delivery_token = None
        user.email_verification_next_attempt_at = None
        await session.flush()
        return True
    user.email_verification_attempts += 1
    try:
        provider = get_channels().provider_for(NotificationChannel.EMAIL)
        if provider is None or not provider.configured or provider.name == "log":
            raise RuntimeError("SMTP is not configured")
        await provider.send(verification_message(user))
    except Exception as exc:
        user.email_verification_next_attempt_at = now + timedelta(
            seconds=min(60 * 2 ** min(user.email_verification_attempts - 1, 6), 3600)
        )
        log.warning("verification_email_retry", user_id=str(user.id), error_type=type(exc).__name__)
    else:
        user.email_verification_delivery_token = None
        user.email_verification_next_attempt_at = None
        log.info("verification_email_sent", user_id=str(user.id))
    await session.flush()
    return True


async def run_delivery_loop() -> None:
    while True:
        try:
            async with session_scope(bypass_rls=True) as session:
                await session.execute(
                    delete(PhoneOtpChallenge).where(
                        PhoneOtpChallenge.expires_at < datetime.now(UTC) - timedelta(days=1)
                    )
                )
            # Bound each batch; each delivery gets its own short transaction. Verification mail
            # first: a member is waiting for it. The owner's alerts are one summary a day
            # (REGISTRATION_ALERT_DAILY), or one email each as before.
            for _ in range(20):
                async with session_scope(bypass_rls=True) as session:
                    verified = await deliver_verification_next(session)
                alerted = False
                if not settings.REGISTRATION_ALERT_DAILY:
                    async with session_scope(bypass_rls=True) as session:
                        alerted = await deliver_next(session)
                if not verified and not alerted:
                    break
            if settings.REGISTRATION_ALERT_DAILY:
                async with session_scope(bypass_rls=True) as session:
                    await deliver_summary(session)
            async with session_scope(bypass_rls=True) as session:
                await deliver_reminder_next(session)
        except Exception as exc:  # recover from temporary database outages
            log.warning("registration_alert_worker_retry", error_type=type(exc).__name__)
        await asyncio.sleep(5)
