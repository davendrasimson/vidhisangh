"""The network digest (owner, 30 Dec 2026): what a member's morning email and notification say now that
VidhiSangh is the fraternity's network and nothing else. It replaces VidhiSangh Daily on those channels.

What it carries, in this order, and only what is true for the member that day:

* connection requests waiting for them (an Accept button each);
* new posts by members (their connections first); never the official account's posts;
* colleagues who joined from their city in the last week and are listed for everyone;
* a line asking them to post.

When none of the first three exists the member hears nothing, except on Mondays, when a short nudge goes
(how many colleagues from their city are here, and "introduce yourself"). An empty email every morning
teaches people to ignore us.

It reuses the Daily tables, so nothing new to migrate: `daily_brief_emails` and `daily_brief_sends`
(one row per member per day, lead ``network``), the email switch `daily_brief_email_prefs` and its one-tap
unsubscribe link. Who gets which channel is unchanged (`service.recipients`, `service.email_recipients`).
"""

from __future__ import annotations

import asyncio
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from html import escape

import structlog
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelMessage, ChannelProvider, MailQuotaReached
from app.core.database import apply_rls_context
from app.core.push import PushMessage, PushSender
from app.modules.brief import email as brief_email
from app.modules.brief import service
from app.modules.brief.models import DailyBriefEmail, DailyBriefSend
from app.modules.identity.models import User
from app.modules.network import connection_mail
from app.modules.network.models import (
    Connection, ConnectionStatus, NetworkIdentity, OfficialPost, Post, PostVisibility, UserBlock,
)
from app.modules.notifications.models import PushDevice
from app.modules.notifications.whatsapp_updates import first_name

log = structlog.get_logger(__name__)

LEAD = "network"
POSTS = 3           # posts shown
PEOPLE = 3          # new colleagues shown
JOINED_DAYS = 7     # "joined from your city" looks this far back
NUDGE_WEEKDAY = 0   # Monday: the one day a member with nothing new still hears from us


@dataclass
class Digest:
    waiting: list[connection_mail.PendingRequest] = field(default_factory=list)
    posts: list[Post] = field(default_factory=list)
    people: list[NetworkIdentity] = field(default_factory=list)
    city: str | None = None
    in_city: int = 0  # listed members in the member's city, themselves excluded

    @property
    def has_news(self) -> bool:
        return bool(self.waiting or self.posts or self.people)


def posts_since(day: date) -> datetime:
    """Yesterday morning; on Monday, Saturday morning (nothing goes out on Sunday)."""
    back = 2 if day.weekday() == 0 else 1
    return datetime(day.year, day.month, day.day, tzinfo=service.IST).astimezone(UTC) - timedelta(days=back)


async def compose(session: AsyncSession, user_id: uuid.UUID, day: date, now: datetime | None = None) -> Digest:
    now = now or datetime.now(UTC)
    out = Digest(waiting=await connection_mail.pending_for(session, user_id))
    blocked = {b if a == user_id else a for a, b in (await session.execute(
        select(UserBlock.blocker_id, UserBlock.blocked_id).where(or_(UserBlock.blocker_id == user_id, UserBlock.blocked_id == user_id)))).all()}
    links = (await session.execute(select(Connection.requester_id, Connection.addressee_id, Connection.status).where(
        Connection.deleted_at.is_(None), or_(Connection.requester_id == user_id, Connection.addressee_id == user_id)))).all()
    known = {b if a == user_id else a for a, b, _ in links}
    connected = {b if a == user_id else a for a, b, status in links if status == ConnectionStatus.ACCEPTED}

    # Posts by members: public ones, and connections-only ones from the member's own connections.
    official = select(OfficialPost.post_id)
    rows = (await session.scalars(
        select(Post).where(Post.deleted_at.is_(None), Post.created_at >= posts_since(day), Post.author_id != user_id,
                           Post.id.not_in(official))
        .order_by(Post.created_at.desc()).limit(40))).all()
    seen = [p for p in rows if p.author_id not in blocked
            and (p.visibility == PostVisibility.PUBLIC or p.author_id in connected)]
    seen.sort(key=lambda p: (p.author_id not in connected, -p.created_at.timestamp()))
    authors: set[uuid.UUID] = set()
    for post in seen:  # one post an author, so one busy member does not fill the email
        if post.author_id not in authors and len(out.posts) < POSTS:
            authors.add(post.author_id)
            out.posts.append(post)

    me = await session.scalar(select(NetworkIdentity).where(NetworkIdentity.user_id == user_id))
    out.city = (me.city or "").strip() or None if me else None
    if out.city:
        # Only members listed for everyone: a judicial officer, or anyone who chose a narrower audience, is never named.
        listed = [func.lower(NetworkIdentity.city) == out.city.lower(), NetworkIdentity.user_id != user_id,
                  NetworkIdentity.discoverable.is_(True), NetworkIdentity.audience == "everyone",
                  NetworkIdentity.is_judicial.is_(False), NetworkIdentity.deleted_at.is_(None)]
        out.in_city = int(await session.scalar(select(func.count()).select_from(NetworkIdentity).where(*listed)) or 0)
        new = (await session.scalars(select(NetworkIdentity).where(
            *listed, NetworkIdentity.created_at >= now - timedelta(days=JOINED_DAYS))
            .order_by(NetworkIdentity.created_at.desc()).limit(PEOPLE + len(known) + len(blocked)))).all()
        out.people = [p for p in new if p.user_id not in known and p.user_id not in blocked][:PEOPLE]
    return out


def due(digest: Digest, day: date) -> bool:
    """Whether the member hears from us today: something new, or Monday's nudge."""
    return digest.has_news or day.weekday() == NUDGE_WEEKDAY


# ── Wording ─────────────────────────────────────────────────────────────
def _excerpt(post: Post, limit: int = 200) -> str:
    text = re.sub(r"\s+", " ", (post.title + ". " if post.title else "") + (post.content or "")).strip()
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def headline(digest: Digest) -> str:
    """The subject line and the push body's opening: the most personal thing first."""
    if digest.waiting:
        first = digest.waiting[0].name
        more = len(digest.waiting) - 1
        return f"{first} wants to connect with you" if not more else f"{first} and {_count(more, 'other', 'others')} want to connect with you"
    if digest.posts:
        return f"{digest.posts[0].author_name} posted on VidhiSangh"
    if digest.people:
        return f"{digest.people[0].display_name} joined from {digest.city}"
    if digest.city and digest.in_city:
        return f"{_count(digest.in_city, 'colleague', 'colleagues')} from {digest.city} {'is' if digest.in_city == 1 else 'are'} on VidhiSangh"
    return "Introduce yourself to the fraternity"


def push_message(digest: Digest) -> tuple[str, str, str]:
    """Title, body and the page to open."""
    parts = []
    if digest.waiting:
        parts.append(_count(len(digest.waiting), "request waiting", "requests waiting"))
    if digest.posts:
        parts.append(_count(len(digest.posts), "new post", "new posts"))
    if digest.people:
        parts.append(f"{_count(len(digest.people), 'colleague', 'colleagues')} joined from {digest.city}")
    if not parts:
        return "Your network", headline(digest) + ". Say hello with a first post.", "/app/dashboard?compose=hello&from=push"
    page = "/app/dashboard?tab=network&from=push" if digest.waiting else "/app/dashboard?from=push"
    return "Your network", f"{headline(digest)}. " + " · ".join(parts) + ".", page


_CELL = 'style="padding:14px 20px;border-top:1px solid #e6e8ef"'
_KICKER = 'style="font-size:12px;letter-spacing:.04em;text-transform:uppercase;color:#1f4e8c;font-weight:700"'
_BUTTON = ('style="display:inline-block;background:#1f4e8c;color:#fff;text-decoration:none;padding:10px 18px;'
           'border-radius:8px;font-weight:600"')


def render(user: User, digest: Digest, day: date, unsubscribe_url: str) -> ChannelMessage:
    base = brief_email.base_url()
    home, people_url = f"{base}/app/dashboard?from=email", f"{base}/app/people?from=email"
    write_url, settings_url = f"{base}/app/dashboard?compose=new&from=email", f"{base}/app/settings/notifications"
    name = first_name(user.full_name, "en")
    day_text = day.strftime("%A %d/%m/%Y")
    subject = headline(digest)[:120]

    text = [f"VidhiSangh · your network · {day_text}", f"Good morning, {name}." if name else "Good morning.", ""]
    html = [f'<tr><td style="padding:18px 20px 6px"><div style="font-size:12px;letter-spacing:.04em;text-transform:uppercase;color:#5d6477">'
            f'VidhiSangh · your network · {escape(day_text)}</div>'
            f'<div style="margin-top:6px;font-size:16px;color:#1a1d29">Good morning{", " + escape(name) if name else ""}.</div></td></tr>']

    waiting_text, waiting_html = connection_mail.brief_block(
        user.full_name or "", digest.waiting[:connection_mail.BUTTONS], len(digest.waiting))
    if waiting_text:
        text.append(waiting_text)
        html.append(waiting_html)

    if digest.posts:
        text.append("NEW FROM YOUR COLLEAGUES")
        cards = []
        for post in digest.posts:
            who = post.author_name + (f" ({post.author_headline})" if post.author_headline else "")
            text += [who, _excerpt(post), ""]
            cards.append(
                f'<div style="margin-top:10px"><div style="font-size:14px;color:#1a1d29"><strong>{escape(post.author_name)}</strong>'
                + (f' <span style="color:#5d6477">· {escape(post.author_headline)}</span>' if post.author_headline else "")
                + f'</div><div style="margin-top:3px;font-size:14px;color:#3a3f52;line-height:1.5">{escape(_excerpt(post))}</div></div>')
        text += [f"Read and reply: {home}", ""]
        html.append(f'<tr><td {_CELL}><div {_KICKER}>New from your colleagues</div>' + "".join(cards)
                    + f'<div style="margin-top:10px"><a href="{escape(home)}" style="color:#1f4e8c">Read and reply</a></div></td></tr>')

    if digest.people:
        heading = f"Joined from {digest.city} this week"
        text.append(heading.upper())
        rows = []
        for person in digest.people:
            url = f"{base}/app/people/{person.user_id}?from=email"
            text.append(f"{person.display_name}{f' ({person.headline})' if person.headline else ''}: {url}")
            rows.append(
                f'<div style="margin-top:8px;font-size:14px;color:#1a1d29"><strong>{escape(person.display_name)}</strong>'
                + (f' <span style="color:#5d6477">· {escape(person.headline)}</span>' if person.headline else "")
                + f' &nbsp;<a href="{escape(url)}" style="color:#1f4e8c">View and connect</a></div>')
        text.append("")
        html.append(f'<tr><td {_CELL}><div {_KICKER}>{escape(heading)}</div>' + "".join(rows) + "</td></tr>")

    if not digest.has_news:
        line = (f"{_count(digest.in_city, 'colleague', 'colleagues')} from {digest.city} {'is' if digest.in_city == 1 else 'are'} "
                "on VidhiSangh. A first post is how they find you." if digest.city and digest.in_city
                else "A first post is how colleagues find you: who you are, where you practise, what you take up.")
        text += [line, f"Find colleagues: {people_url}", ""]
        html.append(f'<tr><td {_CELL}><div style="font-size:15px;color:#1a1d29;line-height:1.5">{escape(line)}</div>'
                    f'<div style="margin-top:8px"><a href="{escape(people_url)}" style="color:#1f4e8c">Find colleagues</a></div></td></tr>')

    ask = "Something to share? A question for colleagues, a milestone, news from your bar."
    text += [ask, f"Write a post: {write_url}", "",
             "You get this email because you are a VidhiSangh member. It comes only when there is something new for you, and on Mondays.",
             f"Stop these emails: {unsubscribe_url}", f"Settings: {settings_url}"]
    html.append(
        f'<tr><td {_CELL}><div style="font-size:15px;color:#1a1d29;line-height:1.5">{escape(ask)}</div>'
        f'<div style="margin-top:10px"><a href="{escape(write_url)}" {_BUTTON}>Write a post</a></div></td></tr>'
        f'<tr><td style="padding:12px 20px 20px;border-top:1px solid #e6e8ef;font-size:12px;color:#5d6477;line-height:1.5">'
        f'You get this email because you are a VidhiSangh member. It comes only when there is something new for you, and on Mondays. '
        f'<a href="{escape(unsubscribe_url)}" style="color:#5d6477">Stop these emails</a> · <a href="{escape(settings_url)}" style="color:#5d6477">Settings</a></td></tr>')
    html_doc = ('<!doctype html><html lang="en"><body style="margin:0;background:#f6f7fb;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif">'
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f6f7fb;padding:20px 0"><tr><td align="center">'
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#fff;border:1px solid #e6e8ef;border-radius:14px">'
                + "".join(html) + "</table></td></tr></table></body></html>")
    return ChannelMessage(to_email=user.email, to_name=user.full_name, subject=subject, body="\n".join(text),
                          html=html_doc, unsubscribe_url=unsubscribe_url, bulk=True)


# ── Sending ─────────────────────────────────────────────────────────────
PASSES = 4                        # the first and up to three more
FAILED_PAUSE_SECONDS = 300        # before trying again after failures that were not the quota
LONGEST_WAIT_SECONDS = 75 * 60    # for room: an hourly number frees up within about 70 minutes


async def send_emails(session: AsyncSession, sender: ChannelProvider, day: date, *,
                      retry: bool = False) -> dict[str, int]:
    """Emails the digest to every member who gets email (service.email_recipients), once a day, and only
    when there is something to say (`due`). ``quiet`` counts members with nothing new today.

    A refused email used to be lost for the day (24-26 Dec 2026: about 40 of 90 each morning, the
    mailbox's hourly quota). Now: when no route has room this hour the run stops and the member's row
    says ``waiting`` (``report["waiting"]`` is how long, in seconds). A ``waiting`` member is sent to
    by any later pass or run (nothing was sent); ``retry`` also sends again to the members an earlier
    pass ``failed``. The morning job runs the passes (`app.scripts.daily_brief`). A row left
    ``sending`` is never sent again: it may have gone."""
    report = {"sent": 0, "already": 0, "failed": 0, "quiet": 0, "skipped": 0, "waiting": 0}
    if not service.pushes_on(day):
        return report
    if not sender.configured or sender.name != "email":
        report["skipped"] = -1
        return report
    for user in await service.email_recipients(session):
        row = await session.scalar(select(DailyBriefEmail).where(DailyBriefEmail.user_id == user.id, DailyBriefEmail.for_date == day))
        if row is not None and not (row.status == "waiting" or (retry and row.status == "failed")):
            report["already"] += 1
            continue
        digest = await compose(session, user.id, day)
        if not due(digest, day):
            report["quiet"] += 1
            continue
        pref = await service._email_pref_row(session, user.id)
        if row is None:
            row = DailyBriefEmail(user_id=user.id, for_date=day, lead=LEAD, status="sending")
            session.add(row)
        else:
            row.status, row.detail = "sending", None
        await service._commit(session)
        message = render(user, digest, day, service.unsubscribe_url(pref.token))
        try:
            await sender.send(message)
        except MailQuotaReached as exc:
            row.status, row.detail = "waiting", "no route has room this hour"
            report["waiting"] = exc.retry_after
            await service._commit(session)
            break
        except Exception as exc:  # noqa: BLE001 — the next member still gets theirs
            row.status, row.detail = "failed", f"{type(exc).__name__}: {exc}"[:200]
            report["failed"] += 1
            log.warning("network_digest_email_failed", error=type(exc).__name__)
        else:
            row.status, row.detail = "sent", f"email: {message.subject[:150]}"
            report["sent"] += 1
        await service._commit(session)
    log.info("network_digest_email", day=day.isoformat(), **report)
    return report



async def send_emails_in_passes(session: AsyncSession, sender: ChannelProvider, day: date, *,
                                sleep=None) -> dict[str, int]:  # noqa: ANN001
    """The morning's digest emails: one pass, then up to three more for members an earlier pass could
    not reach, waiting until a route has room again (at most 75 minutes; five minutes after failures
    that were not the quota).
    The report adds up the passes; ``failed`` and ``waiting`` are what is still undelivered at the end."""
    pause = sleep or asyncio.sleep
    total = await send_emails(session, sender, day)
    for _ in range(PASSES - 1):
        if not total["waiting"] and not total["failed"]:
            break
        await session.commit()  # hold nothing open through the wait
        await pause(min(total["waiting"] + 60, LONGEST_WAIT_SECONDS) if total["waiting"]
                    else FAILED_PAUSE_SECONDS)
        await apply_rls_context(session, None, bypass=True)
        again = await send_emails(session, sender, day, retry=True)
        total["sent"] += again["sent"]
        total["failed"], total["waiting"] = again["failed"], again["waiting"]
    return total


async def send_pushes(session: AsyncSession, push: PushSender, day: date) -> dict[str, int]:
    """The same digest as one notification, to members with the app (service.recipients), once a day."""
    report = {"sent": 0, "already": 0, "failed": 0, "quiet": 0}
    if not service.pushes_on(day):
        return report
    for user in await service.recipients(session):
        if await session.scalar(select(DailyBriefSend.id).where(DailyBriefSend.user_id == user.id, DailyBriefSend.for_date == day)):
            report["already"] += 1
            continue
        digest = await compose(session, user.id, day)
        if not due(digest, day):
            report["quiet"] += 1
            continue
        row = DailyBriefSend(user_id=user.id, for_date=day, lead=LEAD, status="sending")
        session.add(row)
        await service._commit(session)
        title, body, page = push_message(digest)
        sent = 0
        for device in (await session.scalars(select(PushDevice).where(PushDevice.user_id == user.id))).all():
            result = await push.send(device.token, PushMessage(title=title, body=body, link=page))
            if result == "sent":
                sent += 1
            elif result == "unregistered":
                await session.delete(device)
        row.status, row.detail = ("sent", f"push x{sent}") if sent else ("failed", "push: not delivered")
        report["sent" if sent else "failed"] += 1
        await service._commit(session)
    log.info("network_digest_push", day=day.isoformat(), **report)
    return report
