"""Member email by two routes (1 Jan 2027): the sending service first, the mailbox when it fails;
an hourly number per route with room kept for mail a member is waiting for; an alarm when a route
has refused everything for half an hour; the digest paced and retried; the owner's registration
alerts as one email a day; and the relay's events for member mail kept away from the invitations."""

import smtplib
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import delete, select, update

from app.core import channels, mail_watch
from app.core.channels import ChannelMessage, ChannelRegistry, MailQuotaReached
from app.core.config import settings
from app.modules.brief import digest, service
from app.modules.brief.models import DailyBriefEmail
from app.modules.identity import registration_alerts
from app.modules.identity.models import RegistrationAlert, User
from app.modules.notifications.models import Notification, NotificationChannel
from app.modules.outreach import service as outreach
from app.modules.outreach.models import OutreachContact, OutreachStatus

IST = ZoneInfo("Asia/Kolkata")


def _message(bulk: bool = False, to: str = "member@example.test") -> ChannelMessage:
    return ChannelMessage(to_email=to, to_name=None, subject="Confirm your email", body="Body", bulk=bulk)


@pytest.fixture
def two_routes(monkeypatch, client):  # `client` gives each test a fresh fake Redis
    """A provider with both routes set and a fake SMTP that records what each host was asked to send.
    ``down`` holds the hosts that fail, and how."""
    sent: list[tuple[str, str, str | None]] = []
    down: dict[str, Exception] = {}

    class FakeSmtp:
        def __init__(self, host, port, **_):
            self.host = host

        def starttls(self, context=None):
            pass

        def login(self, user, password):
            if isinstance(down.get(self.host), smtplib.SMTPAuthenticationError):
                raise down[self.host]

        def send_message(self, message):
            if self.host in down:
                raise down[self.host]
            sent.append((self.host, message["To"], message["X-Mailin-Tag"]))

        def quit(self):
            pass

        def close(self):
            pass

    for key, value in {
        "SMTP_HOST": "mailbox.example", "SMTP_PORT": 465, "SMTP_USER": "box@example.test",
        "SMTP_PASSWORD": "box-secret", "SMTP_PASSWORD_FILE": None, "SMTP_FROM": "hello@example.test",
        "SMTP_TLS": False, "SMTP_SSL": True, "SMTP_HOURLY_LIMIT": 0,
        "SMTP_RELAY_HOST": "relay.example", "SMTP_RELAY_PORT": 587, "SMTP_RELAY_USER": "relay-user",
        "SMTP_RELAY_PASSWORD": "relay-secret", "SMTP_RELAY_PASSWORD_FILE": None, "SMTP_RELAY_FROM": None,
        "SMTP_RELAY_TLS": True, "SMTP_RELAY_SSL": False, "SMTP_RELAY_HOURLY_LIMIT": 0,
        "SMTP_URGENT_RESERVE": 15, "MAIL_ALARM_AFTER_MINUTES": 30,
        "REGISTRATION_ALERT_EMAIL": "owner@example.test",
    }.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setattr(channels.smtplib, "SMTP", FakeSmtp)
    monkeypatch.setattr(channels.smtplib, "SMTP_SSL", FakeSmtp)
    return sent, down


async def test_the_sending_service_carries_member_mail_and_the_mailbox_is_the_second_route(two_routes) -> None:
    sent, down = two_routes
    provider = channels.EmailSmtpProvider()
    assert [r.name for r in provider.routes] == ["relay", "mailbox"] and provider.configured
    # The relay sends as the mailbox's address unless it is given its own, and tags the message so
    # its statistics and events can be told from the invitations'.
    assert provider.routes[0].sender == "hello@example.test" and provider.routes[0].tag == "member"
    assert await provider.deliver(_message(), provider.routes) == "relay"
    assert sent == [("relay.example", "member@example.test", "member")]

    # 28-30 Dec 2026 in small: one route refuses every login; the message still goes, by the other.
    down["relay.example"] = smtplib.SMTPAuthenticationError(535, b"authentication failed")
    await provider.send(_message())
    assert sent[-1] == ("mailbox.example", "member@example.test", None)
    del down["relay.example"]
    down["mailbox.example"] = OSError("connection refused")
    await provider.send(_message())
    assert sent[-1][0] == "relay.example"

    # Both down: the caller gets the error, so its own retry (verification mail's back-off) runs.
    down["relay.example"] = OSError("connection refused")
    with pytest.raises(OSError):
        await provider.send(_message())


async def test_a_refused_address_is_not_tried_again_on_the_other_route(two_routes) -> None:
    sent, down = two_routes
    down["relay.example"] = smtplib.SMTPRecipientsRefused({"member@example.test": (550, b"5.1.1 no such user")})
    provider = channels.EmailSmtpProvider()
    with pytest.raises(smtplib.SMTPRecipientsRefused):
        await provider.send(_message())
    assert sent == []  # the mailbox was not asked to send to a bad address (its standing matters)
    # ... but a refusal that is the route's quota, not the address, does move on.
    down["relay.example"] = smtplib.SMTPRecipientsRefused(
        {"member@example.test": (550, b"5.4.6 Sender Hourly Quota Exceeded")})
    await provider.send(_message())
    assert sent == [("mailbox.example", "member@example.test", None)]


async def test_only_the_mailbox_set_works_as_before(two_routes, monkeypatch) -> None:
    sent, _ = two_routes
    monkeypatch.setattr(settings, "SMTP_RELAY_HOST", None)
    provider = channels.EmailSmtpProvider()
    assert [r.name for r in provider.routes] == ["mailbox"]
    await provider.send(_message())
    assert sent == [("mailbox.example", "member@example.test", None)]
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    assert not channels.EmailSmtpProvider().configured


async def test_a_relay_whose_credential_is_missing_is_left_out(two_routes, monkeypatch, tmp_path) -> None:
    # A job whose unit was not given the relay's credential must fall back to the mailbox, not crash.
    monkeypatch.setattr(settings, "SMTP_RELAY_PASSWORD", None)
    monkeypatch.setattr(settings, "SMTP_RELAY_PASSWORD_FILE", str(tmp_path / "absent"))
    assert [r.name for r in channels.EmailSmtpProvider().routes] == ["mailbox"]


async def test_hourly_numbers_keep_room_for_mail_a_member_is_waiting_for(two_routes, monkeypatch) -> None:
    sent, _ = two_routes
    monkeypatch.setattr(settings, "SMTP_RELAY_HOST", None)       # the mailbox alone, as in December
    monkeypatch.setattr(settings, "SMTP_HOURLY_LIMIT", 10)
    monkeypatch.setattr(settings, "SMTP_URGENT_RESERVE", 4)
    provider = channels.EmailSmtpProvider()
    for _ in range(6):                                            # bulk mail stops 4 short of 10
        await provider.send(_message(bulk=True))
    with pytest.raises(MailQuotaReached) as full:
        await provider.send(_message(bulk=True))
    assert 60 * 60 <= full.value.retry_after <= 70 * 60  # when the hour just past has moved on
    for _ in range(4):                                            # verification mail still has its 4
        await provider.send(_message())
    with pytest.raises(MailQuotaReached):
        await provider.send(_message())
    assert len(sent) == 10                                        # never more than the mailbox's number
    assert await mail_watch.used("mailbox") == 10

    # The count is of the last hour: seventy minutes on, there is room again.
    later = datetime.now(UTC).timestamp() + 70 * 60
    assert await mail_watch.used("mailbox", later) == 0
    assert await mail_watch.has_room(provider.routes[0], bulk=True, now=later)


async def test_a_full_first_route_hands_over_to_the_second(two_routes, monkeypatch) -> None:
    sent, _ = two_routes
    monkeypatch.setattr(settings, "SMTP_RELAY_HOURLY_LIMIT", 2)
    monkeypatch.setattr(settings, "SMTP_URGENT_RESERVE", 0)
    provider = channels.EmailSmtpProvider()
    for _ in range(3):
        await provider.send(_message(bulk=True))
    assert [host for host, _, _ in sent] == ["relay.example", "relay.example", "mailbox.example"]


async def test_the_counter_being_away_never_stops_mail(two_routes, monkeypatch) -> None:
    sent, _ = two_routes
    monkeypatch.setattr(settings, "SMTP_RELAY_HOURLY_LIMIT", 1)

    def broken():
        raise ConnectionError("redis is away")

    monkeypatch.setattr(mail_watch, "get_redis", broken)
    provider = channels.EmailSmtpProvider()
    await provider.send(_message())
    await provider.send(_message())
    assert len(sent) == 2


async def test_a_route_that_fails_for_half_an_hour_raises_the_alarm_once_and_says_when_it_recovers(
    two_routes, client, session_factory, strong_password
) -> None:
    sent, _ = two_routes
    created = await client.post("/api/v1/auth/register", json={
        "full_name": "Platform Admin", "email": "admin@example.com", "password": strong_password,
        "accept_terms": True, "practice_type": "individual"})
    assert created.status_code == 201
    async with session_factory() as s:
        await s.execute(update(User).where(User.email == "admin@example.com").values(is_superuser=True))
        await s.commit()
    provider = channels.EmailSmtpProvider()
    relay = provider.routes[0]
    error = smtplib.SMTPAuthenticationError(535, b"authentication failed")
    start = 1_800_000_000.0

    async def notices() -> list[str]:
        async with session_factory() as s:
            return [n.message for n in await s.scalars(select(Notification).order_by(Notification.created_at))]

    # Failing, but not yet for half an hour: nothing is said.
    for minutes in (0, 5, 20):
        await mail_watch.failed(provider, relay, error, now=start + minutes * 60)
    assert sent == [] and await notices() == []
    # Thirty-one minutes of nothing but failures: the owner is told by the other route and in the app.
    await mail_watch.failed(provider, relay, error, now=start + 31 * 60)
    assert [(host, to) for host, to, _ in sent] == [("mailbox.example", "owner@example.test")]
    told = await notices()
    assert len(told) == 1 and "sending service is refusing mail" in told[0]
    assert "SMTPAuthenticationError" in told[0] and "secret" not in told[0]
    # ... once, not on every failure after it.
    await mail_watch.failed(provider, relay, error, now=start + 40 * 60)
    assert len(sent) == 1 and len(await notices()) == 1

    # It works again: one more word, and the slate is clean.
    await mail_watch.sent(provider, relay, now=start + 50 * 60)
    assert len(sent) == 2 and "working again" in (await notices())[-1]
    await mail_watch.failed(provider, relay, error, now=start + 55 * 60)
    assert len(sent) == 2  # a new failure starts a new half hour


async def test_one_success_in_between_means_no_alarm(two_routes) -> None:
    sent, _ = two_routes
    provider = channels.EmailSmtpProvider()
    mailbox = provider.routes[1]
    error = OSError("timed out")
    start = 1_800_000_000.0
    await mail_watch.failed(provider, mailbox, error, now=start)
    await mail_watch.failed(provider, mailbox, error, now=start + 60)
    await mail_watch.sent(provider, mailbox, now=start + 120)
    for minutes in (35, 36, 37):  # three failures long after the first, but a message went in between
        await mail_watch.failed(provider, mailbox, error, now=start + minutes * 60)
    assert sent == []


# --- the owner's registration alerts: one email a day -------------------------------------------

def _signup(strong_password: str, n: int) -> dict:
    return {"full_name": f"Advocate {n}", "email": f"adv{n}@example.com", "password": strong_password,
            "accept_terms": True, "practice_type": "individual"}


class _Mail:
    name = "email"
    configured = True

    def __init__(self) -> None:
        self.messages: list[ChannelMessage] = []
        self.fail = False

    async def send(self, message: ChannelMessage) -> None:
        if self.fail:
            raise OSError("temporary SMTP outage")
        self.messages.append(message)


async def test_registrations_reach_the_owner_as_one_summary_at_the_summary_hour(
    client, session_factory, strong_password, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "REGISTRATION_ALERT_SUMMARY_HOUR", 20)
    for n in (1, 2, 3):
        assert (await client.post("/api/v1/auth/register", json=_signup(strong_password, n))).status_code == 201
    mail = _Mail()
    monkeypatch.setattr(registration_alerts, "get_channels",
                        lambda: ChannelRegistry({NotificationChannel.EMAIL: mail}))
    today = datetime.now(IST)
    morning = today.replace(hour=11, minute=0, second=0, microsecond=0)
    evening = today.replace(hour=20, minute=5, second=0, microsecond=0)
    async with session_factory() as s:  # the three registered this morning
        await s.execute(update(RegistrationAlert).values(
            created_at=morning.astimezone(UTC), next_attempt_at=morning.astimezone(UTC)))
        await s.commit()

    async with session_factory() as s:  # 6 pm: not yet
        assert not await registration_alerts.deliver_summary(s, today.replace(hour=18, minute=0).astimezone(UTC))
    assert mail.messages == []

    mail.fail = True
    async with session_factory() as s:  # 8:05 pm, the mail is down: kept, with a back-off
        assert await registration_alerts.deliver_summary(s, evening.astimezone(UTC))
        await s.commit()
        assert not await registration_alerts.deliver_summary(s, evening.astimezone(UTC))
        assert {a.attempts for a in await s.scalars(select(RegistrationAlert))} == {1}
    mail.fail = False
    async with session_factory() as s:
        assert await registration_alerts.deliver_summary(s, (evening + timedelta(minutes=2)).astimezone(UTC))
        await s.commit()
        assert not await registration_alerts.deliver_summary(s, (evening + timedelta(minutes=3)).astimezone(UTC))
        assert all(a.sent_at is not None for a in await s.scalars(select(RegistrationAlert)))

    assert len(mail.messages) == 1
    summary = mail.messages[0]
    assert summary.subject == "VidhiSangh: 3 new registrations" and not summary.bulk
    for detail in ("Advocate 1", "adv2@example.com", "Advocate 3", "Individual practice", "11:00 AM IST", "not confirmed yet"):
        assert detail in summary.body
    assert strong_password not in summary.body

    # Someone who registers after the summary is in tomorrow's, not in a second email tonight.
    assert (await client.post("/api/v1/auth/register", json=_signup(strong_password, 4))).status_code == 201
    late = evening + timedelta(minutes=30)
    async with session_factory() as s:
        await s.execute(update(RegistrationAlert).where(RegistrationAlert.sent_at.is_(None)).values(
            created_at=late.astimezone(UTC), next_attempt_at=late.astimezone(UTC)))
        await s.commit()
        assert not await registration_alerts.deliver_summary(s, (late + timedelta(hours=2)).astimezone(UTC))
        assert await registration_alerts.deliver_summary(s, (evening + timedelta(days=1)).astimezone(UTC))
    assert mail.messages[-1].subject == "VidhiSangh: 1 new registration"


def test_the_summary_is_the_default_and_the_loop_sends_verification_mail_first() -> None:
    import inspect

    assert settings.REGISTRATION_ALERT_DAILY is True
    loop = inspect.getsource(registration_alerts.run_delivery_loop)
    assert loop.index("deliver_verification_next") < loop.index("deliver_next(") < loop.index("deliver_summary")
    assert "if not settings.REGISTRATION_ALERT_DAILY" in loop


# --- the morning digest: paced and retried -------------------------------------------------------

class _QuotaMail(_Mail):
    """Room for ``room`` messages, then the hourly number is reached until ``room`` is raised."""

    def __init__(self, room: int) -> None:
        super().__init__()
        self.room = room
        self.refuse: set[str] = set()

    async def send(self, message: ChannelMessage) -> None:
        if message.to_email in self.refuse:
            raise OSError("connection reset")
        if self.room <= 0:
            raise MailQuotaReached(600)
        self.room -= 1
        self.messages.append(message)


async def _three_members(client, strong_password) -> None:
    for n in (1, 2, 3):
        assert (await client.post("/api/v1/auth/register", json=_signup(strong_password, n))).status_code == 201


async def test_the_digest_waits_for_room_and_reaches_everyone(client, session_factory, strong_password, monkeypatch) -> None:
    await _three_members(client, strong_password)
    async with session_factory() as s:
        await s.execute(update(User).values(is_email_verified=True))
        await s.commit()
    day = service.today_ist()
    monkeypatch.setattr(service, "pushes_on", lambda _day: True)
    monkeypatch.setattr(digest, "due", lambda _digest, _day: True)
    mail = _QuotaMail(room=1)
    waits: list[float] = []

    async def pause(seconds: float) -> None:
        waits.append(seconds)
        mail.room = 5  # the hour has moved on

    async with session_factory() as s:
        first = await digest.send_emails(s, mail, day)
        assert (first["sent"], first["waiting"], first["failed"]) == (1, 600, 0)
        rows = {r.status for r in await s.scalars(select(DailyBriefEmail))}
        assert rows == {"sent", "waiting"}  # the pass stopped at the member it could not send to
        # A plain second run (the unit started again) never sends twice to the member who has it,
        # and does come back to the one left waiting.
        mail.room = 0
        again = await digest.send_emails(s, mail, day)
        assert (again["sent"], again["already"], again["waiting"]) == (0, 1, 600)

        report = await digest.send_emails_in_passes(s, mail, day, sleep=pause)
    assert waits == [660] and report["failed"] == 0 and report["waiting"] == 0
    assert sorted(m.to_email for m in mail.messages) == ["adv1@example.com", "adv2@example.com", "adv3@example.com"]
    assert all(m.bulk for m in mail.messages)
    async with session_factory() as s:
        assert [r.status for r in await s.scalars(select(DailyBriefEmail))] == ["sent"] * 3


async def test_a_failed_digest_email_is_tried_again_the_same_morning(client, session_factory, strong_password, monkeypatch) -> None:
    await _three_members(client, strong_password)
    async with session_factory() as s:
        await s.execute(update(User).values(is_email_verified=True))
        await s.commit()
    day = service.today_ist()
    monkeypatch.setattr(service, "pushes_on", lambda _day: True)
    monkeypatch.setattr(digest, "due", lambda _digest, _day: True)
    mail = _QuotaMail(room=10)
    mail.refuse = {"adv2@example.com"}
    waits: list[float] = []

    async def pause(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 2:
            mail.refuse = set()

    async with session_factory() as s:
        report = await digest.send_emails_in_passes(s, mail, day, sleep=pause)
    assert waits == [digest.FAILED_PAUSE_SECONDS] * 2
    assert report["sent"] == 3 and report["failed"] == 0
    assert [m.to_email for m in mail.messages].count("adv2@example.com") == 1

    # An address that never works is given up after the last pass, and says so in the report.
    mail2 = _QuotaMail(room=10)
    mail2.refuse = {"adv1@example.com"}
    async with session_factory() as s:
        await s.execute(delete(DailyBriefEmail))
        await s.commit()
        waits.clear()
        report = await digest.send_emails_in_passes(s, mail2, day, sleep=pause)
    assert (report["sent"], report["failed"]) == (2, 1) and len(waits) == digest.PASSES - 1


# --- the relay's events --------------------------------------------------------------------------

async def test_member_mail_events_do_not_touch_the_invitations(session_factory) -> None:
    async with session_factory() as s:
        s.add(OutreachContact(email="asha@alld.example.net", name="Asha", source="test list",
                              status=OutreachStatus.SENT, token="tok-asha", sent_at=datetime(2026, 12, 16, tzinfo=UTC)))
        await s.commit()
        # Asha was invited and has since joined; a member email to her bounces. Not the invitation's.
        for event in ({"event": "hard_bounce", "email": "asha@alld.example.net", "tags": ["member"]},
                      {"event": "hard_bounce", "email": "asha@alld.example.net", "tag": "member"},
                      {"event": "spam", "email": "asha@alld.example.net", "tag": '["member"]'}):
            assert await outreach.apply_provider_event(s, event) == "ignored"
        await s.commit()
        asha = await s.scalar(select(OutreachContact))
        assert asha.status == OutreachStatus.SENT and not await outreach._suppressed(s, "asha@alld.example.net")
        # The invitation's own events, and events that carry no tag at all, still count.
        assert await outreach.apply_provider_event(
            s, {"event": "delivered", "email": "asha@alld.example.net", "tags": ["invitation"]}) != "ignored"
        assert await outreach.apply_provider_event(s, {"event": "hard_bounce", "email": "asha@alld.example.net"}) != "ignored"
        await s.commit()
        assert (await s.scalar(select(OutreachContact))).status == OutreachStatus.BOUNCED


# --- the check that sends nothing ----------------------------------------------------------------

async def test_the_route_check_logs_in_sends_nothing_and_feeds_the_alarm(two_routes, monkeypatch) -> None:
    from app.scripts import mail_routes

    sent, down = two_routes
    monkeypatch.setattr(settings, "SMTP_HOURLY_LIMIT", 10)
    assert await mail_routes.run() == {"relay": "ok", "mailbox": "ok"}
    assert sent == [] and await mail_watch.used("mailbox") == 0  # a check is not a message

    # The mailbox's password stops working on a quiet morning: three checks over half an hour
    # raise the alarm, by the route that still works, though no member was sent anything.
    down["mailbox.example"] = smtplib.SMTPAuthenticationError(535, b"authentication failed")
    clock = [1_800_000_000.0]
    monkeypatch.setattr(mail_watch.time, "time", lambda: clock[0])
    for _ in range(3):
        assert await mail_routes.run() == {"relay": "ok", "mailbox": "failed: SMTPAuthenticationError"}
        clock[0] += 16 * 60
    assert [(host, to) for host, to, _ in sent] == [("relay.example", "owner@example.test")]
    del down["mailbox.example"]
    assert (await mail_routes.run())["mailbox"] == "ok"
    assert len(sent) == 2  # "working again"

    # --send: one test message by each route, to the owner's alert address.
    assert await mail_routes.run(send=True) == {"relay": "sent a test message", "mailbox": "sent a test message"}
    assert [(host, to) for host, to, _ in sent[2:]] == [
        ("relay.example", "owner@example.test"), ("mailbox.example", "owner@example.test")]


# --- the sending service's credits ---------------------------------------------------------------

@pytest.fixture
def brevo_relay(two_routes, monkeypatch):
    """The relay is Brevo, whose credits are read before it is used. ``state`` is what its
    account and the invitation queue say."""
    sent, _ = two_routes
    state = {"credits": 300, "due": 0, "readings": 0}

    async def credits():
        state["readings"] += 1
        if state["credits"] == "down":
            raise OSError("api unreachable")
        return state["credits"]

    async def due():
        return state["due"]

    monkeypatch.setattr(settings, "SMTP_RELAY_HOST", "smtp-relay.brevo.com")
    monkeypatch.setattr(settings, "SMTP_RELAY_KEEP_CREDITS", 25)
    monkeypatch.setattr(mail_watch, "fetch_credits", credits)
    monkeypatch.setattr(mail_watch, "invitations_due", due)
    return sent, state


async def _fresh_reading() -> None:
    from app.core.redis import get_redis

    await get_redis().delete(mail_watch._SPARE_KEY, mail_watch._SPARE_USED_KEY)


async def test_a_relay_out_of_credits_is_passed_over_because_it_would_drop_the_mail(brevo_relay) -> None:
    # 1 Jan 2027: the first test message by Brevo was accepted and never sent ("insufficient
    # credits"); the invitations had used the day's allowance. Nothing at sending time says so.
    sent, state = brevo_relay
    provider = channels.EmailSmtpProvider()
    state["credits"] = 0
    await provider.send(_message())
    assert [host for host, _, _ in sent] == ["mailbox.example"]

    # Credits that cannot be read (no key, the API down) count as none: the mailbox is the safe side.
    for unknown in (None, "down"):
        await _fresh_reading()
        state["credits"] = unknown
        await provider.send(_message())
    assert [host for host, _, _ in sent] == ["mailbox.example"] * 3

    # Credits to spare: the relay carries it.
    await _fresh_reading()
    state["credits"] = 300
    await provider.send(_message())
    assert sent[-1][0] == "smtp-relay.brevo.com"


async def test_member_mail_leaves_the_invitations_their_credits(brevo_relay) -> None:
    sent, state = brevo_relay
    provider = channels.EmailSmtpProvider()
    # 300 credits and 300 invitations still to go today: none to spare for member mail.
    state.update(credits=300, due=300)
    await provider.send(_message())
    assert sent[-1][0] == "mailbox.example"
    # 300 credits, 270 invitations due, 25 kept in hand: 5 to spare, and not one more, on a
    # single reading of the account.
    await _fresh_reading()
    state.update(due=270, readings=0)
    for _ in range(7):
        await provider.send(_message())
    assert [host for host, _, _ in sent[1:]] == ["smtp-relay.brevo.com"] * 5 + ["mailbox.example"] * 2
    assert state["readings"] == 1


async def test_no_route_with_room_says_how_long_to_wait(brevo_relay, monkeypatch) -> None:
    sent, state = brevo_relay
    state["credits"] = 0
    monkeypatch.setattr(settings, "SMTP_HOURLY_LIMIT", 6)
    monkeypatch.setattr(settings, "SMTP_URGENT_RESERVE", 2)
    provider = channels.EmailSmtpProvider()
    start = (int(datetime.now(UTC).timestamp()) // 600) * 600 + 30   # just inside a ten-minute bucket
    monkeypatch.setattr(mail_watch.time, "time", lambda: float(start))
    for _ in range(4):
        await provider.send(_message(bulk=True))
    with pytest.raises(MailQuotaReached) as full:
        await provider.send(_message(bulk=True))
    # The mailbox's hour frees up when this bucket leaves it, about 70 minutes on: that, not a
    # guess, is what the digest waits for. (The relay has no credits: an hour at least.)
    mailbox = provider.routes[1]
    assert 69 * 60 <= await mail_watch.room_in(mailbox, bulk=True) <= 70 * 60
    assert await mail_watch.room_in(mailbox, bulk=False) == 0     # verification mail has its reserve
    assert full.value.retry_after == mail_watch.CREDITS_WAIT_SECONDS  # the sooner of the two routes
    assert len(sent) == 4 and {host for host, _, _ in sent} == {"mailbox.example"}


async def test_the_route_check_says_when_the_relay_is_passed_over(brevo_relay) -> None:
    from app.scripts import mail_routes

    _, state = brevo_relay
    state["credits"] = 0
    assert await mail_routes.run() == {
        "relay": "ok; passed over: no credits to spare (-25)", "mailbox": "ok"}
    await _fresh_reading()
    state["credits"] = None
    assert (await mail_routes.run())["relay"] == "ok; passed over: its credits cannot be read"
    await _fresh_reading()
    state["credits"] = 10_000
    assert (await mail_routes.run())["relay"] == "ok; credits to spare: 9975"


async def test_brevo_credits_are_read_from_the_account(monkeypatch) -> None:
    import httpx

    class Answer:
        def __init__(self, body):
            self._body = body

        def raise_for_status(self):
            pass

        def json(self):
            return self._body

    class Client:
        body: dict | None = None

        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def get(self, url, headers):
            assert url == mail_watch.ACCOUNT_URL and headers["api-key"] == "k3y"
            return Answer(Client.body)

    monkeypatch.setattr(httpx, "AsyncClient", Client)
    monkeypatch.delenv("VS_BREVO_API_KEY_FILE", raising=False)
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    assert await mail_watch.fetch_credits() is None  # no key: unknown, never "plenty"
    monkeypatch.setenv("BREVO_API_KEY", "k3y")
    Client.body = {"plan": [{"type": "free", "creditsType": "sendLimit", "credits": 0}]}
    assert await mail_watch.fetch_credits() == 0
    Client.body = {"plan": [{"type": "subscription", "creditsType": "sendLimit", "credits": 18500},
                            {"type": "sms", "creditsType": "sendLimit", "credits": 0},
                            {"type": "payAsYouGo", "creditsType": "sendLimit", "credits": 400}]}
    assert await mail_watch.fetch_credits() == 18900
    Client.body = {"plan": []}
    assert await mail_watch.fetch_credits() is None


async def test_invitations_stop_when_the_account_has_no_credits(session_factory, monkeypatch) -> None:
    # The daily number may be typed higher than the plan gives. Brevo would take every invitation
    # over the plan and send none of them; the app would record them all as sent.
    sent: list[str] = []

    class Sender:
        async def send(self, message) -> None:
            sent.append(message.to)

    readings = iter([60, 30, 0])

    async def credits():
        return next(readings)

    monkeypatch.setattr(settings, "OUTREACH_SMTP_HOST", "smtp-relay.brevo.com")
    monkeypatch.setattr(mail_watch, "fetch_credits", credits)
    async with session_factory() as s:
        for n in range(70):
            s.add(OutreachContact(email=f"adv{n}@alld.example.net", name=f"Adv {n}", source="test list",
                                  status=OutreachStatus.QUEUED, token=f"tok-{n}"))
        await outreach.update_settings(s, paused=False, daily_limit=70)
        await s.commit()
        report = await outreach.send_batch(s, Sender())
        # Asked before the first and after every 25: the third reading says none are left.
        assert report["sent"] == 50 and len(sent) == 50
        assert await outreach.budget_today(s) == 20  # the 20 not sent are still in the queue
        queued = (await s.scalars(select(OutreachContact).where(OutreachContact.status == OutreachStatus.QUEUED))).all()
        assert len(queued) == 20

    # Credits that cannot be read never hold the invitations back, and another service is not asked.
    async def unreadable():
        raise OSError("api unreachable")

    monkeypatch.setattr(mail_watch, "fetch_credits", unreadable)
    assert await outreach.relay_out_of_credits() is False
    monkeypatch.setattr(settings, "OUTREACH_SMTP_HOST", "smtp.other.example")
    monkeypatch.setattr(mail_watch, "fetch_credits", credits)  # exhausted: would raise if asked
    assert await outreach.relay_out_of_credits() is False
