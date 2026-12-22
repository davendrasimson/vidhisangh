"""Support-ticket and platform-operator workflow tests."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.modules.identity.models import User

pytestmark = pytest.mark.asyncio
API = "/api/v1"


async def _register(client: AsyncClient, org: str, email: str, password: str) -> dict[str, str]:
    response = await client.post(
        f"{API}/auth/register",
        json={
            "organisation_name": org,
            "full_name": email.split("@")[0].title(),
            "email": email,
            "password": password,
            "accept_terms": True,
        },
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def _login(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    response = await client.post(f"{API}/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_ticket_and_platform_moderation(
    client: AsyncClient, strong_password: str, session_factory: async_sessionmaker
) -> None:
    admin_headers = await _register(client, "Operator", "owner@platform.co", strong_password)
    member_headers = await _register(client, "Client Firm", "member@client.co", strong_password)

    created = await client.post(
        f"{API}/support/tickets",
        headers=member_headers,
        json={
            "subject": "Unable to find a filing",
            "description": "The filing is missing from my matter.",
            "category": "data_issue",
            "priority": "high",
            "page_url": "https://vidhisangh.com/app/matters",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["ticket_number"].startswith("VS-")
    assert (
        await client.get(f"{API}/platform-admin/overview", headers=member_headers)
    ).status_code == 403

    async with session_factory() as session:
        owner = await session.scalar(select(User).where(User.email == "owner@platform.co"))
        assert owner is not None
        owner.is_superuser = True
        await session.commit()
    admin_headers = await _login(client, "owner@platform.co", strong_password)

    overview = await client.get(f"{API}/platform-admin/overview", headers=admin_headers)
    assert overview.status_code == 200, overview.text
    assert overview.json()["tickets_open"] == 1
    tickets = (await client.get(f"{API}/platform-admin/tickets", headers=admin_headers)).json()
    ticket_id = tickets[0]["id"]
    answered = await client.patch(
        f"{API}/platform-admin/tickets/{ticket_id}",
        headers=admin_headers,
        json={
            "status": "waiting_on_user",
            "assign_to_me": True,
            "response": "Please share the matter number so we can trace it.",
        },
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["messages"][0]["is_staff"] is True

    users = (
        await client.get(
            f"{API}/platform-admin/users", headers=admin_headers, params={"q": "member@client.co"}
        )
    ).json()
    member = users[0]
    blocked = await client.patch(
        f"{API}/platform-admin/users/{member['id']}/status",
        headers=admin_headers,
        json={
            "active": False,
            "reason": "Temporary block requested by the client firm owner.",
        },
    )
    assert blocked.status_code == 200, blocked.text
    assert blocked.json()["is_active"] is False
    restored = await client.patch(
        f"{API}/platform-admin/users/{member['id']}/status",
        headers=admin_headers,
        json={
            "active": True,
            "reason": "Identity review completed.",
        },
    )
    assert restored.json()["is_active"] is True
    member_headers = await _login(client, "member@client.co", strong_password)

    post = await client.post(
        f"{API}/network/posts",
        headers=member_headers,
        json={"content": "A network post that needs moderator review."},
    )
    assert post.status_code == 201, post.text
    post_id = post.json()["id"]
    report = await client.post(
        f"{API}/network/posts/{post_id}/report",
        headers=admin_headers,
        json={"category": "misinformation", "reason": "The legal claim needs verification."},
    )
    assert report.status_code == 201, report.text
    reported_ticket = next(
        row
        for row in (await client.get(f"{API}/platform-admin/tickets", headers=admin_headers)).json()
        if row["reported_post_id"] == post_id
    )
    assert reported_ticket["reported_user_id"] == member["id"]
    assert reported_ticket["report_context"]["content"] == post.json()["content"]

    restricted = await client.patch(
        f"{API}/platform-admin/users/{member['id']}/posting-restriction",
        headers=admin_headers,
        json={"days": 7, "reason": f"Review under {reported_ticket['ticket_number']}"},
    )
    assert restricted.status_code == 200, restricted.text
    assert restricted.json()["posting_restricted_until"] is not None
    rejected_post = await client.post(
        f"{API}/network/posts", headers=member_headers, json={"content": "Blocked post"}
    )
    assert rejected_post.status_code == 403, rejected_post.text
    removed = await client.post(
        f"{API}/platform-admin/posts/{post_id}/remove",
        headers=admin_headers,
        json={"reason": f"Confirmed under {reported_ticket['ticket_number']}"},
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["deleted_at"] is not None

    actions = (await client.get(f"{API}/platform-admin/actions", headers=admin_headers)).json()
    assert {row["action"] for row in actions} >= {
        "member.blocked",
        "member.restored",
        "member.posting_restricted",
        "post.removed",
        "ticket.updated",
    }


async def test_registration_growth_by_day_week_month_in_india_time(
    client: AsyncClient, strong_password: str, session_factory: async_sessionmaker
) -> None:
    """Admin growth view: buckets in IST, comparisons, method/role breakdowns; admins only."""
    from datetime import UTC, datetime

    from app.modules.support.growth import registration_growth
    from app.modules.tenancy.models import Tenant

    await _register(client, "Operator", "op@platform.co", strong_password)
    for i in range(3):
        await _register(client, f"Firm {i}", f"m{i}@firm.co", strong_password)
    member = await _login(client, "m0@firm.co", strong_password)
    assert (await client.get(f"{API}/platform-admin/growth", headers=member)).status_code == 403

    # Fixed clock: Wed 15 Oct 2026, 10:00 IST. m0 joined 00:30 IST today (still 14 Oct in UTC),
    # m1 last week, m2 two months ago.
    when = {
        "m0@firm.co": datetime(2026, 10, 14, 19, 0, tzinfo=UTC),
        "m1@firm.co": datetime(2026, 10, 8, 6, 0, tzinfo=UTC),
        "m2@firm.co": datetime(2026, 8, 20, 6, 0, tzinfo=UTC),
    }
    async with session_factory() as session:
        for user in (await session.scalars(select(User))).all():
            if user.email == "op@platform.co":
                user.is_superuser = True
            elif user.email in when:
                user.created_at = when[user.email]
                (await session.get(Tenant, user.tenant_id)).created_at = when[user.email]
        await session.commit()
        growth = await registration_growth(session, now=datetime(2026, 10, 15, 4, 30, tzinfo=UTC))

    assert growth["total_members"] == 3 and growth["self_signups"] == 3
    k = growth["kpis"]
    assert (k["today"], k["yesterday"], k["this_week"], k["last_week"]) == (1, 0, 1, 1)
    assert (k["this_month"], k["last_month"]) == (2, 0)
    assert growth["daily"][-1] == {"start": "2026-10-15", "label": "15 Oct", "count": 1, "cumulative": 3}
    assert len(growth["daily"]) == 30 and len(growth["weekly"]) == 12 and len(growth["monthly"]) == 12
    assert [m["count"] for m in growth["monthly"][-3:]] == [1, 0, 2]  # Aug, Sep, Oct
    assert growth["monthly"][0]["cumulative"] == 0
    assert growth["by_method"] == [{"key": "email", "label": "Email", "count": 3}]
    assert growth["next_milestone"] == 10 and growth["days_since_last"] == 0
    assert growth["recent"][0]["name"] == "M0"

    admin = await _login(client, "op@platform.co", strong_password)
    live = await client.get(f"{API}/platform-admin/growth", headers=admin)
    assert live.status_code == 200 and live.json()["total_members"] == 3


async def test_activation_funnel_counts_where_new_members_stop(
    client: AsyncClient, strong_password: str, session_factory: async_sessionmaker
) -> None:
    """After sign-up: confirmed, came back, photo + courts, a connection, a post; own sign-ups of the
    last 30 / 90 days only."""
    from datetime import UTC, datetime, timedelta

    from app.modules.network.models import Connection, ConnectionStatus
    from app.modules.profile.models import ProfessionalProfile
    from app.modules.support.growth import registration_growth
    from app.modules.tenancy.models import Tenant

    active = await _register(client, "Active", "active@firm.co", strong_password)
    await _register(client, "Quiet", "quiet@firm.co", strong_password)
    await _register(client, "Old", "old@firm.co", strong_password)
    assert (await client.post(f"{API}/network/posts", headers=active, json={"content": "Hello, colleagues"})).status_code == 201
    now = datetime.now(UTC)
    async with session_factory() as session:
        users = {u.email: u for u in (await session.scalars(select(User))).all()}
        a, q, old = users["active@firm.co"], users["quiet@firm.co"], users["old@firm.co"]
        a.is_email_verified, a.avatar_url = True, "/media/a.jpg"
        a.created_at = now - timedelta(days=3)
        a.last_login_at = now
        q.is_email_verified = False
        q.created_at = now - timedelta(days=2)
        old.is_email_verified = True
        old.created_at = now - timedelta(days=45)
        q.last_login_at, old.last_login_at = q.created_at, old.created_at  # never came back
        for u in (a, q, old):
            (await session.get(Tenant, u.tenant_id)).created_at = u.created_at
        session.add(ProfessionalProfile(tenant_id=a.tenant_id, user_id=a.id, professional_role="advocate", courts=["Allahabad High Court"]))
        session.add(Connection(requester_id=a.id, addressee_id=old.id, status=ConnectionStatus.ACCEPTED))
        await session.commit()
        growth = await registration_growth(session, now=now)

    def counts(rows):
        return {r["step"]: r["count"] for r in rows}

    assert counts(growth["activation"]["last_30_days"]) == {
        "joined": 2, "confirmed": 1, "returned": 1, "profile": 1, "connected": 1, "posted": 1}
    assert counts(growth["activation"]["last_90_days"]) == {
        "joined": 3, "confirmed": 2, "returned": 1, "profile": 1, "connected": 2, "posted": 1}


async def test_admin_approves_a_bar_verification_and_the_member_gets_the_badge(
    client: AsyncClient, strong_password: str, session_factory: async_sessionmaker
) -> None:
    from app.modules.network.models import NetworkIdentity
    from app.modules.notifications.models import Notification, NotificationType

    await _register(client, "Operator", "owner@platform.co", strong_password)
    member = await _register(client, "Rao Chambers", "rao@client.co", strong_password)
    # The member is listed in the network (an identity exists) and asks for the badge.
    assert (await client.get(f"{API}/network/me/identity", headers=member)).status_code == 200
    asked = await client.post(f"{API}/profiles/me/verification", headers=member,
                              json={"enrollment_number": "UP 1234/2010", "bar_council": "Bar Council of Uttar Pradesh"})
    assert asked.status_code == 201, asked.text
    assert (await client.get(f"{API}/platform-admin/verifications", headers=member)).status_code == 403

    async with session_factory() as session:
        owner = await session.scalar(select(User).where(User.email == "owner@platform.co"))
        owner.is_superuser = True
        await session.commit()
    admin = await _login(client, "owner@platform.co", strong_password)
    pending = (await client.get(f"{API}/platform-admin/verifications", headers=admin)).json()
    assert [(p["email"], p["enrollment_number"], p["status"]) for p in pending] == [("rao@client.co", "UP 1234/2010", "pending")]

    done = await client.post(f"{API}/platform-admin/verifications/{pending[0]['id']}/review", headers=admin,
                             json={"approve": True, "notes": "Enrolment checked on the BCI roll."})
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "verified" and done.json()["reviewed_at"]
    assert (await client.get(f"{API}/platform-admin/verifications", headers=admin)).json() == []
    again = await client.post(f"{API}/platform-admin/verifications/{pending[0]['id']}/review", headers=admin, json={"approve": False})
    assert again.status_code == 422

    me = (await client.get(f"{API}/profiles/me", headers=member)).json()
    assert me["verification_status"] == "verified"
    assert (await client.get(f"{API}/network/me/identity", headers=member)).json()["is_verified"] is True
    async with session_factory() as session:
        rao = await session.scalar(select(User).where(User.email == "rao@client.co"))
        identity = await session.scalar(select(NetworkIdentity).where(NetworkIdentity.user_id == rao.id))
        assert identity.is_verified is True
        told = await session.scalar(select(Notification).where(Notification.type == NotificationType.VERIFICATION_REVIEWED))
        assert told is not None and "is verified" in told.message and told.link == "/app/profile"
    actions = (await client.get(f"{API}/platform-admin/actions", headers=admin)).json()
    assert actions[0]["action"] == "verification.approved" and actions[0]["reason"] == "Enrolment checked on the BCI roll."
