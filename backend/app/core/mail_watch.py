"""What member mail's routes have carried and whether they are working.

Two things the single mailbox could not do (December 2026):

- **An hourly number for each route**, counted in Redis over a rolling hour, so a mailbox with a
  quota is never asked for more. Bulk mail (the digest, an announcement) stops ``SMTP_URGENT_RESERVE``
  short of it, so mail a member is waiting for always has room.
- **An alarm.** A route that has refused every message for ``MAIL_ALARM_AFTER_MINUTES`` is
  reported to the owner by the other route and as a notification on the platform admins' phones
  and in the app, once every six hours while it lasts, and once more when it works again.
  (27-30 Dec 2026: the mailbox refused everything for 73 hours and only the log knew.)

- **The sending service's credits.** Brevo accepts a message over SMTP and then does not send it
  when the account has no credits left; nothing at sending time says so (found on 1 Jan 2027 with
  the first test message). So a Brevo relay has room only while its credits, read from its API,
  less the invitations still to go out today (they use the same account), leave
  ``SMTP_RELAY_KEEP_CREDITS`` in hand. Credits that cannot be read count as none: the mailbox
  carries the message, which is the safe side.

Nothing here may stop a message: every Redis or alarm failure is logged and passed over.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select

from app.core.config import settings
from app.core.redis import get_redis

if TYPE_CHECKING:
    from app.core.channels import EmailSmtpProvider, MailRoute

log = structlog.get_logger("app.mail")

BUCKET_SECONDS = 600
# Seven ten-minute buckets: the hour just past, counted a little long rather than a little short.
WINDOW_BUCKETS = 7
ALARM_MIN_FAILURES = 3
ALARM_REPEAT_SECONDS = 6 * 3600
_STATE_TTL = 7 * 24 * 3600


def _bucket(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // BUCKET_SECONDS)


def _sent_key(route: str, bucket: int) -> str:
    return f"mail:sent:{route}:{bucket}"


def _key(route: str, what: str) -> str:
    return f"mail:fail:{route}:{what}"


def reserve(route: MailRoute) -> int:
    """How many of the route's hourly number bulk mail must leave alone."""
    return min(settings.SMTP_URGENT_RESERVE, route.hourly_limit // 2)


async def used(route: str, now: float | None = None) -> int:
    """Messages the route carried in the last hour, from every process (0 when Redis is away)."""
    try:
        redis = get_redis()
        current = _bucket(now)
        total = 0
        for bucket in range(current - WINDOW_BUCKETS + 1, current + 1):
            total += int(await redis.get(_sent_key(route, bucket)) or 0)
        return total
    except Exception as exc:
        log.warning("mail_count_unavailable", route=route, error=type(exc).__name__)
        return 0


async def has_room(route: MailRoute, *, bulk: bool, now: float | None = None) -> bool:
    return await room_in(route, bulk=bulk, now=now) == 0


async def room_in(route: MailRoute, *, bulk: bool, now: float | None = None) -> int:
    """Seconds until the route can take one more message of this kind; 0 when it can now."""
    if needs_credits(route) and (await relay_spare() or 0) <= 0:
        return CREDITS_WAIT_SECONDS
    if route.hourly_limit <= 0:
        return 0
    limit = route.hourly_limit - (reserve(route) if bulk else 0)
    moment = time.time() if now is None else now
    try:
        redis = get_redis()
        current = _bucket(moment)
        buckets = range(current - WINDOW_BUCKETS + 1, current + 1)
        counts = [int(await redis.get(_sent_key(route.name, bucket)) or 0) for bucket in buckets]
    except Exception as exc:
        log.warning("mail_count_unavailable", route=route.name, error=type(exc).__name__)
        return 0
    over = sum(counts) - limit
    if over < 0:
        return 0
    # The oldest buckets leave the hour first: wait for enough of them to go.
    for bucket, count in zip(buckets, counts, strict=True):
        over -= count
        if over < 0:
            return max(1, int((bucket + WINDOW_BUCKETS) * BUCKET_SECONDS - moment))
    return BUCKET_SECONDS  # a limit of nothing at all: no bucket's leaving makes room


# --- the sending service's credits ---------------------------------------------------------------

CREDITS_WAIT_SECONDS = 3600   # credits come back with the day or the plan, not within the hour
SPARE_TTL = 120               # how long one reading of the credits is used
_SPARE_KEY = "mail:relay:spare"
_SPARE_USED_KEY = "mail:relay:spare-used"
ACCOUNT_URL = "https://api.brevo.com/v3/account"


def needs_credits(route: MailRoute) -> bool:
    return route.name == "relay" and "brevo" in route.host.lower()


async def fetch_credits() -> int | None:
    """Email credits left on the Brevo account, or None when they cannot be read."""
    import httpx

    from app.modules.outreach.provider_events import api_key

    key = api_key()
    if not key:
        return None
    async with httpx.AsyncClient(timeout=15) as client:
        answer = await client.get(ACCOUNT_URL, headers={"api-key": key, "accept": "application/json"})
    answer.raise_for_status()
    plans = [p for p in answer.json().get("plan") or [] if p.get("creditsType") == "sendLimit"]
    return sum(int(p.get("credits") or 0) for p in plans) if plans else None


async def invitations_due() -> int:
    """Invitations still to go out today: they are sent through the same account."""
    from app.core import deps
    from app.modules.outreach import service as outreach

    async with deps.bypass_session_scope() as session:
        cfg = await outreach.get_settings(session)
        return 0 if cfg.paused else await outreach.budget_today(session)


async def relay_spare() -> int | None:
    """Messages the sending service can take for member mail now: its credits, less the
    invitations still due today, less the margin, less what went since the reading. None when
    it cannot be known. One reading serves every process for ``SPARE_TTL`` seconds."""
    redis = None
    try:
        redis = get_redis()
        cached = await redis.get(_SPARE_KEY)
        if cached is not None:
            if cached == "?":
                return None
            return int(cached) - int(await redis.get(_SPARE_USED_KEY) or 0)
    except Exception as exc:
        log.warning("mail_count_unavailable", route="relay", error=type(exc).__name__)
        redis = None
    spare: int | None
    try:
        credits = await fetch_credits()
        spare = None if credits is None else (
            credits - await invitations_due() - settings.SMTP_RELAY_KEEP_CREDITS)
    except Exception as exc:
        log.warning("mail_relay_credits_unreadable", error=type(exc).__name__)
        spare = None
    if spare is None or spare <= 0:
        log.warning("mail_relay_passed_over", spare=spare,
                    reason="credits unknown" if spare is None else "no credits to spare")
    if redis is not None:
        try:
            await redis.set(_SPARE_KEY, "?" if spare is None else str(spare), ex=SPARE_TTL)
            await redis.delete(_SPARE_USED_KEY)
        except Exception as exc:
            log.warning("mail_count_unavailable", route="relay", error=type(exc).__name__)
    return spare


async def sent(
    provider: EmailSmtpProvider, route: MailRoute, now: float | None = None, *, count: bool = True
) -> None:
    """Count the message and, if the route had been failing, say that it works again.
    ``count=False`` is for a check that logged in and sent nothing."""
    try:
        redis = get_redis()
        if count and route.hourly_limit > 0:
            key = _sent_key(route.name, _bucket(now))
            if await redis.incr(key) == 1:
                await redis.expire(key, BUCKET_SECONDS * (WINDOW_BUCKETS + 1))
        if count and needs_credits(route) and await redis.incr(_SPARE_USED_KEY) == 1:
            await redis.expire(_SPARE_USED_KEY, SPARE_TTL)
        alarmed = await redis.getdel(_key(route.name, "alarmed"))
        since = await redis.getdel(_key(route.name, "since"))
        if since:
            await redis.delete(_key(route.name, "count"))
        if alarmed and since:
            await _tell_owner(
                provider, route, subject=f"VidhiSangh member email: the {words(route)} is working again",
                lines=[f"The {words(route)} has just sent a message. It had refused everything since {_ist(float(since))}."],
            )
    except Exception as exc:
        log.warning("mail_watch_failed", route=route.name, error=type(exc).__name__)


async def failed(
    provider: EmailSmtpProvider, route: MailRoute, exc: Exception, now: float | None = None
) -> None:
    """Note the failure; raise the alarm once the route has done nothing but fail for long enough."""
    moment = time.time() if now is None else now
    try:
        redis = get_redis()
        since_raw = await redis.get(_key(route.name, "since"))
        if since_raw is None:
            await redis.set(_key(route.name, "since"), str(moment), ex=_STATE_TTL)
            since = moment
        else:
            since = float(since_raw)
        count = await redis.incr(_key(route.name, "count"))
        if count == 1:
            await redis.expire(_key(route.name, "count"), _STATE_TTL)
        after = settings.MAIL_ALARM_AFTER_MINUTES * 60
        if not after or moment - since < after or count < ALARM_MIN_FAILURES:
            return
        if await redis.get(_key(route.name, "alarmed")):
            return
        await redis.set(_key(route.name, "alarmed"), "1", ex=ALARM_REPEAT_SECONDS)
    except Exception as err:
        log.warning("mail_watch_failed", route=route.name, error=type(err).__name__)
        return
    log.error("mail_route_down", route=route.name, since=_ist(since), failures=count, error=type(exc).__name__)
    others = [other for other in provider.routes if other is not route]
    carrying = (f"Member email is going out by the {words(others[0])} meanwhile."
                if others else "There is no second route: member email is not going out.")
    await _tell_owner(
        provider, route, subject=f"VidhiSangh member email: the {words(route)} is refusing mail",
        lines=[
            f"The {words(route)} has refused every message since {_ist(since)} "
            f"({count} attempts; the last error was {type(exc).__name__}).",
            carrying,
            "Verification emails are retried by themselves. Check the account's password, quota and standing.",
        ],
    )


def words(route: MailRoute) -> str:
    return "sending service" if route.name == "relay" else "mailbox"


def _ist(moment: float) -> str:
    return datetime.fromtimestamp(moment, UTC).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d/%m/%Y, %I:%M %p IST")


async def _tell_owner(provider: EmailSmtpProvider, route: MailRoute, *, subject: str, lines: list[str]) -> None:
    """By email through the other route(s), and as a notification to every platform admin (in the
    app and on their phones), which needs no mail at all."""
    from app.core import deps
    from app.core.channels import ChannelMessage  # imports this module
    from app.modules.identity.models import User
    from app.modules.notifications.models import Notification, NotificationType
    from app.modules.notifications.service import _dispatch_push

    others = [other for other in provider.routes if other is not route]
    if others and settings.REGISTRATION_ALERT_EMAIL:
        try:
            await provider.deliver(
                ChannelMessage(to_email=settings.REGISTRATION_ALERT_EMAIL, to_name=None, subject=subject,
                               body="\n\n".join(lines)),
                others, watch=False,
            )
        except Exception as exc:
            log.warning("mail_alarm_email_failed", error=type(exc).__name__)
    try:
        async with deps.bypass_session_scope() as session:
            admins = (await session.scalars(
                select(User).where(User.is_superuser.is_(True), User.is_active.is_(True), User.deleted_at.is_(None))
            )).all()
            message = f"{subject.removeprefix('VidhiSangh member email: ').capitalize()}. {lines[0]}"[:400]
            for admin in admins:
                session.add(Notification(user_id=admin.id, type=NotificationType.SUPPORT_UPDATE,
                                         message=message, link="/app/platform-admin"))
                await _dispatch_push(session, user_id=admin.id, type=NotificationType.SUPPORT_UPDATE,
                                     message=message, link="/app/platform-admin", title="VidhiSangh member email")
    except Exception as exc:
        log.warning("mail_alarm_notification_failed", error=type(exc).__name__)
