"""The product as it runs: the fraternity's network only (owner, 30 Dec 2026; app/core/product.py).

The rest of the suite runs with ``NETWORK_ONLY`` off so the retired modules stay covered; here it is on.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update

from app.core import product
from app.core.config import settings
from app.modules.brief import digest, service
from app.modules.brief.models import DailyBriefEmail
from app.modules.matters.models import Matter
from app.modules.network import official
from app.modules.network.models import NetworkIdentity, OfficialPost, Post
from app.modules.outreach import email as invitation
from tests.test_connection_mail import _member, _request
from tests.test_daily_brief import MailRecorder

pytestmark = pytest.mark.asyncio
API = "/api/v1"
WEDNESDAY, MONDAY = date(2026, 12, 30), date(2027, 1, 4)


@pytest.fixture(autouse=True)
def network_only(monkeypatch):
    monkeypatch.setattr(settings, "NETWORK_ONLY", True)
    monkeypatch.setattr(settings, "CASE_DATA", False)  # the product as it runs: no judgment corpus


async def _post(client: AsyncClient, headers: dict, content: str) -> str:
    r = await client.post(f"{API}/network/posts", headers=headers, json={"content": content})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _place(session_factory, user_id: str, city: str, *, listed: bool = True, audience: str = "everyone") -> None:
    async with session_factory() as s:
        await s.execute(update(NetworkIdentity).where(NetworkIdentity.user_id == uuid.UUID(user_id))
                        .values(city=city, discoverable=listed, audience=audience))
        await s.commit()


async def test_the_digest_carries_requests_member_posts_and_new_colleagues_only(client: AsyncClient, strong_password, session_factory) -> None:
    asha, asha_id = await _member(client, strong_password, "asha@example.net", "Asha Verma")
    rohan, rohan_id = await _member(client, strong_password, "rohan@example.net", "Rohan Das")
    meera, meera_id = await _member(client, strong_password, "meera@example.net", "Meera Nair")
    hidden, hidden_id = await _member(client, strong_password, "judge@example.net", "Hidden Member")
    blocked, blocked_id = await _member(client, strong_password, "blocked@example.net", "Blocked Member")
    assert (await client.put(f"{API}/network/block/{blocked_id}", headers=asha)).status_code == 204

    await _request(client, rohan, asha_id, "Let's connect.")
    await _post(client, asha, "My own post is not news to me.")
    earlier = await _post(client, meera, "Looking for a colleague in Lucknow for a filing next week.")
    await _post(client, meera, "A second post by the same member.")
    async with session_factory() as s:  # SQLite stamps to the second: make the first post clearly the older one
        await s.execute(update(Post).where(Post.id == uuid.UUID(earlier)).values(created_at=datetime.now(UTC) - timedelta(minutes=5)))
        await s.commit()
    await _post(client, blocked, "A post from someone Asha blocked.")
    # Placed last: posting and connecting re-read the member's city from the profile (empty in this test).
    for user_id in (asha_id, rohan_id, meera_id, blocked_id):
        await _place(session_factory, user_id, "Prayagraj")
    await _place(session_factory, hidden_id, "Prayagraj", audience="connections")  # not listed for everyone: never named
    today = service.today_ist()
    async with session_factory() as s:
        official_post = Post(author_id=official.OFFICIAL_AUTHOR_ID, author_name="VidhiSangh", content="Section of the day", hashtags=[])
        s.add(official_post)
        await s.flush()
        s.add(OfficialPost(kind="section", ref="bns:1", post_id=official_post.id, created_at=datetime.now(UTC)))
        await s.commit()
        d = await digest.compose(s, uuid.UUID(asha_id), today)

    assert [w.name for w in d.waiting] == ["Rohan Das"]
    assert [(p.author_name, p.content) for p in d.posts] == [("Meera Nair", "A second post by the same member.")], "one post an author, newest; no own, blocked or official posts"
    assert [p.display_name for p in d.people] == ["Meera Nair"], "Rohan already asked, the blocked and the unlisted member are left out"
    assert d.city == "Prayagraj" and d.in_city == 3 and d.has_news

    asha_user = type("U", (), {"email": "asha@example.net", "full_name": "Asha Verma"})()
    message = digest.render(asha_user, d, WEDNESDAY, "https://vidhisangh.com/unsub/x")
    assert message.subject == "Rohan Das wants to connect with you"
    assert "Accept" in message.html and "New from your colleagues" in message.html and "Joined from Prayagraj this week" in message.html
    assert f"/app/people/{meera_id}" in message.html and "/app/dashboard?compose=new" in message.html and "/unsub/x" in message.html
    for gone in ("Daily", "judgment", "Section of the day", "Bare Act", "quiz"):
        assert gone not in message.html and gone not in message.body
    title, body, page = digest.push_message(d)
    assert title == "Your network" and body == "Rohan Das wants to connect with you. 1 request waiting · 1 new post · 1 colleague joined from Prayagraj."
    assert page == "/app/dashboard?tab=network&from=push"


async def test_a_member_with_nothing_new_hears_only_on_monday(client: AsyncClient, strong_password, session_factory, monkeypatch) -> None:
    asha, asha_id = await _member(client, strong_password, "asha@example.net", "Asha Verma")
    _, rohan_id = await _member(client, strong_password, "rohan@example.net", "Rohan Das")
    await _place(session_factory, asha_id, "Prayagraj")
    await _place(session_factory, rohan_id, "Prayagraj")
    async with session_factory() as s:  # Rohan joined long ago: he is a colleague in the city, not news
        await s.execute(update(NetworkIdentity).where(NetworkIdentity.user_id == uuid.UUID(rohan_id)).values(created_at=datetime(2026, 1, 1, tzinfo=UTC)))
        await s.execute(update(NetworkIdentity).where(NetworkIdentity.user_id == uuid.UUID(asha_id)).values(created_at=datetime(2026, 1, 1, tzinfo=UTC)))
        await s.commit()
        quiet = await digest.compose(s, uuid.UUID(asha_id), WEDNESDAY)
    assert not quiet.has_news and quiet.in_city == 1
    assert not digest.due(quiet, WEDNESDAY) and digest.due(quiet, MONDAY)
    assert digest.headline(quiet) == "1 colleague from Prayagraj is on VidhiSangh"
    assert digest.push_message(quiet)[2] == "/app/dashboard?compose=hello&from=push"

    monkeypatch.setattr(service, "pushes_on", lambda day: True)
    mail = MailRecorder()
    monkeypatch.setattr(digest, "NUDGE_WEEKDAY", -1)  # not today
    async with session_factory() as s:
        assert await digest.send_emails(s, mail, service.today_ist()) == {"sent": 0, "already": 0, "failed": 0, "quiet": 2, "skipped": 0, "waiting": 0}
    monkeypatch.setattr(digest, "NUDGE_WEEKDAY", service.today_ist().weekday())
    async with session_factory() as s:
        assert await digest.send_emails(s, mail, service.today_ist()) == {"sent": 2, "already": 0, "failed": 0, "quiet": 0, "skipped": 0, "waiting": 0}
        assert await digest.send_emails(s, mail, service.today_ist()) == {"sent": 0, "already": 2, "failed": 0, "quiet": 0, "skipped": 0, "waiting": 0}
        assert {r.lead for r in await s.scalars(select(DailyBriefEmail))} == {"network"}
    nudge = next(m for m in mail.messages if m.to_email == "asha@example.net")
    assert nudge.subject == "1 colleague from Prayagraj is on VidhiSangh" and "A first post is how they find you." in nudge.body
    assert "Stop these emails" in nudge.body and nudge.unsubscribe_url


async def test_the_feed_drops_old_section_and_judgment_posts_and_keeps_news(client: AsyncClient, strong_password, session_factory, monkeypatch) -> None:
    asha, _ = await _member(client, strong_password, "asha@example.net", "Asha Verma")
    await _post(client, asha, "A member's post.")
    async with session_factory() as s:
        for kind in ("section", "judgment", "news"):
            post = Post(author_id=official.OFFICIAL_AUTHOR_ID, author_name="VidhiSangh", content=f"official {kind}", hashtags=[])
            s.add(post)
            await s.flush()
            s.add(OfficialPost(kind=kind, ref=f"{kind}:1", post_id=post.id, created_at=datetime.now(UTC)))
        await s.commit()
    seen = {p["content"] for p in (await client.get(f"{API}/network/feed", headers=asha)).json()}
    assert seen == {"A member's post.", "official news"}
    monkeypatch.setattr(settings, "NETWORK_ONLY", False)
    seen = {p["content"] for p in (await client.get(f"{API}/network/feed", headers=asha)).json()}
    assert seen == {"A member's post.", "official news", "official section", "official judgment"}


async def test_the_official_account_posts_news_only(session_factory) -> None:
    async with session_factory() as s:
        assert set(await official.post_daily(s)) == {"news"}


async def test_invitations_lead_with_the_network_whatever_the_court_record_says() -> None:
    page = {"appearances": 312, "court_short": "Allahabad High Court", "url": "https://vidhisangh.com/counsel/x/", "court": "Allahabad High Court"}
    for build in (invitation.build, invitation.build_reminder):
        subject, text, html = build(name="Adv. Rao", source="the Allahabad High Court's Roll of Advocates", token="t" * 32,
                                    court="Allahabad High Court", colleagues=12, page=page)
        assert "orders name you" not in subject and "colleagues at the Allahabad High Court" in subject
        for gone in ("5.9 million", "Bare Acts", "knowledge platform", "claim it", "orders and judgments", "matters and dates"):
            assert gone not in text and gone not in html, gone
    assert "it is a professional network" in text or "professional network" in text


async def test_a_firm_that_asks_still_gets_the_sample_workspace(client: AsyncClient, strong_password, session_factory) -> None:
    """Practice tools stay (owner, 30 Dec 2026): the sample workspace is made when asked for, and only then."""
    r = await client.post(f"{API}/auth/register", json={"organisation_name": "Rao Chambers", "full_name": "Adv. Rao", "email": "rao@example.com",
                                                         "password": strong_password, "accept_terms": True, "add_sample_data": True})
    assert r.status_code == 201, r.text
    async with session_factory() as s:
        with_sample = await s.scalar(select(func.count()).select_from(Matter))
        assert with_sample > 0
    r = await client.post(f"{API}/auth/register", json={"organisation_name": "Sen Chambers", "full_name": "Adv. Sen", "email": "sen.plain@example.com",
                                                         "password": strong_password, "accept_terms": True})
    assert r.status_code == 201, r.text
    async with session_factory() as s:
        assert await s.scalar(select(func.count()).select_from(Matter)) == with_sample


def test_only_jobs_of_retired_content_stand_down(monkeypatch, capsys) -> None:
    """Course reminders and the Supreme Court digest stand down; hearing reminders and the board digest do not ask."""
    import inspect

    from app.scripts import course_reminders, daily_sc_orders, hearing_reminders, matter_board_digest

    assert product.retired("course reminders") is True
    assert "nothing to do" in capsys.readouterr().out
    for job in (course_reminders, daily_sc_orders):
        assert "retired(" in inspect.getsource(job)
    for job in (hearing_reminders, matter_board_digest):
        assert "retired(" not in inspect.getsource(job), job.__name__
    monkeypatch.setattr(settings, "NETWORK_ONLY", False)
    assert product.retired("course reminders") is False


async def test_the_terms_and_notice_put_the_network_first_and_keep_the_practice_tools(client: AsyncClient, strong_password, session_factory) -> None:
    """Terms and Privacy Notice 2026-12-31: the documents, the versions members accept, the 30 days'
    notice the old Terms promised, and the outside services named. Practice tools stay and are free,
    so the firm's client-data terms (Schedule A) stay too; no payment provider is named."""
    from pathlib import Path

    from app.modules.privacy.config import privacy_setting

    notice = (await client.get(f"{API}/privacy/notice")).json()
    assert notice["terms_version"] == notice["notice_version"] == "2026-12-31"
    assert notice["terms_effective_date"] == "2027-01-30"
    names = [p["name"] for p in notice["sub_processors"]]
    assert not any(n.startswith("Razorpay") for n in names)
    assert any(n.startswith("Brevo") for n in names) and any("Firebase" in n for n in names) and any(n.startswith("Slack") for n in names)

    # The documents carry the same version and name every outside service the API lists.
    docs = Path(__file__).resolve().parents[2] / "docs"
    terms, privacy = (docs / "TERMS.md").read_text(encoding="utf-8"), (docs / "PRIVACY_NOTICE.md").read_text(encoding="utf-8")
    assert f"**Version {privacy_setting('CURRENT_TERMS_VERSION')} " in terms
    assert f"**Version {privacy_setting('CURRENT_PRIVACY_NOTICE_VERSION')} " in privacy
    assert "30 January 2027" in terms and "practice tools" in terms and "## Schedule A" in terms
    assert "The Service, including the practice tools, is free" in terms
    for name in ("Brevo", "Firebase", "Meta Platforms", "Google", "Slack"):
        assert name in privacy, name
    for gone in ("Razorpay", "Paid plans are billed"):
        assert gone not in privacy and gone not in terms, gone
    assert "Data Processor for law firms" in privacy and "If you are not a member" in privacy
    # The version each one replaces is kept for members who accepted it.
    for old in ("TERMS_2026-09-27.md", "TERMS_2026-12-30.md", "PRIVACY_NOTICE_2026-10-25.md", "PRIVACY_NOTICE_2026-12-30.md"):
        assert (docs / "legal-archive" / old).is_file(), old

    # A new member accepts the current version at sign-up, so is never asked again.
    r = await client.post(f"{API}/auth/register", json={"organisation_name": "Sen Chambers", "full_name": "Adv. Sen", "email": "sen@example.com",
                                                         "password": strong_password, "accept_terms": True})
    assert r.status_code == 201, r.text
    async with session_factory() as s:
        from app.modules.identity.models import User

        assert await s.scalar(select(User.terms_version).where(User.email == "sen@example.com")) == "2026-12-31"


async def test_case_data_is_not_part_of_the_app(client: AsyncClient, strong_password, monkeypatch, capsys) -> None:
    """Owner, 30 Dec 2026: no case listing, no case search, no AI headnotes; the corpus is parked elsewhere.
    Old addresses answer 410 Gone (search engines drop them), the APIs are closed, the jobs stand down,
    and nothing that stays (cause lists, public profiles) links to a judgment page."""
    for path in ("/judgments/", "/judgments/123/some-case/", "/advocates/", "/advocates/allahabad-high-court/a-rao/",
                 "/sitemap-judgments.xml", "/sitemap-advocates.xml", "/sitemap-advocates-allahabad-high-court.xml"):
        r = await client.get(path)
        assert r.status_code == 410, path
        assert "no longer on VidhiSangh" in r.text and "noindex" in r.text and 'href="/judgments' not in r.text, path
    rao, _ = await _member(client, strong_password, "rao.case@example.com", "Adv. Rao")
    for path in ("/research/search?q=bail", "/research/judgments", "/counsel/me", "/notifications/daily-orders",
                 "/share-cards/judgments/123.jpg"):
        r = await client.get(f"{API}{path}", headers=rao)
        assert r.status_code == 410 and r.json()["title"] == "gone", path
    # What stays: the cause-list pages, without a link to the withdrawn pages.
    courts = await client.get("/courts/")
    assert courts.status_code == 200 and 'href="/judgments' not in courts.text and "Supreme Court headnotes" not in courts.text
    missing = await client.get("/courts/no-such-court/cause-list/")
    assert missing.status_code == 404 and 'href="/judgments' not in missing.text

    assert product.case_data_retired("AI headnotes") is True and "parked outside the app" in capsys.readouterr().out
    import inspect

    from app.scripts import ai_headnotes, counsel_index, daily_sc_orders, enrich_judgments, ingest_hc_judgments, ingest_scr_judgments

    for job in (ai_headnotes, counsel_index, daily_sc_orders, enrich_judgments, ingest_hc_judgments, ingest_scr_judgments):
        assert "case_data_retired(" in inspect.getsource(job), job.__name__

    # Switched on again (as the test-suite runs the research modules), the pages answer.
    monkeypatch.setattr(settings, "CASE_DATA", True)
    assert (await client.get("/judgments/")).status_code == 200
    assert product.case_data_retired("AI headnotes") is False
