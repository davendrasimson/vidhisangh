"""Audit log HTTP endpoints (read-only, RBAC-guarded)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.core.deps import CurrentUserDep, TenantSessionDep, require_permission
from app.core.exceptions import TenantError
from app.core.pagination import PageParams, page_params
from app.modules.audit.schemas import AuditEventRead, ChainStatus
from app.modules.audit.service import AuditService
from app.modules.identity.models import User

router = APIRouter(tags=["Audit"])

Pagination = Annotated[PageParams, Depends(page_params)]


def _svc(current: CurrentUserDep, session: TenantSessionDep) -> AuditService:
    if current.tenant_id is None:
        raise TenantError("No tenant is associated with this session.")
    return AuditService(session, current.tenant_id)


@router.get(
    "/admin/audit",
    response_model=list[AuditEventRead],
    summary="Audit log",
    dependencies=[require_permission("audit:read")],
)
async def list_audit(
    page: Pagination,
    current: CurrentUserDep,
    session: TenantSessionDep,
    action: Annotated[str | None, Query(description="Filter by action")] = None,
) -> list[AuditEventRead]:
    events = await _svc(current, session).list(action=action, limit=page.limit, offset=page.offset)
    rows = [AuditEventRead.model_validate(e) for e in events]
    # Many entries record who acted by id only (signatures, invitations): the log showed "system" for
    # them. The name is looked up for the answer; the stored entry, which is hash-chained, is not changed.
    unnamed = {r.actor_id for r in rows if r.actor_id and not r.actor_label}
    if unnamed:
        found = await session.execute(
            select(User.id, User.full_name).where(
                User.tenant_id == current.tenant_id, User.id.in_(unnamed)
            )
        )
        names = {user_id: full_name for user_id, full_name in found.all()}
        for r in rows:
            if r.actor_id and not r.actor_label:
                r.actor_label = names.get(r.actor_id) or "A former member of the firm"
    return rows


@router.get(
    "/admin/audit/verify",
    response_model=ChainStatus,
    summary="Verify the audit log's hash chain",
    dependencies=[require_permission("audit:read")],
)
async def verify_audit(current: CurrentUserDep, session: TenantSessionDep) -> ChainStatus:
    ok, bad = await _svc(current, session).verify()
    return ChainStatus(ok=ok, first_broken_id=bad)
