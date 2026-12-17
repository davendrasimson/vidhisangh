"""Connection requests reach the recipient by email with a one-tap Accept link, and by a push
that names the requester; the Daily brief carries the waiting requests too."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.push import set_push_sender
from app.modules.identity.models import User
from app.modules.network import connection_mail
from app.modules.network.models import Connection, ConnectionStatus
from app.modules.notifications.models import Notification, NotificationType
from tests.test_daily_brief import MailRecorder
from tests.test_push import TOKEN, Recorder

pytestmark = pytest.mark.asyncio
API = "/api/v1"


async def _member(client: AsyncClient, pw: str, email: str, name: str) -> tuple[dict, str]:
    r = await client.post(f"{API}/auth/register", json={"organisation_name": f"{name} chambers", "full_name": name,
                                                         "email": email, "password": pw, "accept_terms": True})
    assert r.status_code == 201, r.text
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return h, (await client.get(f"{API}/auth/me", headers=h)).json()["id"]


async def _request(client: AsyncClient, from_h: dict, to_id: str, message: str | None = None) -> str:
    r = await client.post(f"{API}/network/connections/{to_id}", headers=from_h, json={"message": message})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_request_gets_a_token_and_a_push_naming_the_requester(client: AsyncClient, strong_password, session_factory) -> None:
    push = Recorder()
    set_push_sender(push)
    try:
        asha, asha_id = await _member(client, strong_password, "asha@example.net", "Asha Verma")
        _, rohan_id = await _member(client, strong_password, "rohan@example.net", "Rohan Das")
        rohan_h = (await client.post(f"{API}/auth/login", json={"email": "rohan@example.net", "password": strong_password})).json()
        rohan = {"Authorization": f"Bearer {rohan_h['access_token']}"}
        assert (await client.post(f"{API}/notifications/devices", headers=rohan,
                                  json={"token": TOKEN, "platform": "android"})).status_code in (200, 201, 204)
        conn_id = await _request(client, asha, rohan_id, "Let's connect.")
    finally:
        set_push_sender(None, active=False)
    async with session_factory() as s:
        conn = await s.get(Connection, __import__("uuid").UUID(conn_id))
        assert conn.accept_token and len(conn.accept_token) >= 32 and conn.notified_at is None
    assert [(m.title, m.body) for _, m in push.sent] == [("Asha Verma wants to connect", "Tap to see the request and accept.")]


async def test_recipient_is_emailed_once_with_an_accept_link_that_connects(client: AsyncClient, strong_password, session_factory) -> None:
    asha, asha_id = await _member(client, strong_password, "asha@example.net", "Asha Verma")
    bela, bela_id = await _member(client, strong_password, "bela@example.net", "Bela Rao")
    _, rohan_id = await _member(client, strong_password, "rohan@example.net", "Rohan Das")
    await _request(client, asha, rohan_id, "We met at the Allahabad bar room.")
    await _request(client, bela, rohan_id)

    mail = MailRecorder()
    async with session_factory() as s:
        assert await connection_mail.send_pending(s, mail, dry_run=True) == {"emails": 1, "requests": 2, "failed": 0, "skipped": 0}
        assert await connection_mail.send_pending(s, mail) == {"emails": 1, "requests": 2, "failed": 0, "skipped": 0}
        assert await connection_mail.send_pending(s, mail) == {"emails": 0, "requests": 0, "failed": 0, "skipped": 0}
        await s.commit()
        tokens = {c.requester_id: c.accept_token for c in await s.scalars(select(Connection))}
        assert all(tokens.values()) and all(c.notified_at for c in await s.scalars(select(Connection)))
    assert len(mail.messages) == 1
    m = mail.messages[0]
    assert m.to_email == "rohan@example.net"
    assert m.subject in ("Asha Verma and 1 other want to connect with you on VidhiSangh",
                         "Bela Rao and 1 other want to connect with you on VidhiSangh")
    assert "Hello Rohan," in m.body and "We met at the Allahabad bar room." in m.body
    assert "Accept Asha" in m.body and "Accept Bela" in m.body and "See all requests" in m.body
    import uuid as _uuid
    asha_token = tokens[_uuid.UUID(asha_id)]
    assert f"https://vidhisangh.com/connect/{asha_token}" in m.html

    # The link: GET shows who is asking, only the POST accepts; the requester is told; the link is then spent.
    view = await client.get(f"{API}/network/connect/{asha_token}")
    assert view.status_code == 200, view.text
    assert view.json()["requester_name"] == "Asha Verma" and view.json()["status"] == "pending"
    assert view.json()["addressee_first_name"] == "Rohan" and view.json()["message"] == "We met at the Allahabad bar room."
    async with session_factory() as s:
        assert (await s.scalar(select(Connection).where(Connection.requester_id == _uuid.UUID(asha_id)))).status == ConnectionStatus.PENDING
    done = await client.post(f"{API}/network/connect/{asha_token}/accept")
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "accepted"
    assert (await client.get(f"{API}/network/connect/{asha_token}")).status_code == 404
    assert (await client.post(f"{API}/network/connect/{asha_token}/accept")).status_code == 404
    assert (await client.post(f"{API}/network/connect/not-a-token/accept")).status_code == 404
    listed = await client.get(f"{API}/network/connections?status=accepted", headers=asha)
    assert [c["addressee_id"] for c in listed.json()] == [rohan_id]
    async with session_factory() as s:
        told = await s.scalar(select(Notification).where(Notification.type == NotificationType.CONNECTION_ACCEPTED))
        assert told is not None and str(told.user_id) == asha_id and "Rohan Das accepted" in told.message
        bela_conn = await s.scalar(select(Connection).where(Connection.requester_id == _uuid.UUID(bela_id)))
        assert bela_conn.status == ConnectionStatus.PENDING and bela_conn.accept_token  # untouched


async def test_in_app_answer_spends_the_link_and_email_off_members_are_skipped(client: AsyncClient, strong_password, session_factory) -> None:
    asha, _ = await _member(client, strong_password, "asha@example.net", "Asha Verma")
    rohan, rohan_id = await _member(client, strong_password, "rohan@example.net", "Rohan Das")
    assert (await client.put(f"{API}/notifications/preferences/email", headers=rohan, json={"enabled": False})).status_code == 200
    await _request(client, asha, rohan_id)
    mail = MailRecorder()
    async with session_factory() as s:
        assert await connection_mail.send_pending(s, mail) == {"emails": 0, "requests": 0, "failed": 0, "skipped": 1}
        await s.commit()
        token = (await s.scalar(select(Connection))).accept_token
        assert (await s.scalar(select(Connection))).notified_at is not None  # not asked again next run
    assert mail.messages == []
    req = (await client.get(f"{API}/network/connections/requests", headers=rohan)).json()[0]
    assert (await client.post(f"{API}/network/connections/{req['id']}/decline", headers=rohan)).status_code == 200
    assert (await client.get(f"{API}/network/connect/{token}")).status_code == 404


async def test_smtp_failure_leaves_the_request_for_the_next_run(client: AsyncClient, strong_password, session_factory) -> None:
    asha, _ = await _member(client, strong_password, "asha@example.net", "Asha Verma")
    _, rohan_id = await _member(client, strong_password, "rohan@example.net", "Rohan Das")
    await _request(client, asha, rohan_id)
    async with session_factory() as s:
        assert await connection_mail.send_pending(s, MailRecorder(fail=True)) == {"emails": 0, "requests": 0, "failed": 1, "skipped": 0}
        await s.commit()
        assert (await s.scalar(select(Connection))).notified_at is None
        ok = MailRecorder()
        assert await connection_mail.send_pending(s, ok) == {"emails": 1, "requests": 1, "failed": 0, "skipped": 0}
        await s.commit()
    assert ok.messages[0].subject == "Asha Verma wants to connect with you on VidhiSangh"
    assert "Accept: https://vidhisangh.com/connect/" in ok.messages[0].body and "Accept Asha" not in ok.messages[0].body  # one request: the button is just "Accept"


async def test_brief_carries_the_waiting_requests(client: AsyncClient, strong_password, session_factory) -> None:
    asha, _ = await _member(client, strong_password, "asha@example.net", "Asha Verma")
    _, rohan_id = await _member(client, strong_password, "rohan@example.net", "Rohan Das")
    await _request(client, asha, rohan_id)
    async with session_factory() as s:
        rohan = await s.scalar(select(User).where(User.email == "rohan@example.net"))
        waiting = await connection_mail.pending_for(s, rohan.id)
        assert [w.name for w in waiting] == ["Asha Verma"]
        text, html = connection_mail.brief_block(rohan.full_name, waiting, len(waiting))
        assert text.startswith("1 ADVOCATE WANTS TO CONNECT WITH YOU") and "Asha Verma" in text
        assert "/connect/" in html and ">Accept<" in html
        assert connection_mail.push_suffix(await connection_mail.pending_count(s, rohan.id)) == " · 1 connection request waiting"
        assert connection_mail.push_suffix(0) == ""
        await s.commit()
