"""Invitation emails: import, daily limit, one-click unsubscribe, suppression, conversions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.outreach_mail import OutreachMessage, RecipientRefused, set_outreach_sender
from app.modules.identity.models import User
from app.modules.outreach import runner, service
from app.modules.outreach.models import OutreachContact, OutreachFollowUp, OutreachStatus

pytestmark = pytest.mark.asyncio


class Recorder:
    def __init__(self, refuse: set[str] | None = None) -> None:
        self.sent: list[OutreachMessage] = []
        self.refuse = refuse or set()

    async def send(self, message: OutreachMessage) -> None:
        if message.to in self.refuse:
            raise RecipientRefused("550 no such user")
        self.sent.append(message)


@pytest.fixture(autouse=True)
def _no_real_mail():
    yield
    set_outreach_sender(None, active=False)


async def _admin(client: AsyncClient, session_factory, pw: str) -> dict:
    r = await client.post("/api/v1/auth/register", json={
        "organisation_name": "Ops", "full_name": "Ops Admin", "email": "ops@vidhisangh.co", "password": pw, "accept_terms": True})
    assert r.status_code == 201
    async with session_factory() as s:
        (await s.scalar(select(User).where(User.email == "ops@vidhisangh.co"))).is_superuser = True
        await s.commit()
    login = await client.post("/api/v1/auth/login", json={"email": "ops@vidhisangh.co", "password": pw})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


CSV = (
    "Email,Name,City,Court,Source\n"
    "priya@lawchambers.in,Adv. Priya Sharma,Delhi,Delhi High Court,\n"
    "PRIYA@lawchambers.in,dup,,,\n"
    "ravi@advocates.in,Adv. Ravi Kumar,Chandigarh,P&H High Court,Punjab & Haryana Bar directory\n"
    "not-an-email,x,,,\n"
    "ops@vidhisangh.co,Already a member,,,\n"
    "meera@firm.in,Meera Nair,,,\n"
)


async def test_import_send_unsubscribe_and_join(client: AsyncClient, session_factory, strong_password) -> None:
    admin = await _admin(client, session_factory, strong_password)
    member_headers = {"Authorization": admin["Authorization"]}

    # Only platform admins.
    r = await client.post("/api/v1/auth/register", json={
        "organisation_name": "Plain Co", "full_name": "Plain User", "email": "plain@x.co", "password": strong_password, "accept_terms": True})
    plain = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get("/api/v1/platform-admin/outreach", headers=plain)).status_code == 403

    imported = await client.post("/api/v1/platform-admin/outreach/contacts", headers=member_headers,
                                 files={"file": ("list.csv", CSV.encode(), "text/csv")},
                                 data={"source": "the Delhi High Court Bar Association directory"})
    assert imported.status_code == 200, imported.text
    assert imported.json() == {"added": 3, "duplicate": 1, "member": 1, "unsubscribed": 0, "invalid": 1, "no_source": 0, "held": 0}

    overview = (await client.get("/api/v1/platform-admin/outreach", headers=member_headers)).json()
    assert overview["paused"] is True and overview["counts"]["queued"] == 3

    recorder = Recorder(refuse={"meera@firm.in"})
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder))["sent"] == 0  # starts paused
        await service.update_settings(s, paused=False, daily_limit=2)
        await s.commit()
        report = await service.send_batch(s, recorder)
    assert report == {"sent": 2, "skipped": 0, "bounced": 0, "failed": 0, "held": 0}
    assert [m.to for m in recorder.sent] == ["priya@lawchambers.in", "ravi@advocates.in"]
    msg = recorder.sent[0]
    assert "Dear Adv. Priya Sharma," in msg.text and "publicly listed in the Delhi High Court Bar Association directory" in msg.text
    assert "Punjab & Haryana Bar directory" in recorder.sent[1].text  # the row's own source wins
    assert "/unsubscribe/" in msg.text and "/api/v1/outreach/unsubscribe/" in msg.one_click_url
    assert "Join VidhiSangh, free" in msg.html and "<script" not in msg.html
    assert "Simson" not in msg.text + msg.html and "Sent by VidhiSangh, India. Grievance officer" in msg.text

    # The daily limit holds for the rest of the (IST) day.
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder))["sent"] == 0
        await service.update_settings(s, paused=False, daily_limit=50)
        await s.commit()
        third = await service.send_batch(s, recorder)
    assert third["bounced"] == 1  # meera refused → suppressed, never retried

    # One-click unsubscribe: no sign-in, no body, idempotent; unknown tokens look the same.
    token = msg.one_click_url.rsplit("/", 1)[-1]
    for _ in range(2):
        assert (await client.post(f"/api/v1/outreach/unsubscribe/{token}")).status_code == 204
    assert (await client.post("/api/v1/outreach/unsubscribe/nope")).status_code == 204
    async with session_factory() as s:
        c = await s.scalar(select(OutreachContact).where(OutreachContact.email == "priya@lawchambers.in"))
        assert c.status == OutreachStatus.UNSUBSCRIBED and c.unsubscribed_at
        await s.delete(c)  # even with the contact gone…
        await s.commit()
    again = await client.post("/api/v1/platform-admin/outreach/contacts", headers=member_headers,
                              files={"file": ("again.csv", b"email,source\npriya@lawchambers.in,Some list\nmeera@firm.in,Some list\n", "text/csv")})
    # …she is never re-added (Meera's bounced row still exists: a duplicate).
    assert (again.json()["unsubscribed"], again.json()["duplicate"], again.json()["added"]) == (1, 1, 0)

    # An invited person who signs up is counted as joined.
    await client.post("/api/v1/auth/register", json={
        "organisation_name": "Ravi", "full_name": "Ravi Kumar", "email": "ravi@advocates.in", "password": strong_password, "accept_terms": True})
    final = (await client.get("/api/v1/platform-admin/outreach", headers=member_headers)).json()
    assert final["counts"]["joined"] == 1 and final["counts"]["bounced"] == 1 and final["suppressed_total"] == 2
    assert final["sent_today"] == 1  # Ravi; Priya's row was deleted above


async def test_import_needs_a_source_and_an_email_column(client: AsyncClient, session_factory, strong_password) -> None:
    admin = await _admin(client, session_factory, strong_password)
    no_source = await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin,
                                  files={"file": ("a.csv", b"email\nx@y.in\n", "text/csv")})
    assert no_source.json()["no_source"] == 1 and no_source.json()["added"] == 0
    bad = await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin,
                            files={"file": ("b.csv", b"name\nx\n", "text/csv")})
    assert bad.status_code == 422
    assert (await client.post("/api/v1/platform-admin/outreach/test", headers=admin, json={})).status_code == 503
    assert (await client.post("/api/v1/platform-admin/outreach/send-now", headers=admin)).status_code == 503
    preview = await client.get("/api/v1/platform-admin/outreach/preview", headers=admin)
    assert preview.status_code == 200 and "Unsubscribe" in preview.text


async def test_admin_test_send_and_send_now(client: AsyncClient, session_factory, strong_password, monkeypatch) -> None:
    admin = await _admin(client, session_factory, strong_password)
    recorder = Recorder(refuse={"meera@firm.in"})
    set_outreach_sender(recorder)
    monkeypatch.setattr(runner, "SPACING_SECONDS", (0.0, 0.0))

    # "Send me a test": greets the admin by the account's name, to their own address by default.
    r = await client.post("/api/v1/platform-admin/outreach/test", headers=admin, json={})
    assert r.status_code == 200, r.text
    assert r.json() == {"sent_to": "ops@vidhisangh.co"}
    assert recorder.sent[-1].to == "ops@vidhisangh.co" and "Dear Ops Admin," in recorder.sent[-1].text
    assert recorder.sent[-1].subject.startswith("[Test] ")
    r = await client.post("/api/v1/platform-admin/outreach/test", headers=admin, json={"to": "meera@firm.in"})
    assert r.status_code == 502 and "refused" in r.json()["detail"]

    # Nothing queued yet: the button says so instead of silently doing nothing.
    r = await client.post("/api/v1/platform-admin/outreach/send-now", headers=admin)
    assert r.status_code == 409 and "upload a CSV" in r.json()["detail"]

    await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin,
                      files={"file": ("list.csv", CSV.encode(), "text/csv")}, data={"source": "a bar directory"})
    async with session_factory() as s:
        await service.update_settings(s, paused=True, daily_limit=2)
        await s.commit()
    recorder.sent.clear()

    # Send now works while scheduled sending is paused, but only up to today's number.
    r = await client.post("/api/v1/platform-admin/outreach/send-now", headers=admin)
    assert r.status_code == 200 and r.json() == {"started": True, "planned": 2}
    assert await runner.wait() == {"sent": 2, "skipped": 0, "bounced": 0, "failed": 0, "held": 0}
    assert [m.to for m in recorder.sent] == ["priya@lawchambers.in", "ravi@advocates.in"]
    overview = (await client.get("/api/v1/platform-admin/outreach", headers=admin)).json()
    assert overview["sent_today"] == 2 and overview["counts"]["queued"] == 1 and overview["sending"] is False

    r = await client.post("/api/v1/platform-admin/outreach/send-now", headers=admin)
    assert r.status_code == 409 and "already gone out" in r.json()["detail"]


async def test_contacts_list_removal_flag_and_erasure(client: AsyncClient, session_factory, strong_password) -> None:
    admin = await _admin(client, session_factory, strong_password)
    csv_text = (
        "email,name,mobile,city,court,source\n"
        "arjun@chambers.in,Adv. Arjun Mehta,+91 98765-43210,Lucknow,Allahabad High Court,the Allahabad HC nominated counsel list\n"
        "neha@lawfirm.in,Adv. Neha Rao,0172-2740001,Chandigarh,P&H High Court,the P&H HC panel list\n"
        "kabir@adv.in,Adv. Kabir Singh,09812345678,Shimla,HP High Court,the HP HC list\n"
    )
    r = await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin,
                          files={"file": ("states.csv", csv_text.encode(), "text/csv")})
    assert r.json()["added"] == 3

    # The list: mobiles normalised to 10 digits (a landline is dropped), searchable by name/email/mobile.
    page = (await client.get("/api/v1/platform-admin/outreach/contacts", headers=admin, params={"size": 2})).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    by_email = {c["email"]: c for c in (await client.get("/api/v1/platform-admin/outreach/contacts", headers=admin)).json()["items"]}
    assert by_email["arjun@chambers.in"]["mobile"] == "9876543210"
    assert by_email["neha@lawfirm.in"]["mobile"] is None
    assert by_email["kabir@adv.in"]["mobile"] == "9812345678" and by_email["kabir@adv.in"]["sent_at"] is None
    hit = (await client.get("/api/v1/platform-admin/outreach/contacts", headers=admin, params={"q": "98123"})).json()
    assert [c["email"] for c in hit["items"]] == ["kabir@adv.in"]
    assert (await client.get("/api/v1/platform-admin/outreach/contacts", headers=admin, params={"q": "neha"})).json()["total"] == 1

    # Approached: after a send, the row shows when.
    recorder = Recorder()
    async with session_factory() as s:
        await service.update_settings(s, paused=False, daily_limit=1)
        await s.commit()
        assert (await service.send_batch(s, recorder))["sent"] == 1
    sent = (await client.get("/api/v1/platform-admin/outreach/contacts", headers=admin, params={"status": "sent"})).json()
    assert sent["total"] == 1 and sent["items"][0]["email"] == recorder.sent[0].to and sent["items"][0]["sent_at"]

    # Someone asks to be removed: flagged with a note, suppressed, never sent, never re-importable.
    kabir = by_email["kabir@adv.in"]["id"]
    r = await client.post(f"/api/v1/platform-admin/outreach/contacts/{kabir}/removal-request", headers=admin,
                          json={"note": "Phoned on 31/10, asked not to be contacted"})
    assert r.status_code == 200 and r.json()["status"] == "removal_requested" and r.json()["removal_requested_at"]
    assert r.json()["removal_note"].startswith("Phoned")
    async with session_factory() as s:
        await service.update_settings(s, paused=False, daily_limit=50)
        await s.commit()
        await service.send_batch(s, recorder)
    assert "kabir@adv.in" not in [m.to for m in recorder.sent]
    flagged = (await client.get("/api/v1/platform-admin/outreach/contacts", headers=admin, params={"status": "removal_requested"})).json()
    assert [c["email"] for c in flagged["items"]] == ["kabir@adv.in"]
    overview = (await client.get("/api/v1/platform-admin/outreach", headers=admin)).json()
    assert overview["counts"]["removal_requested"] == 1 and overview["suppressed_total"] == 1

    # CSV export carries the same rows and the flag.
    export = await client.get("/api/v1/platform-admin/outreach/contacts.csv", headers=admin)
    assert export.status_code == 200 and export.headers["content-type"].startswith("text/csv")
    assert "kabir@adv.in" in export.text and "removal_requested" in export.text and "9876543210" in export.text

    # Erase: the row is gone, the suppression stays, re-import is refused.
    assert (await client.delete(f"/api/v1/platform-admin/outreach/contacts/{kabir}", headers=admin)).status_code == 204
    assert (await client.delete(f"/api/v1/platform-admin/outreach/contacts/{kabir}", headers=admin)).status_code == 404
    assert (await client.get("/api/v1/platform-admin/outreach/contacts", headers=admin)).json()["total"] == 2
    again = await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin,
                              files={"file": ("again.csv", b"email,source\nkabir@adv.in,Some list\n", "text/csv")})
    assert again.json()["unsubscribed"] == 1 and again.json()["added"] == 0


async def test_daily_limit_never_exceeds_the_configured_ceiling(session_factory) -> None:
    async with session_factory() as s:
        cfg = await service.update_settings(s, paused=False, daily_limit=500)
        assert cfg.daily_limit == 500
        assert await service.sent_today(s, datetime.now(UTC)) == 0


async def test_invitation_names_the_court_group_and_colleagues_and_prefills_the_profile(client: AsyncClient, session_factory, strong_password) -> None:
    from app.modules.groups import official

    admin = await _admin(client, session_factory, strong_password)
    async with session_factory() as s:
        await official.seed(s)
        await s.commit()
    rows = "\n".join(f"adv{i}@lko.law,Adv. Lucknow {i},,Lucknow,\"Allahabad High Court, Lucknow Bench\",the Allahabad HC list" for i in range(7))
    csv_text = "email,name,mobile,city,court,source\n" + rows + "\nsolo@kochi.law,Adv. Solo,,Kochi,Kerala High Court,the Kerala list\n"
    r = await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin, files={"file": ("c.csv", csv_text.encode(), "text/csv")})
    assert r.json()["added"] == 8

    # Five invitees from the court have joined: the next invitation from that court says so and names the group.
    async with session_factory() as s:
        for i in range(5):
            c = await s.scalar(select(OutreachContact).where(OutreachContact.email == f"adv{i}@lko.law"))
            c.status = OutreachStatus.JOINED
        await service.update_settings(s, paused=False, daily_limit=50)
        await s.commit()
        recorder = Recorder()
        report = await service.send_batch(s, recorder)
    assert report["sent"] == 3
    lko = next(m for m in recorder.sent if m.to == "adv5@lko.law")
    assert "Advocates from the Allahabad High Court have already joined from this list." in lko.text
    assert "Allahabad High Court group" in lko.text and "/app/groups/" in lko.text and "/app/groups/" in lko.html
    solo = next(m for m in recorder.sent if m.to == "solo@kochi.law")
    assert "already on VidhiSangh" not in solo.text            # nobody from Kerala has joined yet
    assert "Kerala High Court group" in solo.text                # but the room is ready

    # Signing up with an invited address starts the profile from the list: city and court.
    r = await client.post("/api/v1/auth/register", json={
        "full_name": "Adv. Solo", "email": "solo@kochi.law", "password": strong_password, "accept_terms": True,
        "professional_role": "advocate", "practice_type": "individual"})
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = (await client.get("/api/v1/profiles/me", headers=headers)).json()
    assert me["city"] == "Kochi" and me["headline"] == "Advocate, Kerala High Court"
    overview = (await client.get("/api/v1/platform-admin/outreach", headers=admin)).json()
    assert overview["counts"]["joined"] == 6


async def test_focus_sends_one_bar_at_a_time(client: AsyncClient, session_factory, strong_password) -> None:
    admin = await _admin(client, session_factory, strong_password)
    csv_text = ("email,name,city,court,source\n"
                "a@pryj.law,Adv. A,Prayagraj,Allahabad High Court,the roll\n"
                "b@lko.law,Adv. B,Lucknow,\"Allahabad High Court, Lucknow Bench\",the roll\n"
                "c@pune.law,Adv. C,Pune,\"District Court, Pune\",the roll\n")
    await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin, files={"file": ("f.csv", csv_text.encode(), "text/csv")})
    r = await client.patch("/api/v1/platform-admin/outreach/settings", headers=admin, json={"focus": "Prayagraj", "paused": False, "daily_limit": 50})
    assert r.status_code == 200 and r.json()["focus"] == "Prayagraj" and r.json()["queued_in_focus"] == 1
    recorder = Recorder()
    set_outreach_sender(recorder)
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder))["sent"] == 1
    assert [m.to for m in recorder.sent] == ["a@pryj.law"]
    # The focus matches court names too; nobody else goes out until it is changed or cleared.
    r = await client.post("/api/v1/platform-admin/outreach/send-now", headers=admin)
    assert r.status_code == 409 and "Prayagraj" in r.json()["detail"]
    await client.patch("/api/v1/platform-admin/outreach/settings", headers=admin, json={"focus": "Allahabad High Court"})
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder))["sent"] == 1
    assert recorder.sent[-1].to == "b@lko.law"
    r = await client.patch("/api/v1/platform-admin/outreach/settings", headers=admin, json={"focus": ""})
    assert r.json()["focus"] is None and r.json()["queued_in_focus"] is None
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder))["sent"] == 1
    assert recorder.sent[-1].to == "c@pune.law"


async def test_focus_random_invites_from_every_court(client: AsyncClient, session_factory, strong_password) -> None:
    """`Random` is not a city (11 Nov 2026 the owner typed it and nothing went out): it means the whole queue, in random order."""
    admin = await _admin(client, session_factory, strong_password)
    csv_text = ("email,name,city,court,source\n"
                "a@pryj.law,Adv. A,Prayagraj,Allahabad High Court,the roll\n"
                "b@lko.law,Adv. B,Lucknow,\"Allahabad High Court, Lucknow Bench\",the roll\n"
                "c@pune.law,Adv. C,Pune,\"District Court, Pune\",the roll\n")
    await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin, files={"file": ("f.csv", csv_text.encode(), "text/csv")})
    r = await client.patch("/api/v1/platform-admin/outreach/settings", headers=admin, json={"focus": " random ", "paused": False, "daily_limit": 2})
    assert r.status_code == 200 and r.json()["focus"] == "Random" and r.json()["queued_in_focus"] == 3
    recorder = Recorder()
    set_outreach_sender(recorder)
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder))["sent"] == 2
    assert len({m.to for m in recorder.sent}) == 2 and {m.to for m in recorder.sent} <= {"a@pryj.law", "b@lko.law", "c@pune.law"}
    assert (await client.get("/api/v1/platform-admin/outreach", headers=admin)).json()["queued_in_focus"] == 1
    # Today's number is spent; and with the queue empty the message does not blame the focus.
    r = await client.post("/api/v1/platform-admin/outreach/send-now", headers=admin)
    assert r.status_code == 409 and "tomorrow" in r.json()["detail"]
    await client.patch("/api/v1/platform-admin/outreach/settings", headers=admin, json={"daily_limit": 10})
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder))["sent"] == 1
    r = await client.post("/api/v1/platform-admin/outreach/send-now", headers=admin)
    assert r.status_code == 409 and "upload a CSV" in r.json()["detail"] and "Random" not in r.json()["detail"]


ENGAGEMENT_CSV = (
    "email,name,city,court,source\n"
    "asha@alld.in,Adv. Asha Singh,Prayagraj,Allahabad High Court,the Allahabad roll\n"
    "bharat@alld.in,Adv. Bharat Rao,Prayagraj,Allahabad High Court,the Allahabad roll\n"
    "chitra@alld.in,Adv. Chitra Das,Prayagraj,Allahabad High Court,the Allahabad roll\n"
)


async def test_engagement_click_open_webhook_and_join_through_the_link(client: AsyncClient, session_factory, strong_password, monkeypatch) -> None:
    """Who read the invitation, who clicked, who joined through it; the relay's webhook fills delivery and bounces."""
    from app.core.config import settings

    admin = await _admin(client, session_factory, strong_password)
    r = await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin,
                          files={"file": ("alld.csv", ENGAGEMENT_CSV.encode(), "text/csv")})
    assert r.json()["added"] == 3
    recorder = Recorder()
    async with session_factory() as s:
        await service.update_settings(s, paused=False, daily_limit=10)
        await s.commit()
        assert (await service.send_batch(s, recorder))["sent"] == 3
    by_to = {m.to: m for m in recorder.sent}
    token = {to: m.one_click_url.rsplit("/", 1)[-1] for to, m in by_to.items()}
    asha = by_to["asha@alld.in"]
    # The join link goes through the API with the contact's token; the tracking image carries it too.
    assert f"/api/v1/outreach/j/{token['asha@alld.in']}" in asha.html and f"/api/v1/outreach/j/{token['asha@alld.in']}" in asha.text
    assert f"/api/v1/outreach/o/{token['asha@alld.in']}.gif" in asha.html

    # Opened (image fetched), then clicked (redirects to sign-up carrying the token).
    pixel = await client.get(f"/api/v1/outreach/o/{token['asha@alld.in']}.gif")
    assert pixel.status_code == 200 and pixel.headers["content-type"] == "image/gif" and "no-store" in pixel.headers["cache-control"]
    click = await client.get(f"/api/v1/outreach/j/{token['asha@alld.in']}")
    assert click.status_code == 302
    assert click.headers["location"].endswith(f"/auth/register?invite={token['asha@alld.in']}&utm_source=invitation&utm_medium=email")
    stray = await client.get("/api/v1/outreach/j/not-a-token")
    assert stray.status_code == 302 and "invite=" not in stray.headers["location"]
    # Bharat only clicked: a click counts as an open too.
    assert (await client.get(f"/api/v1/outreach/j/{token['bharat@alld.in']}")).status_code == 302
    async with session_factory() as s:
        a = await s.scalar(select(OutreachContact).where(OutreachContact.email == "asha@alld.in"))
        b = await s.scalar(select(OutreachContact).where(OutreachContact.email == "bharat@alld.in"))
        assert a.opened_at and a.clicked_at and b.opened_at and b.clicked_at

    # The relay webhook: 404 until a secret is configured, and with the wrong one.
    assert (await client.post("/api/v1/outreach/events/x", json={"event": "delivered", "email": "asha@alld.in"})).status_code == 404
    monkeypatch.setattr(settings, "OUTREACH_WEBHOOK_SECRET", "s3cret")
    assert (await client.post("/api/v1/outreach/events/wrong", json={"event": "delivered", "email": "asha@alld.in"})).status_code == 404
    events = [
        {"event": "delivered", "email": "asha@alld.in", "tag": "invitation"},
        {"event": "delivered", "email": "Bharat@alld.in"},
        {"event": "hard_bounce", "email": "bharat@alld.in", "reason": "550 user unknown"},
        {"event": "spam", "email": "chitra@alld.in"},
        {"event": "delivered", "email": "stranger@elsewhere.in"},  # never invited: ignored
        {"event": "weird", "email": "asha@alld.in"},
    ]
    assert (await client.post("/api/v1/outreach/events/s3cret", json=events)).status_code == 204
    assert (await client.post("/api/v1/outreach/events/s3cret", json={"event": "opened", "email": "asha@alld.in"})).status_code == 204
    assert (await client.post("/api/v1/outreach/events/s3cret", content=b"not json", headers={"content-type": "application/json"})).status_code == 400
    async with session_factory() as s:
        a = await s.scalar(select(OutreachContact).where(OutreachContact.email == "asha@alld.in"))
        b = await s.scalar(select(OutreachContact).where(OutreachContact.email == "bharat@alld.in"))
        c = await s.scalar(select(OutreachContact).where(OutreachContact.email == "chitra@alld.in"))
        assert a.delivered_at and a.status == OutreachStatus.SENT
        assert b.delivered_at and b.status == OutreachStatus.BOUNCED and "550" in b.last_error
        assert c.complained_at and c.status == OutreachStatus.UNSUBSCRIBED and c.unsubscribed_at
        assert await service._suppressed(s, "bharat@alld.in") and await service._suppressed(s, "chitra@alld.in")

    # Asha signs up through the link with a different address: the join is still hers.
    r = await client.post("/api/v1/auth/register", json={
        "organisation_name": "Asha", "full_name": "Asha Singh", "email": "asha.personal@gmail.com", "password": strong_password,
        "accept_terms": True, "practice_type": "individual", "invite_token": token["asha@alld.in"]})
    assert r.status_code == 201, r.text
    async with session_factory() as s:
        a = await s.scalar(select(OutreachContact).where(OutreachContact.email == "asha@alld.in"))
        assert a.status == OutreachStatus.JOINED and a.joined_user_id is not None
    # An unknown token at sign-up is ignored.
    r = await client.post("/api/v1/auth/register", json={
        "organisation_name": "Nobody", "full_name": "No Body", "email": "nobody@x.in", "password": strong_password,
        "accept_terms": True, "practice_type": "individual", "invite_token": "nope"})
    assert r.status_code == 201

    overview = (await client.get("/api/v1/platform-admin/outreach", headers=admin)).json()
    assert overview["webhook_configured"] is True
    total = overview["funnel"]["total"]
    assert total == {"sent": 3, "delivered": 2, "opened": 2, "clicked": 2, "joined": 1, "joined_via_email": 1,
                     "bounced": 1, "complained": 1, "unsubscribed": 1}
    [day] = overview["funnel"]["by_day"]
    assert day["sent"] == 3 and day["clicked"] == 2 and day["joined"] == 1 and len(day["day"]) == 10
    [court] = overview["funnel"]["by_court"]
    assert court["court"] == "Allahabad High Court" and court["sent"] == 3 and court["joined"] == 1

    rows = (await client.get("/api/v1/platform-admin/outreach/contacts", headers=admin, params={"q": "asha@alld"})).json()["items"]
    assert rows[0]["clicked_at"] and rows[0]["opened_at"] and rows[0]["delivered_at"] and rows[0]["complained_at"] is None
    csv_text = (await client.get("/api/v1/platform-admin/outreach/contacts.csv", headers=admin)).text
    assert csv_text.splitlines()[0].startswith("email,name,mobile,city,court,source,status,sent_at,delivered_at,opened_at,clicked_at")


async def test_the_join_link_prefills_sign_up_for_the_invitee_only_while_the_invitation_is_open(
    client: AsyncClient, session_factory, strong_password,
) -> None:
    """22 Nov 2026: half of the people who clicked never finished the form, so the sign-up page now
    prefills name, email and court from the invitation token (which only the invitee holds)."""
    admin = await _admin(client, session_factory, strong_password)
    csv_text = ("email,name,city,court,source\n"
                "rao@pryj.law,Adv. Rao,Prayagraj,Allahabad High Court,the roll\n")
    await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin, files={"file": ("f.csv", csv_text.encode(), "text/csv")})
    async with session_factory() as s:
        contact = await s.scalar(select(OutreachContact).where(OutreachContact.email == "rao@pryj.law"))
        token = contact.token
    # Not sent yet: nothing to prefill (the link has not been emailed to anyone).
    assert (await client.get(f"/api/v1/outreach/invite/{token}")).status_code == 404
    await client.patch("/api/v1/platform-admin/outreach/settings", headers=admin, json={"paused": False, "daily_limit": 5})
    recorder = Recorder()
    set_outreach_sender(recorder)
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder))["sent"] == 1
    r = await client.get(f"/api/v1/outreach/invite/{token}")
    assert r.status_code == 200 and r.headers["cache-control"].startswith("no-store")
    assert r.json() == {"name": "Adv. Rao", "email": "rao@pryj.law", "court": "Allahabad High Court", "city": "Prayagraj", "colleagues": 0}
    assert (await client.get("/api/v1/outreach/invite/not-a-token")).status_code == 404
    # Once they have joined (or unsubscribed) the link stops answering with their details.
    r = await client.post("/api/v1/auth/register", json={
        "full_name": "Adv. Rao", "email": "rao@pryj.law", "password": strong_password, "accept_terms": True,
        "professional_role": "advocate", "practice_type": "individual", "invite_token": token})
    assert r.status_code == 201, r.text
    assert (await client.get(f"/api/v1/outreach/invite/{token}")).status_code == 404


async def test_focus_list_works_the_courts_in_order(client: AsyncClient, session_factory, strong_password) -> None:
    """22 Nov 2026: "Allahabad, Madhya Pradesh" sends to Allahabad until it runs out, then Madhya Pradesh."""
    admin = await _admin(client, session_factory, strong_password)
    csv_text = ("email,name,city,court,source\n"
                "a@pryj.law,Adv. A,Prayagraj,Allahabad High Court,the roll\n"
                "m@jbp.law,Adv. M,Jabalpur,Madhya Pradesh High Court,the roll\n"
                "p@pune.law,Adv. P,Pune,\"District Court, Pune\",the roll\n")
    await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin, files={"file": ("f.csv", csv_text.encode(), "text/csv")})
    r = await client.patch("/api/v1/platform-admin/outreach/settings", headers=admin,
                           json={"focus": "Allahabad, Madhya Pradesh", "paused": False, "daily_limit": 1})
    assert r.json()["focus"] == "Allahabad, Madhya Pradesh" and r.json()["active_focus"] == "Allahabad" and r.json()["queued_in_focus"] == 1
    recorder = Recorder()
    set_outreach_sender(recorder)
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder, now=datetime(2026, 11, 23, 5, tzinfo=UTC)))["sent"] == 1
    assert recorder.sent[-1].to == "a@pryj.law"
    r = await client.get("/api/v1/platform-admin/outreach", headers=admin)
    assert r.json()["active_focus"] == "Madhya Pradesh" and r.json()["queued_in_focus"] == 1
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder, now=datetime(2026, 11, 24, 5, tzinfo=UTC)))["sent"] == 1
    assert recorder.sent[-1].to == "m@jbp.law"
    r = await client.get("/api/v1/platform-admin/outreach", headers=admin)
    assert r.json()["active_focus"] == "Madhya Pradesh" and r.json()["queued_in_focus"] == 0  # exhausted: nothing else goes out
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder, now=datetime(2026, 11, 25, 5, tzinfo=UTC)))["sent"] == 0


async def test_one_reminder_a_week_later_to_those_who_opened_but_did_not_click(
    client: AsyncClient, session_factory, strong_password,
) -> None:
    admin = await _admin(client, session_factory, strong_password)
    csv_text = ("email,name,city,court,source\n"
                "opened@x.law,Adv. Opened,Prayagraj,Allahabad High Court,the roll\n"
                "clicked@x.law,Adv. Clicked,Prayagraj,Allahabad High Court,the roll\n"
                "unread@x.law,Adv. Unread,Prayagraj,Allahabad High Court,the roll\n")
    await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin, files={"file": ("f.csv", csv_text.encode(), "text/csv")})
    await client.patch("/api/v1/platform-admin/outreach/settings", headers=admin, json={"paused": False, "daily_limit": 10})
    recorder = Recorder()
    set_outreach_sender(recorder)
    sent_day = datetime(2026, 11, 10, 5, tzinfo=UTC)
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder, now=sent_day))["sent"] == 3
        tokens = {c.email: c.token for c in await s.scalars(select(OutreachContact))}
    # Two opened; one of them clicked.
    await client.get(f"/api/v1/outreach/o/{tokens['opened@x.law']}.gif")
    await client.get(f"/api/v1/outreach/j/{tokens['clicked@x.law']}", follow_redirects=False)
    recorder.sent.clear()
    async with session_factory() as s:
        assert await service.send_reminders(s, recorder, now=sent_day + timedelta(days=3)) == {"sent": 0, "skipped": 0, "bounced": 0, "failed": 0}
        assert await service.send_reminders(s, recorder, now=sent_day + timedelta(days=8)) == {"sent": 1, "skipped": 0, "bounced": 0, "failed": 0}
    assert [m.to for m in recorder.sent] == ["opened@x.law"]
    m = recorder.sent[0]
    assert m.subject.startswith("A reminder about VidhiSangh") and "A week ago I invited you" in m.text and tokens["opened@x.law"] in m.text
    assert "Unsubscribe:" in m.text and m.one_click_url.endswith(tokens["opened@x.law"])
    async with session_factory() as s:
        # Never twice, and it counts against the day's number.
        assert (await service.send_reminders(s, recorder, now=sent_day + timedelta(days=9)))["sent"] == 0
        assert await service.sent_today(s, sent_day + timedelta(days=8)) == 1
        rows = (await s.scalars(select(OutreachFollowUp))).all()
        assert len(rows) == 1 and rows[0].kind == "reminder" and rows[0].channel == "email"
    # The contacts list and CSV still work, and the warm list shows the clicker as a lead.
    r = await client.get("/api/v1/platform-admin/outreach/warm", headers=admin)
    assert r.status_code == 200
    leads = r.json()["leads"]
    assert [l["email"] for l in leads] == ["clicked@x.law"] and leads[0]["followups"] == [] and "Clicked" in leads[0]["draft"]


async def test_personal_notes_by_email_or_a_whatsapp_link_from_the_warm_list(
    client: AsyncClient, session_factory, strong_password,
) -> None:
    admin = await _admin(client, session_factory, strong_password)
    csv_text = ("email,name,mobile,city,court,source\n"
                "lead@x.law,Adv. Lead,9876543210,Prayagraj,Allahabad High Court,the roll\n"
                "member@x.law,Adv. Member,,Prayagraj,Allahabad High Court,the roll\n")
    await client.post("/api/v1/platform-admin/outreach/contacts", headers=admin, files={"file": ("f.csv", csv_text.encode(), "text/csv")})
    await client.patch("/api/v1/platform-admin/outreach/settings", headers=admin, json={"paused": False, "daily_limit": 10})
    recorder = Recorder()
    set_outreach_sender(recorder)
    async with session_factory() as s:
        assert (await service.send_batch(s, recorder))["sent"] == 2
        tokens = {c.email: (c.token, str(c.id)) for c in await s.scalars(select(OutreachContact))}
    await client.get(f"/api/v1/outreach/j/{tokens['lead@x.law'][0]}", follow_redirects=False)
    r = await client.post("/api/v1/auth/register", json={
        "full_name": "Adv. Member", "email": "member@x.law", "password": strong_password, "accept_terms": True,
        "professional_role": "advocate", "practice_type": "individual", "invite_token": tokens["member@x.law"][0]})
    assert r.status_code == 201, r.text
    warm = (await client.get("/api/v1/platform-admin/outreach/warm", headers=admin)).json()
    assert [l["email"] for l in warm["leads"]] == ["lead@x.law"] and warm["leads"][0]["phone"] == "9876543210"
    assert [l["email"] for l in warm["joined"]] == ["member@x.law"] and "thank you for joining" in warm["joined"][0]["draft"]
    recorder.sent.clear()
    lead_id, member_id = tokens["lead@x.law"][1], tokens["member@x.law"][1]
    r = await client.post(f"/api/v1/platform-admin/outreach/contacts/{lead_id}/message", headers=admin,
                          json={"channel": "email", "note": "Lead, I noticed you reached the sign-up page.\n\nReply if something stopped you."})
    assert r.status_code == 200 and r.json()["sent"] is True
    m = recorder.sent[-1]
    assert m.to == "lead@x.law" and m.subject == "A note from Davendra Singh, VidhiSangh" and "Dear Adv. Lead," in m.text
    assert "I noticed you reached the sign-up page" in m.html and "/api/v1/outreach/j/" in m.text and "Unsubscribe:" in m.text
    r = await client.post(f"/api/v1/platform-admin/outreach/contacts/{lead_id}/message", headers=admin,
                          json={"channel": "whatsapp", "note": "Lead, this is Davendra from VidhiSangh: can I help you join?"})
    assert r.status_code == 200 and r.json()["whatsapp_url"].startswith("https://wa.me/919876543210?text=Lead%2C%20this%20is")
    r = await client.post(f"/api/v1/platform-admin/outreach/contacts/{member_id}/message", headers=admin, json={"channel": "whatsapp", "note": "hi"})
    assert r.status_code == 400 and "No mobile number" in r.json()["detail"]
    r = await client.post(f"/api/v1/platform-admin/outreach/contacts/{member_id}/message", headers=admin, json={"channel": "email", "note": "Welcome aboard."})
    assert r.status_code == 200 and "/auth/login" in recorder.sent[-1].text  # a member gets a sign-in button, not a join link
    warm = (await client.get("/api/v1/platform-admin/outreach/warm", headers=admin)).json()
    assert [f["channel"] for f in warm["leads"][0]["followups"]] == ["email", "whatsapp"]
    assert [f["kind"] for f in warm["joined"][0]["followups"]] == ["personal"]
    # Personal emails count against the day's number like invitations.
    async with session_factory() as s:
        assert await service.sent_today(s) == 4
