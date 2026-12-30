"""Counsel pages: name keys, the index, the public pages, claims, removal and the personalised invitation."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.outreach_mail import OutreachMessage
from app.modules.counsel import index, public_pages
from app.modules.counsel.models import CounselPage, CounselRequest, PageStatus, RequestKind, RequestStatus
from app.modules.counsel.names import court_slug_for_text, display_name, name_key, names_compatible
from app.modules.counsel.service import action_token
from app.modules.identity.models import User
from app.modules.outreach import service as outreach
from app.modules.outreach.models import OutreachContact, OutreachStatus
from app.modules.research.models import CourtLevel, Judgment
from app.modules.research.normalise import advocate_text
from app.modules.support import engagement

pytestmark = pytest.mark.asyncio
API = "/api/v1"
ALD = "Allahabad High Court"
DEL = "High Court of Delhi"


class Recorder:
    def __init__(self) -> None:
        self.sent: list[OutreachMessage] = []

    async def send(self, message: OutreachMessage) -> None:
        self.sent.append(message)


def _j(court: str, day: date, pet: list[str], resp: list[str], title: str) -> Judgment:
    return Judgment(case_name=title, cause_title=title, court=court, court_level=CourtLevel.HIGH_COURT, judgment_date=day,
                    petitioner_advocates=pet, respondent_advocates=resp, advocate_text=advocate_text(pet, resp),
                    added_by=uuid.uuid4(), case_type="WRIT", case_number="123", case_year=day.year,
                    judge_text="Avneesh Jhingan", url="https://example.net/order.pdf")


async def _seed(session_factory) -> dict:
    async with session_factory() as s:
        s.add_all([
            _j(ALD, date(2024, 3, 1), ["Ramakar Shukla"], ["Govt"], "Ram Lal v. State of U.P."),
            _j(ALD, date(2025, 1, 10), ["Adv. Ramakar Shukla", "K.S.Awasthi"], [], "Mohan v. State"),
            _j(ALD, date(2021, 6, 5), ["Ramakar Shukla"], ["K.S. Awasthi"], "Sita v. Gita"),
            _j(ALD, date(2025, 2, 2), ["Alok Kr. Misra"], ["Alok Kumar Misra"], "A v. B"),
            _j(DEL, date(2025, 5, 5), ["Ramakar Shukla"], [], "X v. Y"),
            _j(ALD, date(2025, 6, 6), ["Pankaj", "A.G.A.", "Govt Advocate", "Standing Counsel"], [], "P v. Q"),
        ])
        await s.commit()
        report = await index.rebuild(s)
        await s.commit()
    return report


async def _page(session_factory, key: str, court_slug: str = "allahabad-high-court") -> CounselPage:
    async with session_factory() as s:
        page = await s.scalar(select(CounselPage).where(CounselPage.court_slug == court_slug, CounselPage.name_key == key))
        assert page is not None, key
        s.expunge(page)
        return page


async def _member(client: AsyncClient, pw: str, email: str, name: str, **extra) -> dict:
    r = await client.post(f"{API}/auth/register", json={"organisation_name": name, "full_name": name, "email": email,
                                                         "password": pw, "accept_terms": True, **extra})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_name_keys_group_spellings_and_drop_offices() -> None:
    assert name_key("K.S.Awasthi") == name_key("K.S. Awasthi") == name_key("Adv. K S Awasthi") == "k s awasthi"
    assert name_key("Alok Kr. Misra") == name_key("Alok Kumar Misra") == "alok kumar misra"
    assert name_key("Mohd. Salman") == name_key("Mohammad Salman") == "mohammad salman"
    assert name_key("Rahul Sharma Adv.") == name_key("Sri Rahul Sharma") == "rahul sharma"
    for junk in ("Govt", "Pankaj", "A.G.A.", "C.S.C.", "Standing Counsel", "Govt Advocate", "In Person", "Legal Aid",
                 "State of U.P.", "Counsel No. 2", "", None):
        assert name_key(junk) is None, junk
    assert names_compatible("r k sharma", "rajesh kumar sharma")
    assert names_compatible("ramakar shukla", "ramakar shukla")
    assert not names_compatible("rajesh kumar", "rajesh kumar sharma")
    assert not names_compatible("suresh verma", "k s awasthi")
    assert court_slug_for_text("Allahabad High Court, Lucknow Bench") == "allahabad-high-court"
    assert court_slug_for_text("Delhi High Court") == "delhi-high-court"
    assert court_slug_for_text("District Court, Pune") is None
    assert display_name("K.S.Awasthi") == "K.S. Awasthi" and display_name("Adv. Ramakar Shukla") == "Ramakar Shukla"


async def test_index_builds_one_page_per_name_and_court_and_the_pages_render(client: AsyncClient, session_factory, monkeypatch) -> None:
    report = await _seed(session_factory)
    assert report["pages"] == 4 and report["new"] == 4  # Ramakar (2 courts), Awasthi, Misra; the offices get no page

    ramakar = await _page(session_factory, "ramakar shukla")
    assert ramakar.appearances == 3 and ramakar.petitioner_appearances == 3 and ramakar.respondent_appearances == 0
    assert ramakar.first_date == date(2021, 6, 5) and ramakar.last_date == date(2025, 1, 10) and ramakar.recent_appearances == 2
    assert ramakar.spellings == ["Ramakar Shukla", "Adv. Ramakar Shukla"] and ramakar.name == "Ramakar Shukla"
    assert ramakar.path == "/advocates/allahabad-high-court/ramakar-shukla/"
    awasthi = await _page(session_factory, "k s awasthi")
    assert awasthi.appearances == 2 and awasthi.petitioner_appearances == 1 and awasthi.respondent_appearances == 1
    assert awasthi.name == "K.S. Awasthi" and awasthi.slug == "k-s-awasthi"
    misra = await _page(session_factory, "alok kumar misra")
    assert misra.appearances == 2 and sorted(misra.spellings) == ["Alok Kr. Misra", "Alok Kumar Misra"]
    delhi = await _page(session_factory, "ramakar shukla", "delhi-high-court")
    assert delhi.appearances == 1

    # A second run changes nothing: same rows, same slugs.
    async with session_factory() as s:
        again = await index.rebuild(s)
        await s.commit()
        assert again == {"pages": 4, "new": 0, "gone": 0}
        assert (await s.scalar(select(CounselPage).where(CounselPage.id == ramakar.id))).slug == "ramakar-shukla"

    home = await client.get("/advocates/")
    assert home.status_code == 200 and "Allahabad High Court" in home.text and "Delhi High Court" in home.text
    court = await client.get("/advocates/allahabad-high-court/")
    assert court.status_code == 200 and "Ramakar Shukla" in court.text and 'href="/advocates/allahabad-high-court/index/r/"' in court.text
    letter = await client.get("/advocates/allahabad-high-court/index/r/")
    assert letter.status_code == 200 and "ramakar-shukla/" in letter.text and "k-s-awasthi" not in letter.text

    page = await client.get(ramakar.path)
    assert page.status_code == 200
    html = page.text
    assert "<h1>Ramakar Shukla</h1>" in html and "Named as counsel in 3 published orders" in html
    for title in ("Ram Lal v. State of U.P.", "Mohan v. State", "Sita v. Gita"):
        assert title in html
    assert "X v. Y" not in html  # the Delhi order belongs to the Delhi page
    assert "Also recorded as: Adv. Ramakar Shukla" in html
    assert f"/auth/register?claim={ramakar.id}&amp;utm_source=advocate_page" in html or f"/auth/register?claim={ramakar.id}&utm_source=advocate_page" in html
    assert f'action="/api/v1/counsel/pages/{ramakar.id}/remove"' in html and "Rule 36" in html
    assert 'content="noindex, follow"' in html  # three appearances: below the indexing threshold
    assert page.headers["content-security-policy"].startswith("default-src 'none'")
    assert "for the petitioner" in html and "Court's PDF" in html
    # Networking only (30 Dec 2026): the record stays; the page asks only to claim it or join the network.
    assert "Join VidhiSangh, the free professional network of India's legal fraternity" in html
    assert '<a class="primary" href="/auth/register?utm_source=advocates" rel="nofollow">Join free</a>' in html
    assert "/app/research" not in html and "in the app" not in html and "5.9 million" not in html

    # Search, by any word of the name.
    found = await client.get("/advocates/search/", params={"q": "shukla"})
    assert found.status_code == 200 and found.text.count("Ramakar Shukla</a>") == 2 and 'content="noindex, follow"' in found.text
    assert (await client.get(f"{API}/counsel/pages/{ramakar.id}")).json()["appearances"] == 3

    # Sitemaps: an index per court and chunk, pages at or above the threshold only.
    monkeypatch.setattr(public_pages, "SITEMAP_MIN", 1)
    idx = await client.get("/sitemap-advocates.xml")
    assert "<loc>https://vidhisangh.com/sitemap-advocates-allahabad-high-court-1.xml</loc>" in idx.text
    assert "sitemap-advocates-delhi-high-court-1.xml" in idx.text
    chunk = await client.get("/sitemap-advocates-allahabad-high-court-1.xml")
    assert f"<loc>https://vidhisangh.com{ramakar.path}</loc>" in chunk.text and "/advocates/allahabad-high-court/</loc>" in chunk.text
    assert (await client.get("/sitemap-advocates-allahabad-high-court-2.xml")).status_code == 404
    monkeypatch.setattr(public_pages, "SITEMAP_MIN", 3)
    assert 'content="index, follow"' in (await client.get(ramakar.path)).text

    for path in ("/advocates/nowhere-high-court/", "/advocates/allahabad-high-court/nobody-here/", "/advocates/allahabad-high-court/index/1/"):
        r = await client.get(path)
        assert r.status_code == 404 and 'content="noindex"' in r.text, path
    assert (await client.get("/advocates", follow_redirects=False)).status_code == 301


async def test_claims_match_names_or_wait_for_the_owner(client: AsyncClient, session_factory, strong_password) -> None:
    await _seed(session_factory)
    ramakar = await _page(session_factory, "ramakar shukla")
    awasthi = await _page(session_factory, "k s awasthi")

    # Sign-up from the page's "Claim this page": the names match, so the page is linked at once.
    h = await _member(client, strong_password, "ramakar@example.net", "Adv. Ramakar Shukla", claim_page_id=str(ramakar.id))
    mine = (await client.get(f"{API}/counsel/me", headers=h)).json()
    assert [p["id"] for p in mine["pages"]] == [str(ramakar.id)] and mine["pending"] == []
    html = (await client.get(ramakar.path)).text
    assert "Claimed by" in html and "Claim this page" not in html
    assert (await client.get(f"{API}/counsel/pages/{ramakar.id}")).json()["claimed"] is True

    # Another member with a different name: the claim waits; the page stays unclaimed.
    h2 = await _member(client, strong_password, "suresh@example.net", "Suresh Verma")
    found = (await client.get(f"{API}/counsel/pages", headers=h2, params={"q": "awasthi"})).json()
    assert [p["id"] for p in found] == [str(awasthi.id)]
    claim = await client.post(f"{API}/counsel/pages/{awasthi.id}/claim", headers=h2)
    assert claim.status_code == 200 and claim.json()["status"] == "pending"
    assert (await client.post(f"{API}/counsel/pages/{awasthi.id}/claim", headers=h2)).json()["status"] == "pending"  # idempotent
    mine2 = (await client.get(f"{API}/counsel/me", headers=h2)).json()
    assert mine2["pages"] == [] and [p["id"] for p in mine2["pending"]] == [str(awasthi.id)]
    assert "Claim this page" in (await client.get(awasthi.path)).text
    # A page already claimed by someone else cannot be claimed again.
    assert (await client.post(f"{API}/counsel/pages/{ramakar.id}/claim", headers=h2)).status_code == 409

    # Only the platform admin sees and decides the queue.
    assert (await client.get(f"{API}/counsel/admin/requests", headers=h2)).status_code == 403
    async with session_factory() as s:
        (await s.scalar(select(User).where(User.email == "ramakar@example.net"))).is_superuser = True
        await s.commit()
    login = await client.post(f"{API}/auth/login", json={"email": "ramakar@example.net", "password": strong_password})
    admin = {"Authorization": f"Bearer {login.json()['access_token']}"}
    queue = (await client.get(f"{API}/counsel/admin/requests", headers=admin)).json()
    assert len(queue) == 1 and queue[0]["kind"] == "claim" and queue[0]["page"]["id"] == str(awasthi.id)
    decided = await client.post(f"{API}/counsel/admin/requests/{queue[0]['id']}/approve", headers=admin)
    assert decided.status_code == 200 and decided.json()["status"] == "approved"
    assert [p["id"] for p in (await client.get(f"{API}/counsel/me", headers=h2)).json()["pages"]] == [str(awasthi.id)]
    assert (await client.get(f"{API}/counsel/admin/requests", headers=admin)).json() == []


async def test_removal_hides_the_page_at_once_and_the_owner_can_restore_it(client: AsyncClient, session_factory) -> None:
    await _seed(session_factory)
    misra = await _page(session_factory, "alok kumar misra")
    async with session_factory() as s:
        s.add(OutreachContact(email="alok@example.net", name="Adv. Alok Kumar Misra", court=ALD, source="the roll",
                              token=secrets.token_urlsafe(24), counsel_page_id=misra.id))
        await s.commit()

    # A filled honeypot is answered like success and changes nothing.
    bot = await client.post(f"{API}/counsel/pages/{misra.id}/remove", data={"contact": "x@example.net", "website": "http://spam"})
    assert bot.status_code == 303 and (await client.get(misra.path)).status_code == 200
    # Too little to reach the person: refused.
    assert (await client.post(f"{API}/counsel/pages/{misra.id}/remove", data={"contact": "me"})).status_code == 422

    gone = await client.post(f"{API}/counsel/pages/{misra.id}/remove", data={"contact": "alok@example.net", "note": "Not me"})
    assert gone.status_code == 303 and gone.headers["location"] == "/advocates/removed/"
    hidden = await client.get(misra.path)
    assert hidden.status_code == 410 and "removed at the advocate's request" in hidden.text and 'content="noindex, follow"' in hidden.text
    assert (await client.get(f"{API}/counsel/pages/{misra.id}")).status_code == 404
    assert "alok-kumar" not in (await client.get("/advocates/allahabad-high-court/")).text
    async with session_factory() as s:
        req = await s.scalar(select(CounselRequest).where(CounselRequest.page_id == misra.id))
        assert req.kind == RequestKind.REMOVAL and req.status == RequestStatus.PENDING and req.contact == "alok@example.net" and req.note == "Not me"
        assert (await s.scalar(select(OutreachContact).where(OutreachContact.email == "alok@example.net"))).counsel_page_id is None
        # The nightly index keeps a hidden page hidden.
        await index.rebuild(s)
        await s.commit()
        assert (await s.scalar(select(CounselPage).where(CounselPage.id == misra.id))).status == PageStatus.HIDDEN

    # The owner's email links: a wrong signature is a 404; "reject" on a removal puts the page back.
    assert (await client.get(f"{API}/counsel/requests/{req.id}/reject", params={"t": "nope"})).status_code == 404
    back = await client.get(f"{API}/counsel/requests/{req.id}/reject", params={"t": action_token(req.id, "reject")})
    assert back.status_code == 200 and "rejected" in back.text
    assert (await client.get(misra.path)).status_code == 200


async def test_invitation_names_the_page_and_the_join_link_carries_the_claim(client: AsyncClient, session_factory, strong_password) -> None:
    await _seed(session_factory)
    ramakar = await _page(session_factory, "ramakar shukla")
    token = secrets.token_urlsafe(24)
    async with session_factory() as s:
        s.add(OutreachContact(email="shukla@example.net", name="Adv. Ramakar Shukla", court="Allahabad High Court, Lucknow Bench",
                              city="Lucknow", source="the Allahabad High Court's Roll of Advocates", token=token))
        s.add(OutreachContact(email="pune@example.net", name="Adv. Ramakar Shukla", court="District Court, Pune",
                              source="a list", token=secrets.token_urlsafe(24)))
        await s.commit()
        assert await index.match_contacts(s) == {"contacts_checked": 2, "contacts_matched": 1}
        await s.commit()
        shukla = await s.scalar(select(OutreachContact).where(OutreachContact.email == "shukla@example.net"))
        assert shukla.counsel_page_id == ramakar.id
        assert (await s.scalar(select(OutreachContact).where(OutreachContact.email == "pune@example.net"))).counsel_page_id is None

        recorder = Recorder()
        await outreach.update_settings(s, paused=False, daily_limit=5)
        await s.commit()
        report = await outreach.send_batch(s, recorder)
        await s.commit()
    assert report["sent"] == 2
    by_to = {m.to: m for m in recorder.sent}
    personal, plain = by_to["shukla@example.net"], by_to["pune@example.net"]
    assert personal.subject == "3 Allahabad High Court orders name you as counsel"
    assert "record Ramakar Shukla as counsel" in personal.text and f"https://vidhisangh.com{ramakar.path}" in personal.text
    assert "If that is you, claim the page" in personal.text and f"/api/v1/outreach/j/{token}?to=page" in personal.text
    assert "See my page and claim it" in personal.html and "Or <a href=" in personal.html
    assert "orders name you" not in plain.subject and "claim the page" not in plain.text

    # The join links: the page first (click recorded), or sign-up carrying the claim.
    to_page = await client.get(f"{API}/outreach/j/{token}", params={"to": "page"}, follow_redirects=False)
    assert to_page.status_code == 302 and to_page.headers["location"] == f"https://vidhisangh.com{ramakar.path}?invite={token}"
    to_signup = await client.get(f"{API}/outreach/j/{token}", follow_redirects=False)
    assert f"claim={ramakar.id}&" in to_signup.headers["location"] and f"invite={token}&" in to_signup.headers["location"]
    page_html = (await client.get(ramakar.path, params={"invite": token})).text
    assert f"invite={token}" in page_html and page_html.count("Claim this page") >= 1

    # Signing up through the invitation approves the claim even with a differently typed name, and the
    # member's public profile shows the court record.
    h = await _member(client, strong_password, "shukla@example.net", "R. Shukla", invite_token=token, claim_page_id=str(ramakar.id))
    assert [p["id"] for p in (await client.get(f"{API}/counsel/me", headers=h)).json()["pages"]] == [str(ramakar.id)]
    on = (await client.put(f"{API}/network/me/public-page", headers=h, json={"enabled": True})).json()
    profile = (await client.get(on["url"].replace("https://vidhisangh.com", ""))).text
    assert "Court record" in profile and "3 published orders and judgments of the Allahabad High Court" in profile
    async with session_factory() as s:
        joined = await s.scalar(select(OutreachContact).where(OutreachContact.email == "shukla@example.net"))
        assert joined.status == OutreachStatus.JOINED


async def test_engagement_report_counts_pages_and_watches_the_backup(session_factory, tmp_path) -> None:
    await _seed(session_factory)
    async with session_factory() as s:
        stats = await engagement.compute(s)
    assert stats["totals"]["counsel_pages"] == 4 and stats["totals"]["counsel_claimed"] == 0
    message = engagement.render(stats)
    assert "Counsel pages: 4 live, 0 claimed by members" in message.body and "Server: last database backup" in message.body

    (tmp_path / "vidhisangh-20261217-1754.dump.age").write_bytes(b"x")
    fresh = engagement.ops_status(datetime.now(UTC), backup_dir=tmp_path)
    assert fresh["backup_stale"] is False and fresh["free_gb"] is not None
    stale = engagement.ops_status(datetime.now(UTC) + timedelta(days=2), backup_dir=tmp_path)
    assert stale["backup_stale"] is True and "STALE" in engagement._ops_line(stale)
    assert engagement.ops_status(backup_dir=tmp_path / "missing")["backup_stale"] is True
