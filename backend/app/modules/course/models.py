"""New Criminal Laws in 30 Days: enrolments, answers, certificates and reminders (migration 0100).

Global tables (no tenant scoping): a member's course is personal, not firm data.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import AuditedBase


class CourseEnrolment(AuditedBase):
    """One member in one course. ``started_on`` (India date) unlocks day 1; one more day unlocks each
    day after. ``attempt`` goes up when a member who finished below the pass mark starts again, and
    answers are kept per attempt. The certificate is issued once, with the name on the account."""

    __tablename__ = "course_enrolments"
    __table_args__ = (UniqueConstraint("user_id", "course", name="uq_course_enrolment_user_course"),)

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    course: Mapped[str] = mapped_column(String(20), nullable=False)
    started_on: Mapped[date] = mapped_column(Date, nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # right first answers, of 3 per day
    certificate_code: Mapped[str | None] = mapped_column(String(20), nullable=True, unique=True)
    certificate_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    certificate_issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CourseAnswer(AuditedBase):
    """A member's one answer to one question of one day, in one attempt."""

    __tablename__ = "course_answers"
    __table_args__ = (UniqueConstraint("user_id", "course", "attempt", "day", "question", name="uq_course_answer"),)

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    course: Mapped[str] = mapped_column(String(20), nullable=False)
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    day: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[int] = mapped_column(Integer, nullable=False)
    chosen: Mapped[int] = mapped_column(Integer, nullable=False)
    correct: Mapped[bool] = mapped_column(Boolean, nullable=False)


class CourseReminderSend(AuditedBase):
    """The evening push for one member and day (claimed before sending, so a rerun never sends twice).
    ``status``: sending | sent | failed."""

    __tablename__ = "course_reminder_sends"
    __table_args__ = (UniqueConstraint("user_id", "for_date", name="uq_course_reminder_user_day"),)

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    for_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    day: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    detail: Mapped[str | None] = mapped_column(String(200), nullable=True)
