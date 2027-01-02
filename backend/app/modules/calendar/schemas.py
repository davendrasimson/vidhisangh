"""Pydantic schemas for the calendar module."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.calendar.models import EventType


def instant(value: datetime) -> datetime:
    """A moment that can be compared: SQLite hands a stored time back without its zone (UTC)."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def ends_before_it_starts(start_at: datetime, end_at: datetime | None) -> bool:
    return end_at is not None and instant(end_at) < instant(start_at)


END_BEFORE_START = "An event cannot end before it starts."


class _EventText(BaseModel):
    """Spaces trimmed; a title of spaces alone is no title; a blank note or place is none."""

    @field_validator("title", mode="before", check_fields=False)
    @classmethod
    def _title(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("description", "location", mode="before", check_fields=False)
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class EventCreate(_EventText):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    event_type: EventType = EventType.MEETING
    start_at: datetime
    end_at: datetime | None = None
    all_day: bool = False
    location: str | None = Field(default=None, max_length=300)
    matter_id: uuid.UUID | None = None
    assigned_to: uuid.UUID | None = None

    @model_validator(mode="after")
    def _order(self) -> EventCreate:
        if ends_before_it_starts(self.start_at, self.end_at):
            raise ValueError(END_BEFORE_START)
        return self


class EventUpdate(_EventText):
    """Only what is sent is changed. The end, the note, the place and the matter can be sent as
    ``null`` to clear them; a title, a type, a start and all-day cannot be empty."""

    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=5000)
    event_type: EventType | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    all_day: bool | None = None
    location: str | None = Field(default=None, max_length=300)
    matter_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _kept(self) -> EventUpdate:
        for name in ("title", "event_type", "start_at", "all_day"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be empty.")
        return self


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    description: str | None
    event_type: EventType
    start_at: datetime
    end_at: datetime | None
    all_day: bool
    location: str | None
    matter_id: uuid.UUID | None
    assigned_to: uuid.UUID | None
    created_at: datetime


class AgendaItem(BaseModel):
    """A unified calendar entry: a standalone event, a hearing, or a deadline."""

    kind: str  # event | hearing | deadline | limitation
    id: uuid.UUID
    title: str
    description: str | None = None  # events only: the note, so the screen can show and edit it
    start_at: datetime
    end_at: datetime | None = None
    all_day: bool = False
    event_type: str | None = None
    status: str | None = None
    location: str | None = None
    matter_id: uuid.UUID | None = None
    matter_number: str | None = None
    # Hearings: court, courtroom and cause-list item (home screen, diary).
    court: str | None = None
    court_room: str | None = None
    item_number: str | None = None
