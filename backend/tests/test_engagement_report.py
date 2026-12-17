"""Weekly engagement report: the numbers, this week against last, and the mail to the owner."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from app.modules.identity.models import User
from app.modules.network.models import Post
from app.modules.support import engagement

API = "/api/v1"


async def _member(client, password, email, name):
    r = await client.post(f"{API}/auth/register", json={
        "full_name": name, "practice_type": "individual", "password": password,
        "accept_terms": True, "email": email, "professional_role": "advocate"})
    assert r.status_code == 201, r.text
    return r.json(), {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_report_counts_this_week_against_last_and_mails_the_owner(client, session_factory, strong_password):
    _, asha = await _member(client, strong_password, "asha@example.net", "Asha Singh")
    _, bharat = await _member(client, strong_password, "bharat@example.net", "Bharat Rao")
    for h in (asha, bharat):  # both confirmed, so they can publish
        async with session_factory() as s:
            await s.execute(update(User).values(is_email_verified=True))
            await s.commit()
    assert (await client.post(f"{API}/network/posts", headers=asha, json={"content": "First post"})).status_code == 201
    me = (await client.get(f"{API}/auth/me", headers=bharat)).json()
    assert (await client.post(f"{API}/network/connections/{me['id']}", headers=asha, json={})).status_code == 201
    # One post is a week old: it belongs to last week.
    async with session_factory() as s:
        old = Post(author_id=(await s.scalar(select(User.id).where(User.email == "bharat@example.net"))),
                   author_name="Bharat Rao", content="Older", created_at=datetime.now(UTC) - timedelta(days=9))
        s.add(old)
        await s.commit()

    async with session_factory() as s:
        stats = await engagement.compute(s)
    t, w, p = stats["totals"], stats["this_week"], stats["last_week"]
    assert t["members"] == 2 and t["confirmed"] == 2 and t["ever_in"] == 2 and t["with_photo"] == 0
    assert t["connections_waiting"] == 1 and t["verifications_pending"] == 0
    assert w["joined"] == 2 and w["active"] == 2 and w["member_posts"] == 1 and w["connection_requests"] == 1
    assert p["member_posts"] == 1 and p["joined"] == 0

    sent = []

    class Mail:
        async def send(self, message):
            sent.append(message)

    async with session_factory() as s:
        report = await engagement.send(s, Mail())
    assert report["sent_to"] == "ds@simsononline.com"
    [m] = sent
    assert m.subject.startswith("VidhiSangh this week: 2 joined, 2 active, 1 member posts")
    assert "member posts: 1 (= was 1)" in m.body and "joined: 2 (▲ was 0)" in m.body
    assert "2 members, 2 with a confirmed email or mobile (100%)" in m.body
    assert m.html and "Open Platform Admin" in m.html
