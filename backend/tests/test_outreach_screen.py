"""Bounce safeguards for invitation emails (20 Dec 2026): screen addresses, hold lists that bounce, cap the
daily number while recent bounces are high."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.modules.outreach import screen, service
from app.modules.outreach.models import OutreachContact, OutreachSettings, OutreachStatus
from tests.test_outreach import Recorder

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("email,held", [
    ("adv.sharma@gmail.com", None),
    ("x@nls.ac.in", None),
    ("someone@mail.com", None),          # a real provider one letter from gmail.com
    ("someone@outlook.com", None),
    ("old@yahoo.com", "old Yahoo"),
    ("old@yahoo.co.in", "old Yahoo"),
    ("old@rediffmail.com", "old Rediffmail"),
    ("old@ymail.com", "old Ymail"),
    ("typo@gamil.com", "misspelt"),
    ("typo@gmail.co", "misspelt"),
    ("typo@gmail.comm", "misspelt"),
    ("typo@rediffmial.com", "misspelt"),
    ("bad..dots@gmail.com", "malformed"),
    ("no-domain@", "malformed"),
    ("space in@gmail.com", "malformed"),
])
def test_screen_reason(email: str, held: str | None) -> None:
    reason = screen.screen_reason(email)
    assert (reason is None) if held is None else (reason is not None and held in reason)


def test_breaker_and_guard_thresholds() -> None:
    assert not screen.source_breaker(49, 30)           # too few sends to judge
    assert not screen.source_breaker(100, 12)          # 12% is the limit
    assert screen.source_breaker(100, 13)
    assert screen.guarded_budget(500, 1000, 120) == (300, True)  # over 5%: at most 300 (owner's pace, 23 Dec 2026)
    assert screen.guarded_budget(299, 1000, 120) == (299, True)  # … which a lower number already respects
    assert screen.guarded_budget(300, 1000, 121) == (100, True)  # over 12%: back to 100
    assert screen.guarded_budget(80, 1000, 121) == (80, True)    # never raises a lower number
    assert screen.guarded_budget(299, 1000, 40) == (299, False)
    assert screen.guarded_budget(299, 10, 9) == (299, False)  # too few sends to judge


async def _settings(s, daily: int = 50) -> None:
    row = await s.scalar(select(OutreachSettings).limit(1))
    if row is None:
        s.add(OutreachSettings(paused=False, daily_limit=daily))
    else:
        row.paused, row.daily_limit, row.focus = False, daily, None


def _contact(email: str, source: str, *, status=OutreachStatus.QUEUED, sent_at=None, minutes=0) -> OutreachContact:
    return OutreachContact(email=email, name="Adv. X", source=source, status=status, sent_at=sent_at,
                           token=uuid.uuid4().hex, created_at=datetime.now(UTC) + timedelta(minutes=minutes))


async def test_send_batch_holds_screened_addresses_and_lists_that_bounce(session_factory) -> None:
    long_ago = datetime.now(UTC) - timedelta(days=30)   # outside the guard's week
    async with session_factory() as s:
        await _settings(s)
        # A list that has bounced 30 of 60 sends to screened addresses, and a healthy one.
        for i in range(60):
            s.add(_contact(f"bad{i}@lists.in", "the bad list", sent_at=long_ago,
                           status=OutreachStatus.BOUNCED if i < 30 else OutreachStatus.SENT, minutes=-100))
        # Old Yahoo bounces do not count against a list: what is judged is what would still be sent.
        for i in range(60):
            s.add(_contact(f"y{i}@yahoo.com", "the good list", sent_at=long_ago, status=OutreachStatus.BOUNCED, minutes=-100))
        s.add(_contact("queued@lists.in", "the bad list", minutes=1))
        s.add(_contact("typo@gamil.com", "the good list", minutes=2))
        s.add(_contact("old@rediffmail.com", "the good list", minutes=3))
        s.add(_contact("fine@chambers.in", "the good list", minutes=4))
        await s.commit()

    recorder = Recorder()
    async with session_factory() as s:
        report = await service.send_batch(s, recorder)
    assert report["sent"] == 1 and report["held"] == 3
    assert [m.to for m in recorder.sent] == ["fine@chambers.in"]
    async with session_factory() as s:
        rows = {c.email: c for c in await s.scalars(select(OutreachContact).where(OutreachContact.status == OutreachStatus.HELD))}
    assert set(rows) == {"queued@lists.in", "typo@gamil.com", "old@rediffmail.com"}
    assert rows["queued@lists.in"].last_error == "held: this list bounces 50% (30 of 60)"
    assert "misspelt" in rows["typo@gamil.com"].last_error


async def test_high_recent_bounces_cap_the_daily_number(session_factory) -> None:
    yesterday = datetime.now(UTC) - timedelta(days=1)
    async with session_factory() as s:
        await _settings(s, daily=500)
        for i in range(100):  # 10% bounced in the last week
            s.add(_contact(f"r{i}@recent.in", f"list {i % 10}", sent_at=yesterday,
                           status=OutreachStatus.BOUNCED if i < 10 else OutreachStatus.SENT, minutes=-50))
        await s.commit()
        guard = await service.bounce_guard(s)
        assert guard["on"] and guard["daily_limit"] == screen.GUARD_DAILY == 300 and guard["sent"] == 100 and guard["bounced"] == 10
        assert await service.budget_today(s) == 300
        for i in range(3):  # 13 of 103: over 12%, so back to the week-one pace
            s.add(_contact(f"w{i}@recent.in", f"list {i}", sent_at=yesterday, status=OutreachStatus.BOUNCED, minutes=-50))
        await s.commit()
        guard = await service.bounce_guard(s)
        assert guard["on"] and guard["daily_limit"] == screen.GUARD_HIGH_DAILY == 100 and guard["bounced"] == 13
        overview = await service.overview(s)
        assert overview["bounce_guard"]["on"] is True and overview["counts"]["held"] == 0


async def test_import_holds_screened_addresses(session_factory) -> None:
    csv = ("email,name,source\n"
           "ok@chambers.in,A,the roll\n"
           "old@yahoo.co.in,B,the roll\n"
           "typo@gmial.com,C,the roll\n").encode()
    async with session_factory() as s:
        report = await service.import_contacts(s, csv, None)
        await s.commit()
    assert report["added"] == 3 and report["held"] == 2
    async with session_factory() as s:
        statuses = {c.email: c.status for c in await s.scalars(select(OutreachContact))}
    assert statuses == {"ok@chambers.in": OutreachStatus.QUEUED, "old@yahoo.co.in": OutreachStatus.HELD,
                        "typo@gmial.com": OutreachStatus.HELD}


@pytest.mark.parametrize("domain, fixed", [
    ("gamil.com", "gmail.com"), ("gmial.com", "gmail.com"), ("gmai.com", "gmail.com"), ("gmails.com", "gmail.com"),
    ("g.mail.com", "gmail.com"), ("gmail.coms", "gmail.com"), ("gmail.in", "gmail.com"), ("hotmal.com", "hotmail.com"),
    ("hotmailc.om", "hotmail.com"), ("oulook.com", "outlook.com"), ("outlook.inm", "outlook.in"),
    # Left alone: ambiguous, a prefix that may belong to the name, other providers, real domains.
    ("hmail.com", None), ("2gmail.com", None), ("wgmail.com", None), ("ggmail.com", None), ("redifmail.com", None),
    ("yahooo.com", None), ("mail.com", None), ("live.com", None), ("gmail.com", None),
])
def test_corrected_domain(domain: str, fixed: str | None) -> None:
    assert screen.corrected_domain(domain) == fixed


async def test_fix_typos_queues_clear_corrections_and_leaves_the_rest_held(session_factory) -> None:
    from app.scripts.outreach_screen import fix_typos

    async with session_factory() as s:
        for email in ("ram@gamil.com", "sita@gmial.com", "dup@gmai.com", "dup@gmail.com", "x@hmail.com", "ab@2gmail.com"):
            c = _contact(email, "Roll")
            if email != "dup@gmail.com":
                c.status, c.last_error = OutreachStatus.HELD, screen.screen_reason(email)
            s.add(c)
        await s.commit()
        dry = await fix_typos(s, dry_run=True)
        await s.rollback()
        assert dry["corrected and queued"] == 2
        report = await fix_typos(s, dry_run=False)
        await s.commit()
        rows = {c.email: (c.status, c.last_error) for c in await s.scalars(select(OutreachContact))}
    assert report["corrected and queued"] == 2
    assert report["left held: corrected address already listed"] == 1 and report["left held: not clear"] == 2
    assert rows["ram@gmail.com"] == (OutreachStatus.QUEUED, "corrected from @gamil.com")
    assert rows["sita@gmail.com"][0] == OutreachStatus.QUEUED
    assert rows["dup@gmai.com"][0] == rows["x@hmail.com"][0] == rows["ab@2gmail.com"][0] == OutreachStatus.HELD
