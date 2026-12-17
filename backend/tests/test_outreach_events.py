"""Brevo statistics pull: events are mapped and recorded like webhook posts, idempotently."""

from datetime import UTC, datetime

from sqlalchemy import select

from app.modules.outreach import provider_events, service
from app.modules.outreach.models import OutreachContact, OutreachStatus


async def test_pull_records_delivery_bounce_and_complaint_from_the_api(session_factory):
    sent = datetime(2026, 12, 16, 6, 0, tzinfo=UTC)
    async with session_factory() as s:
        for who in ("asha", "bharat", "chitra", "dev"):
            s.add(OutreachContact(email=f"{who}@alld.example.net", name=who.title(), source="test list",
                                  status=OutreachStatus.SENT, token=f"tok-{who}", sent_at=sent))
        await s.commit()

    calls: list[tuple[str, int]] = []
    pages = {
        ("delivered", 0): [{"event": "delivered", "email": "asha@alld.example.net", "date": "2026-12-16T11:40:00.000+05:30", "tag": "invitation"},
                           {"event": "delivered", "email": "bharat@alld.example.net", "date": "2026-12-16T11:41:00.000+05:30", "tag": "invitation"},
                           {"event": "delivered", "email": "stranger@elsewhere.example.net", "date": "2026-12-16T11:42:00.000+05:30", "tag": "invitation"},
                           {"event": "delivered", "email": "dev@alld.example.net", "date": "2026-12-16T11:43:00.000+05:30", "tag": "signup"}],
        ("hardBounces", 0): [{"event": "hardBounce", "email": "chitra@alld.example.net", "reason": "550 no such user", "date": "2026-12-16T11:45:00.000+05:30", "tag": "invitation"}],
        ("spam", 0): [{"event": "spam", "email": "bharat@alld.example.net", "date": "2026-12-17T08:00:00.000+05:30", "tag": "invitation"}],
        ("opened", 0): [{"event": "opened", "email": "asha@alld.example.net", "date": "2026-12-16T12:00:00.000+05:30", "tag": "invitation"}],
    }

    async def fetch(key, event, days, offset):
        assert key == "k3y" and days == 2
        calls.append((event, offset))
        return pages.get((event, offset), [])

    async with session_factory() as s:
        report = await provider_events.pull(s, "k3y", days=2, fetch=fetch)
        await s.commit()
    assert report["fetched"] == 7
    assert report["delivered"] == 2 and report["bounced"] == 1 and report["complained"] == 1 and report["opened"] == 1
    assert report["unknown"] == 1  # the stranger
    # Every type was asked for once; a short page ends the paging.
    assert sorted(e for e, _ in calls) == sorted(provider_events.EVENT_TYPES) and all(o == 0 for _, o in calls)

    async with session_factory() as s:
        asha = await s.scalar(select(OutreachContact).where(OutreachContact.email == "asha@alld.example.net"))
        bharat = await s.scalar(select(OutreachContact).where(OutreachContact.email == "bharat@alld.example.net"))
        chitra = await s.scalar(select(OutreachContact).where(OutreachContact.email == "chitra@alld.example.net"))
        dev = await s.scalar(select(OutreachContact).where(OutreachContact.email == "dev@alld.example.net"))
        assert asha.delivered_at.replace(tzinfo=UTC) == datetime(2026, 12, 16, 6, 10, tzinfo=UTC)  # the event's own time
        assert asha.opened_at is not None and asha.status == OutreachStatus.SENT
        assert chitra.status == OutreachStatus.BOUNCED and "550" in chitra.last_error
        assert bharat.status == OutreachStatus.UNSUBSCRIBED and bharat.complained_at is not None
        assert dev.delivered_at is None  # another tag (sign-up mail) is not ours
        assert await service._suppressed(s, "chitra@alld.example.net") and await service._suppressed(s, "bharat@alld.example.net")

    # Running again changes nothing (idempotent).
    async with session_factory() as s:
        again = await provider_events.pull(s, "k3y", days=2, fetch=fetch)
        await s.commit()
        asha2 = await s.scalar(select(OutreachContact).where(OutreachContact.email == "asha@alld.example.net"))
        assert asha2.delivered_at == asha.delivered_at and again["fetched"] == 7


async def test_pull_pages_until_a_short_page(session_factory, monkeypatch):
    monkeypatch.setattr(provider_events, "PAUSE", 0)
    seen = []

    async def fetch(key, event, days, offset):
        seen.append((event, offset))
        if event == "delivered" and offset < 200:
            return [{"event": "delivered", "email": f"n{offset + i}@x.example.net"} for i in range(provider_events.PAGE)]
        return []

    async with session_factory() as s:
        report = await provider_events.pull(s, "k", fetch=fetch)
    assert [o for e, o in seen if e == "delivered"] == [0, 100, 200]
    assert report["fetched"] == 200 and report["unknown"] == 200
