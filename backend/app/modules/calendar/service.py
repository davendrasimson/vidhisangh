"""Calendar service — events plus a unified agenda over events/hearings/deadlines."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.modules.calendar.models import CalendarEvent
from app.modules.calendar.repository import CalendarRepository
from app.modules.calendar.schemas import (
    END_BEFORE_START,
    AgendaItem,
    EventCreate,
    EventUpdate,
    ends_before_it_starts,
)
from app.modules.tenancy.lookup import require_tenant_matter, require_tenant_user


def _sort_key(item: AgendaItem) -> datetime:
    # Compare naive vs aware datetimes uniformly (SQLite returns naive, PG aware).
    return item.start_at.replace(tzinfo=None)


_IST = ZoneInfo("Asia/Kolkata")


def _days(start: datetime, end: datetime) -> tuple[date, date]:
    """The first and last calendar day of a window, for what is kept as a plain date (a task's due
    date, a limitation date).

    The screens send the window as instants: "today" from a phone in India starts at 18:30 UTC the day
    before, so reading the date off the instant put yesterday's deadlines under today, and the day the
    window ends on was counted as well. The day is read in Indian time, and the end is not included.
    """
    if start.tzinfo is not None:
        start = start.astimezone(_IST)
    if end.tzinfo is not None:
        end = end.astimezone(_IST)
    last = (end - timedelta(microseconds=1)).date()
    return start.date(), max(last, start.date())


class CalendarService:
    def __init__(self, session: AsyncSession, user_id: uuid.UUID, tenant_id: uuid.UUID) -> None:
        self.session = session
        self.user_id = user_id
        self.tenant_id = tenant_id
        self.repo = CalendarRepository(session)

    # ── Events ──────────────────────────────────────────────────────
    async def _validate_refs(self, matter_id: uuid.UUID | None, assigned_to: uuid.UUID | None) -> None:
        """Referenced matter / person must belong to this tenant (audit A-32)."""
        if matter_id is not None:
            await require_tenant_matter(self.session, self.tenant_id, matter_id)
        if assigned_to is not None:
            await require_tenant_user(self.session, self.tenant_id, assigned_to)

    async def create_event(self, data: EventCreate) -> CalendarEvent:
        await self._validate_refs(data.matter_id, data.assigned_to)
        event = CalendarEvent(
            tenant_id=self.tenant_id,
            title=data.title,
            description=data.description,
            event_type=data.event_type,
            start_at=data.start_at,
            end_at=data.end_at,
            all_day=data.all_day,
            location=data.location,
            matter_id=data.matter_id,
            assigned_to=data.assigned_to,
            created_by=self.user_id,
        )
        self.repo.add(event)
        await self.session.flush()
        return event

    async def list_events(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        return await self.repo.events_in_range(self.tenant_id, start, end)

    async def update_event(self, event_id: uuid.UUID, data: EventUpdate) -> CalendarEvent:
        event = await self.repo.get_event(self.tenant_id, event_id)
        if event is None:
            raise NotFoundError("Event not found.")
        # Only what was sent: a field sent as null is cleared (the end, the note, the place,
        # the matter), a field left out stays as it is.
        values = data.model_dump(exclude_unset=True)
        await self._validate_refs(values.get("matter_id"), values.get("assigned_to"))
        # Moved or shortened: the end is checked against the start the event will have.
        if ends_before_it_starts(
            values.get("start_at", event.start_at), values.get("end_at", event.end_at)
        ):
            raise ValidationError(END_BEFORE_START)
        for field, value in values.items():
            setattr(event, field, value)
        await self.session.flush()
        await self.session.refresh(event)
        return event

    async def delete_event(self, event_id: uuid.UUID) -> None:
        event = await self.repo.get_event(self.tenant_id, event_id)
        if event is None:
            raise NotFoundError("Event not found.")
        event.deleted_at = datetime.now(UTC)

    # ── Agenda ──────────────────────────────────────────────────────
    async def agenda(self, start: datetime, end: datetime) -> list[AgendaItem]:
        items: list[AgendaItem] = []

        events = await self.repo.events_in_range(self.tenant_id, start, end)
        # The matter an event belongs to, by number, so the diary can link to it. A matter that was
        # deleted since is not named (the link would lead nowhere).
        numbers = await self.repo.matter_numbers(
            self.tenant_id, {e.matter_id for e in events if e.matter_id is not None}
        )
        for event in events:
            number = numbers.get(event.matter_id) if event.matter_id is not None else None
            items.append(
                AgendaItem(
                    kind="event",
                    id=event.id,
                    title=event.title,
                    description=event.description,
                    start_at=event.start_at,
                    end_at=event.end_at,
                    all_day=event.all_day,
                    event_type=str(event.event_type),
                    location=event.location,
                    matter_id=event.matter_id if number is not None else None,
                    matter_number=number,
                )
            )

        for hearing, matter_number, matter_title in await self.repo.hearings_in_range(
            self.tenant_id, start, end
        ):
            items.append(
                AgendaItem(
                    kind="hearing",
                    id=hearing.id,
                    title=f"{matter_title} — {hearing.purpose or 'Hearing'}",
                    start_at=hearing.scheduled_on,
                    event_type="court",
                    status=str(hearing.status),
                    location=hearing.court,
                    matter_id=hearing.matter_id,
                    matter_number=matter_number,
                    court=hearing.court,
                    court_room=hearing.court_room,
                    item_number=hearing.item_number,
                )
            )

        for task, matter_number in await self.repo.tasks_due_in_range(
            self.tenant_id, *_days(start, end)
        ):
            assert task.due_on is not None  # filtered in the query
            items.append(
                AgendaItem(
                    kind="deadline",
                    id=task.id,
                    title=task.title,
                    start_at=datetime.combine(task.due_on, time.min),
                    all_day=True,
                    event_type="deadline",
                    status="open",
                    matter_id=task.matter_id,
                    matter_number=matter_number,
                )
            )

        for matter in await self.repo.limitations_in_range(
            self.tenant_id, *_days(start, end)
        ):
            assert matter.limitation_date is not None  # filtered in the query
            items.append(
                AgendaItem(
                    kind="limitation",
                    id=matter.id,
                    title=f"Limitation: {matter.title}",
                    start_at=datetime.combine(matter.limitation_date, time.min),
                    all_day=True,
                    event_type="limitation",
                    status=str(matter.status),
                    matter_id=matter.id,
                    matter_number=matter.matter_number,
                )
            )

        items.sort(key=_sort_key)
        return items
