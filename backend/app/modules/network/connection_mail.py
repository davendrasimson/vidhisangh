"""Connection requests by email, with a one-tap Accept link (17 December 2026).

Why: by December 2026 members had sent 179 connection requests and 14 had been accepted.
The recipient only learnt of a request inside the app (and by push, if they had the app), and
most never signed in again to see it: 4 of 179 request notifications were ever read.

Now every pending request reaches the recipient by email too, from the ``connection_mail``
job (systemd timer, every 10 minutes): one email per recipient covering all their un-notified
requests, each with its own **Accept** button. The button opens ``/connect/<token>`` on the
website, which shows who is asking and accepts on a tap, signed in or not (the token is the
authorisation, like the unsubscribe links). The job runs outside the request because the
recipient's address sits in another tenant's ``users`` row, hidden by RLS from the requester's
session, and because SMTP must not slow or fail the request.

The Daily brief carries the same: the morning email lists waiting requests with Accept links,
and the morning push ends with "· N connection requests waiting".
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from html import escape

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelMessage, ChannelProvider
from app.core.database import apply_rls_context
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.identity.models import User
from app.modules.network import blocks
from app.modules.network.models import Connection, ConnectionStatus, NetworkIdentity
from app.modules.notifications.announcements import SKIP_DOMAINS, _shell, base_url, footer_html  # noqa: F401
from app.modules.notifications.models import NotificationChannel, NotificationPreference, NotificationType
from app.modules.notifications.whatsapp_updates import first_name

log = structlog.get_logger("app.connection_mail")

# An emailed Accept link works this long; after that the request is still there in the app.
TOKEN_VALID_DAYS = 90
# Accept buttons per email; the rest are "and N more" behind "See all requests".
BUTTONS = 3
# Requests per job run: Titan allows 50 messages an hour from the account, shared with the
# morning brief and the invitations, so a backlog drains over a few runs.
BATCH = 8


def accept_url(token: str) -> str:
    return f"{base_url()}/connect/{token}"


def ensure_token(connection: Connection) -> str:
    """Requests made before 0096 have no token; give them one the first time they are emailed."""
    if not connection.accept_token:
        connection.accept_token = secrets.token_urlsafe(32)
    return connection.accept_token


def _describe(identity: NetworkIdentity | None, fallback: str = "A member") -> tuple[str, str]:
    """Display name and a one-line description (headline, city) of the requester."""
    if identity is None:
        return fallback, ""
    bits = [b for b in (identity.headline, identity.city) if b]
    return identity.display_name, ", ".join(bits)


# ── Pending requests, for the brief and the People page ───────────────────────
@dataclass
class PendingRequest:
    connection: Connection
    requester: NetworkIdentity | None

    @property
    def name(self) -> str:
        return _describe(self.requester)[0]


async def pending_for(session: AsyncSession, user_id: uuid.UUID, *, limit: int | None = None) -> list[PendingRequest]:
    """The member's unanswered requests, newest first, with who sent them. Blocked members are left out."""
    stmt = select(Connection).where(
        Connection.addressee_id == user_id, Connection.status == ConnectionStatus.PENDING,
        Connection.deleted_at.is_(None)).order_by(Connection.created_at.desc())
    rows = list(await session.scalars(stmt))
    hidden = await blocks.hidden_user_ids(session, user_id)
    rows = [c for c in rows if c.requester_id not in hidden]
    if limit is not None:
        rows = rows[:limit]
    people = {}
    if rows:
        people = {i.user_id: i for i in await session.scalars(
            select(NetworkIdentity).where(NetworkIdentity.user_id.in_([c.requester_id for c in rows])))}
    return [PendingRequest(c, people.get(c.requester_id)) for c in rows]


async def pending_count(session: AsyncSession, user_id: uuid.UUID) -> int:
    return len(await pending_for(session, user_id))


def push_suffix(count: int) -> str:
    """Appended to the morning push body when requests are waiting."""
    if count <= 0:
        return ""
    return f" · {count} connection request{'s' if count != 1 else ''} waiting"


def brief_block(name: str, pending: list[PendingRequest], total: int) -> tuple[str, str]:
    """A section for the Daily brief email: who is waiting, an Accept link each. Empty when nobody is."""
    if not pending:
        return "", ""
    people_url = f"{base_url()}/app/dashboard?tab=network"
    heading = f"{total} advocate{'s' if total != 1 else ''} want{'' if total != 1 else 's'} to connect with you"
    text_lines = [heading.upper()]
    html_items = []
    for p in pending:
        who, what = _describe(p.requester)
        url = accept_url(ensure_token(p.connection))
        text_lines.append(f"{who}{f' ({what})' if what else ''} — Accept: {url}")
        html_items.append(
            f'<div style="margin-top:8px;font-size:14px;color:#1a1d29"><strong>{escape(who)}</strong>'
            + (f' <span style="color:#5d6477">· {escape(what)}</span>' if what else "")
            + f' &nbsp;<a href="{escape(url)}" style="display:inline-block;background:#1f4e8c;color:#fff;text-decoration:none;'
              f'padding:4px 12px;border-radius:999px;font-size:13px;font-weight:600">Accept</a></div>')
    more = total - len(pending)
    if more > 0:
        text_lines.append(f"and {more} more: {people_url}")
        html_items.append(f'<div style="margin-top:8px;font-size:13px"><a href="{escape(people_url)}" style="color:#1f4e8c">and {more} more</a></div>')
    text_lines.append("")
    html = (f'<tr><td style="padding:14px 20px;border-top:1px solid #e6e8ef">'
            f'<div style="font-size:12px;letter-spacing:.04em;text-transform:uppercase;color:#1f4e8c;font-weight:700">Your network</div>'
            f'<div style="margin-top:4px;font-size:15px;font-weight:600;color:#1a1d29">{escape(heading)}</div>'
            + "".join(html_items) + "</td></tr>")
    return "\n".join(text_lines), html


# ── The request email ──────────────────────────────────────────────────────────
def render(addressee: User, pending: list[PendingRequest]) -> ChannelMessage:
    """One email for all of the member's un-notified requests: who is asking, an Accept button each."""
    name = first_name(addressee.full_name, "en")
    first_who, first_what = _describe(pending[0].requester)
    others = len(pending) - 1
    if others == 0:
        subject = f"{first_who} wants to connect with you on VidhiSangh"
        intro = f"{first_who}{f' ({first_what})' if first_what else ''} would like to connect with you on VidhiSangh."
    else:
        subject = f"{first_who} and {others} other{'s' if others != 1 else ''} want to connect with you on VidhiSangh"
        intro = f"{len(pending)} advocates would like to connect with you on VidhiSangh:"
    paragraphs = [intro]
    buttons: list[tuple[str, str]] = []
    for p in pending[:BUTTONS]:
        who, what = _describe(p.requester)
        if others:
            paragraphs.append(f"• {who}{f', {what}' if what else ''}" + (f' — "{p.connection.message}"' if p.connection.message else ""))
        elif p.connection.message:
            paragraphs.append(f'"{p.connection.message}"')
        buttons.append((f"Accept {first_name(who, 'en')}" if others else "Accept", accept_url(ensure_token(p.connection))))
    if len(pending) > BUTTONS:
        paragraphs.append(f"and {len(pending) - BUTTONS} more.")
    buttons.append(("See all requests", f"{base_url()}/app/dashboard?tab=network"))
    paragraphs.append("Accept opens a page that confirms the connection in one tap, no sign-in needed. "
                      "Connected members see each other's posts and can message each other.")
    footer = (f"You get this because a VidhiSangh member asked to connect with you. "
              f"Turn these emails off under Settings → Notifications: {base_url()}/app/settings/notifications")
    text, html = _shell(greeting=f"Hello {name},", paragraphs=paragraphs, buttons=buttons,
                        closing="Warm regards,\nThe VidhiSangh team", footer=footer, title=subject)
    return ChannelMessage(to_email=addressee.email, to_name=addressee.full_name, subject=subject[:120],
                          body=text, html=html, link=buttons[0][1])


# ── The job ────────────────────────────────────────────────────────────────────
async def _commit(session: AsyncSession) -> None:
    """The RLS bypass is transaction-local: re-apply it after every commit (see brief/service._commit)."""
    await session.commit()
    await apply_rls_context(session, None, bypass=True)


async def recipients_due(session: AsyncSession, *, limit: int = BATCH) -> list[uuid.UUID]:
    """Addressees with a pending request not yet emailed, oldest request first. Needs RLS bypass."""
    stmt = (select(Connection.addressee_id, func.min(Connection.created_at).label("first"))
            .where(Connection.status == ConnectionStatus.PENDING, Connection.notified_at.is_(None),
                   Connection.deleted_at.is_(None))
            .group_by(Connection.addressee_id).order_by("first").limit(limit))
    return [row[0] for row in (await session.execute(stmt)).all()]


async def _email_allowed(session: AsyncSession, user: User | None) -> bool:
    if user is None or not user.email or not user.is_active or user.deleted_at is not None:
        return False
    if (user.email.rsplit("@", 1)[-1].lower()) in SKIP_DOMAINS:
        return False
    off = await session.scalar(select(NotificationPreference.id).where(
        NotificationPreference.user_id == user.id, NotificationPreference.channel == NotificationChannel.EMAIL,
        NotificationPreference.enabled.is_(False)))
    return off is None


async def send_pending(session: AsyncSession, sender: ChannelProvider, *, limit: int = BATCH,
                       dry_run: bool = False) -> dict[str, int]:
    """Emails each due recipient once about all their un-notified requests. Every request covered is
    marked ``notified_at`` before the send (a failure is logged and tried again next run). Members
    who cannot be emailed are marked too, so the job does not return to them every run."""
    report = {"emails": 0, "requests": 0, "failed": 0, "skipped": 0}
    if not dry_run and (not sender.configured or sender.name != "email"):
        report["skipped"] = -1
        return report
    for user_id in await recipients_due(session, limit=limit):
        user = await session.get(User, user_id)
        due = [p for p in await pending_for(session, user_id) if p.connection.notified_at is None]
        if not due:
            continue
        if dry_run:
            report["emails"] += 1
            report["requests"] += len(due)
            continue
        now = datetime.now(UTC)
        for p in due:
            p.connection.notified_at = now
        if not await _email_allowed(session, user):
            report["skipped"] += 1
            await _commit(session)
            continue
        message = render(user, due)
        await _commit(session)  # claimed: a crash mid-send never emails twice
        try:
            await sender.send(message)
        except Exception as exc:  # noqa: BLE001 — the next member still gets theirs
            for p in due:
                p.connection.notified_at = None
            report["failed"] += 1
            log.warning("connection_mail_failed", error=type(exc).__name__)
        else:
            report["emails"] += 1
            report["requests"] += len(due)
        await _commit(session)
    log.info("connection_mail", **report)
    return report


# ── Accept by token (the public page) ──────────────────────────────────────────
@dataclass
class TokenView:
    connection: Connection
    requester: NetworkIdentity | None
    addressee: User | None


async def by_token(session: AsyncSession, token: str) -> TokenView:
    """The request behind an Accept link, or NotFound when it is spent, expired or unknown."""
    if not token or len(token) > 64:
        raise NotFoundError("This link is not valid.")
    connection = await session.scalar(select(Connection).where(
        Connection.accept_token == token, Connection.deleted_at.is_(None)))
    if connection is None:
        raise NotFoundError("This link is not valid.")
    if connection.status != ConnectionStatus.PENDING:
        raise ConflictError("This request has already been answered.")
    sent_at = connection.created_at
    if sent_at is not None and sent_at.tzinfo is None:
        sent_at = sent_at.replace(tzinfo=UTC)  # SQLite (tests) hands back naive timestamps
    if sent_at is not None and sent_at < datetime.now(UTC) - timedelta(days=TOKEN_VALID_DAYS):
        raise NotFoundError("This link has expired. Sign in to see the request.")
    requester = await session.scalar(select(NetworkIdentity).where(NetworkIdentity.user_id == connection.requester_id))
    addressee = await session.get(User, connection.addressee_id)
    return TokenView(connection, requester, addressee)


async def accept_by_token(session: AsyncSession, token: str) -> TokenView:
    """Accepts the request the link stands for and tells the requester, exactly as the in-app Accept does."""
    from app.modules.notifications.service import create_notification

    view = await by_token(session, token)
    c = view.connection
    if await blocks.is_blocked_either_way(session, c.requester_id, c.addressee_id):
        raise ConflictError("This member is not available.")
    c.status = ConnectionStatus.ACCEPTED
    c.responded_at = datetime.now(UTC)
    c.accept_token = None
    me = await session.scalar(select(NetworkIdentity).where(NetworkIdentity.user_id == c.addressee_id))
    my_name = me.display_name if me else (view.addressee.full_name if view.addressee else "A member")
    await create_notification(
        session, user_id=c.requester_id, type=NotificationType.CONNECTION_ACCEPTED, actor_id=c.addressee_id,
        actor_name=my_name, message=f"{my_name} accepted your connection request", link=f"/app/people/{c.addressee_id}",
        push_title=f"{my_name} accepted your request", push_body="You are now connected.",
    )
    await session.flush()
    return view
