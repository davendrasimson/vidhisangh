"""Counsel pages: lookups, the matters behind a page, claims, removals and the owner's decisions."""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import func, literal, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelMessage, get_channels
from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.modules.counsel.models import CounselPage, CounselRequest, PageStatus, RequestKind, RequestStatus
from app.modules.counsel.names import court_short, name_key, names_compatible
from app.modules.identity.models import User
from app.modules.notifications.models import NotificationChannel
from app.modules.outreach.models import OutreachContact
from app.modules.research.models import Judgment

log = structlog.get_logger(__name__)

MATTERS = 50
# Very common names: list only the last two years' orders (the trigram scan over 50,000 candidate rows took 6 s).
BIG_PAGE = 2000
BIG_PAGE_WINDOW = timedelta(days=730)


def _like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def page_url(page: CounselPage) -> str:
    return f"{settings.PUBLIC_APP_URL.rstrip('/')}{page.path}"


def summary(page: CounselPage) -> dict:
    """What the API and the sign-up page show about a page."""
    return {
        "id": page.id, "name": page.name, "court": page.court, "court_short": court_short(page.court),
        "court_slug": page.court_slug, "slug": page.slug, "appearances": page.appearances,
        "petitioner_appearances": page.petitioner_appearances, "respondent_appearances": page.respondent_appearances,
        "first_date": page.first_date, "last_date": page.last_date, "path": page.path, "url": page_url(page),
        "claimed": page.claimed_by_user_id is not None, "visible": page.visible,
    }


def action_token(request_id: uuid.UUID, action: str) -> str:
    """Signs the approve/reject links in the owner's alert email."""
    return hmac.new(settings.SECRET_KEY.encode(), f"counsel:{request_id}:{action}".encode(), hashlib.sha256).hexdigest()[:40]


class CounselService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Lookups ────────────────────────────────────────────────────
    async def page(self, page_id: uuid.UUID) -> CounselPage | None:
        return await self.session.scalar(select(CounselPage).where(CounselPage.id == page_id, CounselPage.deleted_at.is_(None)))

    async def page_by_path(self, court_slug: str, slug: str) -> CounselPage | None:
        return await self.session.scalar(select(CounselPage).where(
            CounselPage.court_slug == court_slug, CounselPage.slug == slug, CounselPage.deleted_at.is_(None)))

    async def claimed_by(self, user_id: uuid.UUID) -> list[CounselPage]:
        return list((await self.session.scalars(
            select(CounselPage).where(CounselPage.claimed_by_user_id == user_id, CounselPage.deleted_at.is_(None))
            .order_by(CounselPage.appearances.desc()))).all())

    async def pending_for(self, user_id: uuid.UUID) -> list[tuple[CounselRequest, CounselPage]]:
        rows = await self.session.execute(
            select(CounselRequest, CounselPage).join(CounselPage, CounselPage.id == CounselRequest.page_id)
            .where(CounselRequest.user_id == user_id, CounselRequest.kind == RequestKind.CLAIM,
                   CounselRequest.status == RequestStatus.PENDING, CounselRequest.deleted_at.is_(None)))
        return [(r, p) for r, p in rows.all()]

    async def search(self, q: str, court_slug: str | None = None, limit: int = 20) -> list[CounselPage]:
        """Pages whose name contains the words typed (any order), listed ones only."""
        key = name_key(q) or " ".join(t for t in q.lower().split() if t)
        tokens = [t for t in key.split() if len(t) > 1][:5]
        if not tokens:
            return []
        conds = [CounselPage.status == PageStatus.LISTED, CounselPage.appearances > 0, CounselPage.deleted_at.is_(None)]
        if court_slug:
            conds.append(CounselPage.court_slug == court_slug)
        for t in tokens:
            conds.append(CounselPage.name_key.ilike(f"%{_like(t)}%", escape="\\"))
        exact = CounselPage.name_key == key
        return list((await self.session.scalars(
            select(CounselPage).where(*conds).order_by(exact.desc(), CounselPage.appearances.desc()).limit(limit))).all())

    async def matters(self, page: CounselPage, limit: int = MATTERS) -> list[Judgment]:
        """The latest orders and judgments in which one of the page's spellings appears, exactly, on the record."""
        spellings = [s for s in (page.spellings or [page.name]) if s][:8]
        if not spellings:
            return []
        wrapped = literal(" | ").concat(Judgment.advocate_text).concat(" | ")
        candidate = or_(*[Judgment.advocate_text.ilike(f"%{_like(s)}%", escape="\\") for s in spellings])
        exact = or_(*[wrapped.ilike(f"% | {_like(s)} | %", escape="\\") for s in spellings])
        conds = [Judgment.court == page.court, Judgment.deleted_at.is_(None), Judgment.advocate_text.is_not(None), candidate, exact]
        if page.appearances >= BIG_PAGE and page.last_date:
            conds.append(Judgment.judgment_date >= page.last_date - BIG_PAGE_WINDOW)
        rows = await self.session.scalars(
            select(Judgment).where(*conds).order_by(Judgment.judgment_date.desc().nulls_last(), Judgment.id).limit(limit))
        return list(rows.all())

    async def court_counts(self) -> list[tuple[str, str, int, int]]:
        """(court, court_slug, pages, appearances) for every court with listed pages."""
        rows = await self.session.execute(
            select(CounselPage.court, CounselPage.court_slug, func.count(), func.sum(CounselPage.appearances))
            .where(CounselPage.status == PageStatus.LISTED, CounselPage.appearances > 0, CounselPage.deleted_at.is_(None))
            .group_by(CounselPage.court, CounselPage.court_slug).order_by(func.count().desc()))
        return [(c, s, int(n), int(a or 0)) for c, s, n, a in rows.all()]

    # ── Claims ─────────────────────────────────────────────────────
    async def claim(self, page: CounselPage, user: User, *, via_invite: bool = False) -> CounselRequest:
        """"This is me." Approved at once when the member's name matches the recorded one (or the claim came
        through the invitation whose roll name matched); otherwise it waits for the owner."""
        if not page.visible:
            raise NotFoundError("This page is not available.")
        if page.claimed_by_user_id is not None and page.claimed_by_user_id != user.id:
            raise ConflictError("This page has already been claimed by another member. If it is yours, write to grievance@vidhisangh.com.")
        existing = await self.session.scalar(select(CounselRequest).where(
            CounselRequest.page_id == page.id, CounselRequest.user_id == user.id, CounselRequest.kind == RequestKind.CLAIM,
            CounselRequest.deleted_at.is_(None)).order_by(CounselRequest.created_at.desc()).limit(1))
        if page.claimed_by_user_id == user.id:
            return existing or await self._approved_claim(page, user)
        if existing is not None and existing.status == RequestStatus.PENDING:
            return existing
        if via_invite or names_compatible(name_key(user.full_name), page.name_key):
            return await self._approved_claim(page, user)
        req = CounselRequest(page_id=page.id, kind=RequestKind.CLAIM, status=RequestStatus.PENDING, user_id=user.id,
                             note=f"Registered name: {user.full_name}"[:500])
        self.session.add(req)
        await self.session.flush()
        await self._alert(
            subject=f"Counsel page claim to review: {page.name}, {court_short(page.court)}",
            lines=[f"{user.full_name} ({user.email or user.phone or 'no contact'}) claims the page of {page.name} "
                   f"({page.appearances} appearances, {court_short(page.court)}). The names do not match, so it waits for you.",
                   f"Page: {page_url(page)}"],
            request=req)
        log.info("counsel_claim_pending", page_id=str(page.id), user_id=str(user.id))
        return req

    async def _approved_claim(self, page: CounselPage, user: User) -> CounselRequest:
        now = datetime.now(UTC)
        page.claimed_by_user_id, page.claimed_at = user.id, now
        req = CounselRequest(page_id=page.id, kind=RequestKind.CLAIM, status=RequestStatus.APPROVED, user_id=user.id,
                             decided_at=now, note=f"Registered name: {user.full_name}"[:500])
        self.session.add(req)
        await self._add_court_to_profile(user, page)
        await self.session.flush()
        log.info("counsel_claim_approved", page_id=str(page.id), user_id=str(user.id))
        return req

    async def _add_court_to_profile(self, user: User, page: CounselPage) -> None:
        """The court is now a fact about the member: put it on the profile's courts list (if missing)."""
        from app.modules.profile.models import ProfessionalProfile

        profile = await self.session.scalar(select(ProfessionalProfile).where(
            ProfessionalProfile.user_id == user.id, ProfessionalProfile.deleted_at.is_(None)))
        if profile is None:
            return
        court = court_short(page.court)
        courts = [c for c in (profile.courts or []) if isinstance(c, str)]
        if not any(c.lower() == court.lower() for c in courts):
            profile.courts = [*courts, court]

    # ── Removal ────────────────────────────────────────────────────
    async def request_removal(self, page: CounselPage, contact: str, note: str | None) -> CounselRequest:
        """Takes the page down at once; the owner is told and can restore it if the request was not genuine."""
        contact = (contact or "").strip()
        if len(contact) < 5:
            raise ValidationError("Please give an email address or mobile number so we can confirm the request.")
        now = datetime.now(UTC)
        if page.status != PageStatus.HIDDEN:
            page.status, page.hidden_at, page.hidden_reason = PageStatus.HIDDEN, now, "Removal requested from the page"
        req = CounselRequest(page_id=page.id, kind=RequestKind.REMOVAL, status=RequestStatus.PENDING,
                             contact=contact[:320], note=(note or "").strip()[:500] or None)
        self.session.add(req)
        # No invitation may name a page that is being taken down.
        await self.session.execute(update(OutreachContact).where(OutreachContact.counsel_page_id == page.id).values(counsel_page_id=None))
        await self.session.flush()
        await self._alert(
            subject=f"Counsel page removed on request: {page.name}, {court_short(page.court)}",
            lines=[f"A visitor asked for the page of {page.name} ({page.appearances} appearances, {court_short(page.court)}) "
                   f"to be removed. It is hidden now. Contact given: {contact}. Reason: {note or 'none given'}.",
                   "Approve keeps it hidden; reject puts it back."],
            request=req)
        log.info("counsel_page_hidden", page_id=str(page.id))
        return req

    # ── The owner's decisions ──────────────────────────────────────
    async def request(self, request_id: uuid.UUID) -> CounselRequest | None:
        return await self.session.scalar(select(CounselRequest).where(CounselRequest.id == request_id, CounselRequest.deleted_at.is_(None)))

    async def decide(self, req: CounselRequest, *, approve: bool, admin_id: uuid.UUID | None) -> CounselRequest:
        page = await self.page(req.page_id)
        if page is None:
            raise NotFoundError("Page not found.")
        if req.status != RequestStatus.PENDING:
            return req
        now = datetime.now(UTC)
        if req.kind == RequestKind.CLAIM:
            if approve:
                if page.claimed_by_user_id not in (None, req.user_id):
                    raise ConflictError("The page has been claimed by another member in the meantime.")
                page.claimed_by_user_id, page.claimed_at = req.user_id, now
                user = await self.session.get(User, req.user_id) if req.user_id else None
                if user is not None:
                    await self._add_court_to_profile(user, page)
        elif not approve:  # a removal request rejected: the page comes back
            page.status, page.hidden_at, page.hidden_reason = PageStatus.LISTED, None, None
        req.status = RequestStatus.APPROVED if approve else RequestStatus.REJECTED
        req.decided_at, req.decided_by = now, admin_id
        await self.session.flush()
        log.info("counsel_request_decided", request_id=str(req.id), kind=req.kind, approved=approve)
        return req

    async def pending(self, limit: int = 100) -> list[tuple[CounselRequest, CounselPage]]:
        rows = await self.session.execute(
            select(CounselRequest, CounselPage).join(CounselPage, CounselPage.id == CounselRequest.page_id)
            .where(CounselRequest.status == RequestStatus.PENDING, CounselRequest.deleted_at.is_(None))
            .order_by(CounselRequest.created_at.desc()).limit(limit))
        return [(r, p) for r, p in rows.all()]

    # ── Owner alert (best effort) ──────────────────────────────────
    async def _alert(self, *, subject: str, lines: list[str], request: CounselRequest) -> None:
        if not settings.REGISTRATION_ALERT_EMAIL:
            return
        base = settings.PUBLIC_APP_URL.rstrip("/")
        links = "\n".join(
            f"{label}: {base}/api/v1/counsel/requests/{request.id}/{action}?t={action_token(request.id, action)}"
            for label, action in (("Approve", "approve"), ("Reject", "reject")))
        message = ChannelMessage(to_email=settings.REGISTRATION_ALERT_EMAIL, to_name="VidhiSangh owner", subject=subject[:120],
                                 body="\n\n".join([*lines, links]), link=f"{base}/platform-admin")
        try:
            provider = get_channels().provider_for(NotificationChannel.EMAIL)
            if provider is None or not provider.configured:
                return
            await provider.send(message)
        except Exception as exc:  # the request is recorded; the mail is a convenience
            log.warning("counsel_alert_failed", error=type(exc).__name__)
