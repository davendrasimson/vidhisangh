"""Counsel pages API: a page's summary (public), search and claims (members), removal (public form),
the owner's approve/reject links, and the platform admin's list of requests."""

from __future__ import annotations

import hmac
import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict

from app.core.deps import AuthSessionDep, CurrentUserDep, TenantSessionDep, get_current_user_model
from app.core.exceptions import NotFoundError
from app.modules.counsel.models import RequestStatus
from app.modules.counsel.service import CounselService, action_token, summary
from app.modules.identity.models import User
from app.modules.support.service import require_platform_admin

router = APIRouter(prefix="/counsel", tags=["Counsel pages"])
NO_STORE = {"Cache-Control": "no-store"}


class PageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    court: str
    court_short: str
    court_slug: str
    slug: str
    appearances: int
    petitioner_appearances: int
    respondent_appearances: int
    first_date: date | None
    last_date: date | None
    path: str
    url: str
    claimed: bool
    visible: bool


class ClaimRead(BaseModel):
    status: str            # approved | pending
    page: PageRead


class MineRead(BaseModel):
    pages: list[PageRead]
    pending: list[PageRead]


class RequestRead(BaseModel):
    id: uuid.UUID
    kind: str
    status: str
    user_id: uuid.UUID | None
    contact: str | None
    note: str | None
    created_at: datetime
    page: PageRead


@router.get("/pages/{page_id}", response_model=PageRead, summary="A counsel page's summary (public; shown on sign-up when claiming)")
async def read_page(page_id: uuid.UUID, session: AuthSessionDep) -> PageRead:
    page = await CounselService(session).page(page_id)
    if page is None or not page.visible:
        raise HTTPException(status_code=404, detail="This page is not available.")
    return PageRead(**summary(page))


@router.get("/pages", response_model=list[PageRead], summary="Find counsel pages by name (members)")
async def search_pages(current: CurrentUserDep, session: AuthSessionDep, q: str = Query(..., min_length=3, max_length=80),
                       court: str | None = Query(None, max_length=60)) -> list[PageRead]:
    return [PageRead(**summary(p)) for p in await CounselService(session).search(q, court, limit=20)]


@router.get("/me", response_model=MineRead, summary="The member's claimed pages and claims waiting for review")
async def my_pages(current: CurrentUserDep, session: AuthSessionDep) -> MineRead:
    svc = CounselService(session)
    return MineRead(pages=[PageRead(**summary(p)) for p in await svc.claimed_by(current.id)],
                    pending=[PageRead(**summary(p)) for _, p in await svc.pending_for(current.id)])


@router.post("/pages/{page_id}/claim", response_model=ClaimRead, summary="Claim a page: this is me")
async def claim_page(page_id: uuid.UUID, session: TenantSessionDep,
                     user: Annotated[User, Depends(get_current_user_model)]) -> ClaimRead:
    svc = CounselService(session)
    page = await svc.page(page_id)
    if page is None or not page.visible:
        raise NotFoundError("This page is not available.")
    req = await svc.claim(page, user)
    return ClaimRead(status="approved" if req.status == RequestStatus.APPROVED else "pending", page=PageRead(**summary(page)))


@router.post("/pages/{page_id}/remove", summary="Ask for a page to be taken down (the form on the page; no sign-in)")
async def remove_page(page_id: uuid.UUID, session: AuthSessionDep, contact: Annotated[str, Form(max_length=320)],
                      note: Annotated[str | None, Form(max_length=500)] = None,
                      website: Annotated[str | None, Form(max_length=200)] = None) -> Response:
    """Hides the page at once and records the request for the owner. `website` is a honeypot: bots fill it,
    people never see it; a filled one is answered like success and ignored."""
    done = {"Location": "/advocates/removed/", **NO_STORE}
    if website:
        return Response(status_code=status.HTTP_303_SEE_OTHER, headers=done)
    svc = CounselService(session)
    page = await svc.page(page_id)
    if page is None:
        raise NotFoundError("This page is not available.")
    await svc.request_removal(page, contact, note)
    return Response(status_code=status.HTTP_303_SEE_OTHER, headers=done)


@router.get("/requests/{request_id}/{action}", response_class=HTMLResponse, include_in_schema=False)
async def decide_by_link(request_id: uuid.UUID, action: str, session: AuthSessionDep, t: str = Query(..., max_length=64)) -> Response:
    """The approve/reject links in the owner's alert email (signed with the request id and the action)."""
    if action not in ("approve", "reject") or not hmac.compare_digest(t, action_token(request_id, action)):
        raise HTTPException(status_code=404)
    svc = CounselService(session)
    req = await svc.request(request_id)
    if req is None:
        raise HTTPException(status_code=404)
    req = await svc.decide(req, approve=action == "approve", admin_id=None)
    page = await svc.page(req.page_id)
    text = (f"<!doctype html><meta charset='utf-8'><meta name='robots' content='noindex'><title>VidhiSangh</title>"
            f"<p style='font:16px system-ui;padding:2rem'>Request <b>{req.status}</b> ({req.kind}) for {page.name if page else 'the page'}. "
            f"<a href='{page.path if page else '/advocates/'}'>Open the page</a>.</p>")
    return HTMLResponse(text, headers=NO_STORE)


@router.get("/admin/requests", response_model=list[RequestRead], summary="Claims and removal requests waiting (platform admin)")
async def pending_requests(current: CurrentUserDep, session: AuthSessionDep) -> list[RequestRead]:
    require_platform_admin(current.is_superuser)
    rows = await CounselService(session).pending()
    return [RequestRead(id=r.id, kind=r.kind, status=r.status, user_id=r.user_id, contact=r.contact, note=r.note,
                        created_at=r.created_at, page=PageRead(**summary(p))) for r, p in rows]


@router.post("/admin/requests/{request_id}/{action}", response_model=RequestRead, summary="Approve or reject a request (platform admin)")
async def decide_request(request_id: uuid.UUID, action: str, current: CurrentUserDep, session: AuthSessionDep) -> RequestRead:
    require_platform_admin(current.is_superuser)
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=404)
    svc = CounselService(session)
    req = await svc.request(request_id)
    if req is None:
        raise NotFoundError("Request not found.")
    req = await svc.decide(req, approve=action == "approve", admin_id=current.id)
    page = await svc.page(req.page_id)
    return RequestRead(id=req.id, kind=req.kind, status=req.status, user_id=req.user_id, contact=req.contact, note=req.note,
                       created_at=req.created_at, page=PageRead(**summary(page)))
