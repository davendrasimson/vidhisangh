"""Counsel pages (global tables, no RLS: built from the shared judgment corpus, read by everyone)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import JSON, Date, DateTime, Index, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import AuditedBase


class PageStatus(StrEnum):
    LISTED = "listed"
    HIDDEN = "hidden"   # taken down at the advocate's request (or by the platform admin)


class RequestKind(StrEnum):
    CLAIM = "claim"
    REMOVAL = "removal"


class RequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class CounselPage(AuditedBase):
    """One advocate name in one court: how often it appears as counsel in the court's orders, and who claimed it."""

    __tablename__ = "counsel_pages"
    __table_args__ = (
        UniqueConstraint("court_slug", "name_key", name="uq_counsel_pages_court_name"),
        Index("ix_counsel_pages_court_slug_slug", "court_slug", "slug", unique=True),
        Index("ix_counsel_pages_court_appearances", "court_slug", "appearances"),
    )

    court: Mapped[str] = mapped_column(String(200), nullable=False)        # judgments.court
    court_slug: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)         # the commonest recorded spelling, tidied
    name_key: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(140), nullable=False)
    spellings: Mapped[list] = mapped_column(JSON, nullable=False, default=list)  # every recorded spelling, commonest first
    appearances: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    petitioner_appearances: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    respondent_appearances: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recent_appearances: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # since RECENT_FROM
    first_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[PageStatus] = mapped_column(String(20), nullable=False, default=PageStatus.LISTED, index=True)
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hidden_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    claimed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The last index run that saw this name; a page the corpus no longer supports keeps its row with appearances 0.
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def path(self) -> str:
        return f"/advocates/{self.court_slug}/{self.slug}/"

    @property
    def visible(self) -> bool:
        return self.status == PageStatus.LISTED and self.appearances > 0 and self.deleted_at is None


class CounselRequest(AuditedBase):
    """A claim ("this is me") or a removal request for a page, and what became of it."""

    __tablename__ = "counsel_requests"

    page_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    kind: Mapped[RequestKind] = mapped_column(String(10), nullable=False)
    status: Mapped[RequestStatus] = mapped_column(String(10), nullable=False, default=RequestStatus.PENDING, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)  # claims
    contact: Mapped[str | None] = mapped_column(String(320), nullable=True)   # removal: the email or mobile typed
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
