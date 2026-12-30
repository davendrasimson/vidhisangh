"""Service announcements to members (30 Nov 2026): once per member, email-off respected, demo accounts skipped."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.modules.notifications import announcements
from app.modules.notifications.models import MemberAnnouncementSend, NotificationChannel
from tests.test_daily_brief import MailRecorder, _second_member

pytestmark = pytest.mark.asyncio
API = "/api/v1"


async def _register(client: AsyncClient, pw: str, email: str, name: str) -> dict:
    return await _second_member(client, pw, email, name)


async def test_announcement_reaches_each_member_once_and_respects_email_off(
    client: AsyncClient, session_factory, strong_password,
) -> None:
    rao = await _register(client, strong_password, "rao@firm.in", "Adv. Rao")
    await _register(client, strong_password, "mehta@firm.in", "Adv. Mehta")
    await _register(client, strong_password, "play-review@vidhisangh.com", "Play Review")  # demo account: skipped
    quiet = await _register(client, strong_password, "quiet@firm.in", "Adv. Quiet")
    r = await client.put(f"{API}/notifications/preferences/{NotificationChannel.EMAIL.value}", headers=quiet,
                         json={"enabled": False})
    assert r.status_code in (200, 201), r.text

    mail = MailRecorder()
    async with session_factory() as s:
        # A preview to one address first, then everyone: the preview is not sent again.
        assert await announcements.send_announcement(s, mail, "ios_launch", only_email="rao@firm.in") == {
            "sent": 1, "already": 0, "failed": 0, "skipped": 0}
        assert await announcements.send_announcement(s, mail, "ios_launch") == {"sent": 1, "already": 1, "failed": 0, "skipped": 0}
        assert await announcements.send_announcement(s, mail, "ios_launch") == {"sent": 0, "already": 2, "failed": 0, "skipped": 0}
        rows = (await s.execute(select(MemberAnnouncementSend))).scalars().all()
        assert {r.status for r in rows} == {"sent"} and len(rows) == 2

    assert sorted(m.to_email for m in mail.messages) == ["mehta@firm.in", "rao@firm.in"]
    first = mail.messages[0]
    assert first.subject == "VidhiSangh is now on iPhone and iPad" and first.body.startswith("Dear Rao,")
    assert announcements.APP_STORE_URL in first.body and announcements.PLAY_URL in first.body
    assert announcements.APP_STORE_URL in first.html and "Tell a friend" in first.html
    assert "grievance@vidhisangh.com" in first.body and "/app/settings/notifications" in first.body

    # A provider failure is recorded against that member and does not stop the run.
    await _register(client, strong_password, "late@firm.in", "Adv. Late")
    failing = MailRecorder(fail=True)
    async with session_factory() as s:
        assert await announcements.send_announcement(s, failing, "ios_launch") == {"sent": 0, "already": 2, "failed": 1, "skipped": 0}
        row = await s.scalar(select(MemberAnnouncementSend).where(MemberAnnouncementSend.status == "failed"))
        assert row is not None and row.detail.startswith("TimeoutError")
        # A plain rerun leaves the failure alone; --retry-failed sends it again (and nothing else).
        assert await announcements.send_announcement(s, mail, "ios_launch") == {"sent": 0, "already": 3, "failed": 0, "skipped": 0}
        assert await announcements.send_announcement(s, mail, "ios_launch", retry_failed=True) == {
            "sent": 1, "already": 2, "failed": 0, "skipped": 0}
        await s.refresh(row)
        assert row.status == "sent" and mail.messages[-1].to_email == "late@firm.in"

    assert rao  # the first member's headers are not needed further; keeps the fixture explicit


def test_unknown_announcement_is_refused() -> None:
    assert "ios_launch" in announcements.ANNOUNCEMENTS
    with pytest.raises(KeyError):
        announcements.ANNOUNCEMENTS["nope"]


async def test_the_terms_notice_reaches_every_member_in_batches(client: AsyncClient, session_factory, strong_password) -> None:
    """Terms 2026-12-30: the notice the old Terms promised goes to every member, email preference or not
    (demo accounts still skipped), a batch at a time so a run stays inside the SMTP's hourly quota."""
    await _register(client, strong_password, "rao@firm.in", "Adv. Rao")
    await _register(client, strong_password, "mehta@firm.in", "Adv. Mehta")
    await _register(client, strong_password, "play-review@vidhisangh.com", "Play Review")
    quiet = await _register(client, strong_password, "quiet@firm.in", "Adv. Quiet")
    r = await client.put(f"{API}/notifications/preferences/{NotificationChannel.EMAIL.value}", headers=quiet, json={"enabled": False})
    assert r.status_code in (200, 201), r.text

    mail = MailRecorder()
    async with session_factory() as s:
        assert len(await announcements.recipients(s)) == 2 and len(await announcements.recipients(s, "terms_2026_12")) == 3
        assert await announcements.send_announcement(s, mail, "terms_2026_12", limit=2) == {"sent": 2, "already": 0, "failed": 0, "skipped": 0}
        assert await announcements.send_announcement(s, mail, "terms_2026_12", limit=2, retry_failed=True) == {
            "sent": 1, "already": 2, "failed": 0, "skipped": 0}
        assert await announcements.send_announcement(s, mail, "terms_2026_12", limit=2, retry_failed=True) == {
            "sent": 0, "already": 3, "failed": 0, "skipped": 0}
    assert sorted(m.to_email for m in mail.messages) == ["mehta@firm.in", "quiet@firm.in", "rao@firm.in"]

    first = mail.messages[0]
    assert first.subject == "VidhiSangh's Terms and Privacy Notice have changed" and first.body.startswith("Dear Rao,")
    for part in (first.body, first.html):
        assert "/terms" in part and "/privacy" in part and "30 January 2027" in part and "30 December 2026" in part
        assert "practice tools stay exactly as they were" in part and "free" in part
        assert "whatever their email preferences" in part and "grievance@vidhisangh.com" in part
        for gone in ("cause list", "App Store", "retired the practice", "Practice management, billing"):
            assert gone not in part, gone
    assert "delete your account" in first.body
