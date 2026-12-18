"""Weekly engagement report to the owner (timer vidhisangh-engagement-report, Monday 8 am IST).

The 17 Dec 2026 funnel review found the numbers that matter were not being watched: how many
members get past sign-up, how many come back, how many publish. This mail puts them in the
owner's inbox every week, this week against the week before, so each change can be judged.
"""

from __future__ import annotations

import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelMessage
from app.core.config import settings
from app.modules.brief.models import DailyBriefSend
from app.modules.counsel.models import CounselPage, CounselRequest, PageStatus, RequestKind, RequestStatus
from app.modules.identity.models import RefreshToken, User
from app.modules.network.models import Comment, Connection, ConnectionStatus, OfficialPost, Post
from app.modules.outreach.models import OutreachContact
from app.modules.profile.models import BarVerificationRequest, VerificationStatus

WEEK = timedelta(days=7)
# Where the nightly dump lands (backup-db.sh). The report reads only the newest file's date and the disk, so the
# owner sees a stale backup or a filling disk here too: the nightly failure alerts went unread for two months
# (19 Oct to 17 Dec 2026) while the disk sat at 99%.
BACKUP_DIR = Path("/opt/vidhisangh/backups/db")
BACKUP_STALE = timedelta(hours=30)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


async def _count(session: AsyncSession, stmt) -> int:  # noqa: ANN001
    return int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)


async def window(session: AsyncSession, start: datetime, end: datetime) -> dict[str, int]:
    """Counts for one week [start, end)."""
    members = (User.deleted_at.is_(None), User.is_active.is_(True))
    joined = select(User.id).where(*members, User.created_at >= start, User.created_at < end)
    # Any sign-in, sign-up or token refresh leaves a refresh-token row: "used the app this week".
    active = select(RefreshToken.user_id).where(RefreshToken.created_at >= start, RefreshToken.created_at < end).distinct()
    official = select(OfficialPost.post_id)
    member_posts = select(Post.id).where(Post.deleted_at.is_(None), Post.created_at >= start, Post.created_at < end,
                                         Post.id.not_in(official))
    comments = select(Comment.id).where(Comment.deleted_at.is_(None), Comment.created_at >= start, Comment.created_at < end)
    requests = select(Connection.id).where(Connection.deleted_at.is_(None), Connection.created_at >= start, Connection.created_at < end)
    accepted = select(Connection.id).where(Connection.deleted_at.is_(None), Connection.status == ConnectionStatus.ACCEPTED,
                                           Connection.responded_at >= start, Connection.responded_at < end)
    brief_sent = select(DailyBriefSend.id).where(DailyBriefSend.created_at >= start, DailyBriefSend.created_at < end)
    brief_opened = select(DailyBriefSend.id).where(DailyBriefSend.opened_at >= start, DailyBriefSend.opened_at < end)
    invited = select(OutreachContact.id).where(OutreachContact.sent_at >= start, OutreachContact.sent_at < end)
    inv_opened = invited.where(OutreachContact.opened_at.is_not(None))
    inv_clicked = invited.where(OutreachContact.clicked_at.is_not(None))
    inv_joined = invited.where(OutreachContact.joined_user_id.is_not(None))
    reminders = select(User.id).where(User.email_verification_reminded_at >= start, User.email_verification_reminded_at < end)
    return {
        "joined": await _count(session, joined),
        "active": await _count(session, active),
        "member_posts": await _count(session, member_posts),
        "comments": await _count(session, comments),
        "connection_requests": await _count(session, requests),
        "connections_accepted": await _count(session, accepted),
        "brief_sent": await _count(session, brief_sent),
        "brief_opened": await _count(session, brief_opened),
        "invitations": await _count(session, invited),
        "invitations_opened": await _count(session, inv_opened),
        "invitations_clicked": await _count(session, inv_clicked),
        "invitations_joined": await _count(session, inv_joined),
        "verification_reminders": await _count(session, reminders),
    }


async def totals(session: AsyncSession) -> dict[str, int]:
    """Where the member base stands today."""
    members = (User.deleted_at.is_(None), User.is_active.is_(True))
    all_members = select(User.id).where(*members)
    confirmed = all_members.where(or_(User.is_email_verified.is_(True), User.is_phone_verified.is_(True)))
    ever_in = select(RefreshToken.user_id).distinct()
    with_photo = all_members.where(User.avatar_url.is_not(None))
    pending = select(BarVerificationRequest.id).where(BarVerificationRequest.status == VerificationStatus.PENDING,
                                                      BarVerificationRequest.deleted_at.is_(None))
    waiting = select(Connection.id).where(Connection.deleted_at.is_(None), Connection.status == ConnectionStatus.PENDING)
    live_pages = (CounselPage.status == PageStatus.LISTED, CounselPage.appearances > 0, CounselPage.deleted_at.is_(None))
    open_requests = (CounselRequest.status == RequestStatus.PENDING, CounselRequest.deleted_at.is_(None))
    return {
        "members": await _count(session, all_members),
        "confirmed": await _count(session, confirmed),
        "ever_in": await _count(session, select(User.id).where(*members, User.id.in_(ever_in))),
        "with_photo": await _count(session, with_photo),
        "verifications_pending": await _count(session, pending),
        "connections_waiting": await _count(session, waiting),
        "counsel_pages": await _count(session, select(CounselPage.id).where(*live_pages)),
        "counsel_claimed": await _count(session, select(CounselPage.id).where(*live_pages, CounselPage.claimed_by_user_id.is_not(None))),
        "counsel_claims_waiting": await _count(session, select(CounselRequest.id).where(*open_requests, CounselRequest.kind == RequestKind.CLAIM)),
        "counsel_removals_waiting": await _count(session, select(CounselRequest.id).where(*open_requests, CounselRequest.kind == RequestKind.REMOVAL)),
    }


def ops_status(now: datetime | None = None, backup_dir: Path | None = None) -> dict:
    """The newest nightly dump's age and the disk, read from the file system (the report runs on the server)."""
    now = now or datetime.now(UTC)
    folder = backup_dir or BACKUP_DIR
    newest: datetime | None = None
    try:
        for entry in folder.iterdir():
            if entry.is_file() and ".dump." in entry.name and not entry.name.endswith(".sha256"):
                stamp = datetime.fromtimestamp(entry.stat().st_mtime, UTC)
                newest = stamp if newest is None or stamp > newest else newest
    except OSError:
        pass
    try:
        usage = shutil.disk_usage(str(folder if folder.exists() else Path("/")))
        disk = {"free_gb": round(usage.free / 1e9, 1), "used_pct": round(100 * usage.used / usage.total)}
    except OSError:
        disk = {"free_gb": None, "used_pct": None}
    return {"backup_at": newest, "backup_stale": newest is None or now - newest > BACKUP_STALE, **disk}


async def compute(session: AsyncSession, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    this_week = await window(session, now - WEEK, now)
    last_week = await window(session, now - 2 * WEEK, now - WEEK)
    return {"as_of": now, "totals": await totals(session), "this_week": this_week, "last_week": last_week, "ops": ops_status(now)}


def _pct(part: int, whole: int) -> str:
    return f"{round(100 * part / whole)}%" if whole else "–"


def _row(label: str, this: int, last: int) -> str:
    arrow = "▲" if this > last else ("▼" if this < last else "=")
    return f"{label}: {this} ({arrow} was {last})"


def _ops_line(ops: dict) -> str:
    at = ops.get("backup_at")
    when = at.astimezone(UTC).strftime("%d/%m/%Y %H:%M UTC") if at else "no dump found"
    warn = " ⚠ STALE: check `journalctl -u backup-db`." if ops.get("backup_stale") else ""
    disk = (f"Disk {ops['used_pct']}% used, {ops['free_gb']} GB free" if ops.get("used_pct") is not None else "Disk: unknown")
    disk += " ⚠ FILLING UP." if (ops.get("used_pct") or 0) >= 85 else "."
    return f"Server: last database backup {when}.{warn} {disk}"


def render(stats: dict) -> ChannelMessage:
    from app.modules.notifications.announcements import _shell, base_url

    t, w, p = stats["totals"], stats["this_week"], stats["last_week"]
    as_of = stats["as_of"].astimezone(UTC).strftime("%d/%m/%Y")
    subject = f"VidhiSangh this week: {w['joined']} joined, {w['active']} active, {w['member_posts']} member posts"
    paragraphs = [
        f"Week to {as_of}, against the week before.",
        "Members: " + ", ".join([
            _row("joined", w["joined"], p["joined"]),
            _row("used the app", w["active"], p["active"]),
        ]) + f". Base: {t['members']} members, {t['confirmed']} with a confirmed email or mobile "
        f"({_pct(t['confirmed'], t['members'])}), {t['ever_in']} have ever been inside ({_pct(t['ever_in'], t['members'])}), "
        f"{t['with_photo']} with a photo.",
        "Network: " + ", ".join([
            _row("connection requests", w["connection_requests"], p["connection_requests"]),
            _row("accepted", w["connections_accepted"], p["connections_accepted"]),
        ]) + f". {t['connections_waiting']} requests still waiting; {t['verifications_pending']} bar verifications to review.",
        "Content: " + ", ".join([
            _row("member posts", w["member_posts"], p["member_posts"]),
            _row("comments", w["comments"], p["comments"]),
        ]) + ".",
        "Daily brief: " + ", ".join([
            _row("sent", w["brief_sent"], p["brief_sent"]),
            _row("opened", w["brief_opened"], p["brief_opened"]),
        ]) + f" ({_pct(w['brief_opened'], w['brief_sent'])} open rate).",
        "Invitations sent this week: " + ", ".join([
            _row("sent", w["invitations"], p["invitations"]),
            _row("opened", w["invitations_opened"], p["invitations_opened"]),
            _row("clicked", w["invitations_clicked"], p["invitations_clicked"]),
            _row("joined", w["invitations_joined"], p["invitations_joined"]),
        ]) + f". Finish-setting-up reminders sent: {w['verification_reminders']}.",
        f"Counsel pages: {t['counsel_pages']:,} live, {t['counsel_claimed']} claimed by members; "
        f"{t['counsel_claims_waiting']} claims and {t['counsel_removals_waiting']} removal requests waiting for you.",
        _ops_line(stats.get("ops") or {}),
    ]
    text, html = _shell(greeting="Good morning,", paragraphs=paragraphs,
                        buttons=[("Open Platform Admin", f"{base_url()}/platform-admin")],
                        closing="— the VidhiSangh engagement report (automatic, every Monday)",
                        footer="Numbers from the production database at send time.", title=subject)
    return ChannelMessage(to_email=settings.REGISTRATION_ALERT_EMAIL, to_name="VidhiSangh owner",
                          subject=subject[:120], body=text, html=html, link=f"{base_url()}/platform-admin")


async def send(session: AsyncSession, provider, now: datetime | None = None) -> dict:  # noqa: ANN001
    stats = await compute(session, now)
    message = render(stats)
    await provider.send(message)
    return {"sent_to": message.to_email, "subject": message.subject}
