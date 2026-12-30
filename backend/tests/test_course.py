"""New Criminal Laws in 30 Days: lessons, enrolment, one day at a time, answers, certificate, leaderboard, reminders."""

from __future__ import annotations

import re
import uuid
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.config import settings
from app.modules.brief import email as brief_email
from app.modules.course import service
from app.modules.course.models import CourseEnrolment, CourseReminderSend
from app.modules.identity.models import User
from app.modules.network.models import NetworkIdentity
from app.modules.notifications.models import PushDevice
from app.modules.profile.models import ProfessionalProfile
from app.modules.sharecards.router import acts
from tests.test_daily_brief import PushRecorder

pytestmark = pytest.mark.asyncio
API = "/api/v1"
START = date(2027, 1, 25)


async def _register(client: AsyncClient, pw: str, email: str, name: str, court: str | None = None) -> tuple[dict, uuid.UUID]:
    body = {"organisation_name": f"{name} Chambers", "full_name": name, "email": email, "password": pw, "accept_terms": True}
    if court:
        body["court"] = court
    r = await client.post(f"{API}/auth/register", json=body)
    assert r.status_code == 201, r.text
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return h, uuid.UUID((await client.get(f"{API}/auth/me", headers=h)).json()["id"])


@pytest.fixture
def today(monkeypatch):
    """The course's India date, movable by the test."""
    state = {"day": START}
    monkeypatch.setattr(service, "today_ist", lambda now=None: state["day"])
    return state


def test_the_thirty_lessons_are_complete_and_point_at_real_sections() -> None:
    rows = service.lessons()
    assert [r["day"] for r in rows] == list(range(1, 31))
    assert {r["act"] for r in rows} == {"bns", "bnss", "bsa"}
    for r in rows:
        number = re.match(r"\d+[a-z]*", r["section"]).group()
        assert number in acts()[r["act"]]["sections"], r["section"]
        assert r["title"] and r["what_it_says"] and r["what_changed"] and r["remember"]
        assert len(r["questions"]) == service.QUESTIONS_PER_DAY
        for q in r["questions"]:
            assert len(q["options"]) == 4 and 0 <= q["answer"] < 4 and q["explanation"]
            assert len(set(q["options"])) == 4
        for j in r["judgments"]:
            assert j["path"].startswith("/judgments/") and j["title"]
        for o in r["old"]:
            assert o["act"] in ("ipc", "crpc", "evidence")
    assert service.total_questions() == 90 and service.PASS_MARK == 54
    # Not every right answer in the same place.
    positions = [q["answer"] for r in rows for q in r["questions"]]
    assert min(positions.count(i) for i in range(4)) >= 15
    assert service.section_url("bnss", "173") == "/acts/bnss/section-173/"


async def test_enrolment_is_closed_to_members_until_the_launch_and_open_to_superusers(
    client: AsyncClient, strong_password: str, session_factory, today, monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "COURSE_ENROLMENT_OPEN", False)
    h, uid = await _register(client, strong_password, "asha@example.com", "Asha Verma")
    r = await client.get(f"{API}/course", headers=h)
    assert r.status_code == 200 and r.json()["open"] is False and r.json()["can_enrol"] is False
    assert len(r.json()["lessons"]) == 30 and not any(l["unlocked"] for l in r.json()["lessons"])
    assert (await client.post(f"{API}/course/enrol", headers=h)).status_code == 403
    assert (await client.get(f"{API}/course/lessons/1", headers=h)).status_code == 409

    async with session_factory() as s:
        await s.execute(update(User).where(User.id == uid).values(is_superuser=True))
        await s.commit()
    r = await client.post(f"{API}/course/enrol", headers=h)
    assert r.status_code == 200 and r.json()["enrolled"] and r.json()["today"] == 1

    monkeypatch.setattr(settings, "COURSE_ENROLMENT_OPEN", True)
    h2, _ = await _register(client, strong_password, "ravi@example.com", "Ravi Kumar")
    assert (await client.get(f"{API}/course", headers=h2)).json()["can_enrol"] is True
    assert (await client.post(f"{API}/course/enrol", headers=h2)).status_code == 200
    assert (await client.post(f"{API}/course/enrol", headers=h2)).status_code == 200  # again: the same enrolment
    async with session_factory() as s:
        assert len((await s.scalars(select(CourseEnrolment))).all()) == 2


async def test_one_day_opens_each_day_and_answers_show_only_after_answering(
    client: AsyncClient, strong_password: str, today, monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "COURSE_ENROLMENT_OPEN", True)
    h, _ = await _register(client, strong_password, "asha@example.com", "Asha Verma")
    await client.post(f"{API}/course/enrol", headers=h)
    r = await client.get(f"{API}/course/lessons/1", headers=h)
    assert r.status_code == 200, r.text
    lesson = r.json()
    assert lesson["act"] == "bns" and lesson["section"] == "4" and lesson["link"] == "/acts/bns/section-4/"
    assert all(q["answer"] is None and q["explanation"] is None for q in lesson["questions"])
    assert (await client.get(f"{API}/course/lessons/2", headers=h)).status_code == 404

    right = service.lesson(1)["questions"][0]["answer"]
    wrong = (right + 1) % 4
    r = await client.post(f"{API}/course/lessons/1/answers", headers=h, json={"question": 0, "chosen": wrong})
    assert r.status_code == 200 and r.json()["correct"] is False and r.json()["answer"] == right
    # One attempt: a second answer returns the first.
    r = await client.post(f"{API}/course/lessons/1/answers", headers=h, json={"question": 0, "chosen": right})
    assert r.json()["chosen"] == wrong and r.json()["correct"] is False
    assert (await client.post(f"{API}/course/lessons/1/answers", headers=h, json={"question": 3, "chosen": 0})).status_code == 404
    assert (await client.post(f"{API}/course/lessons/2/answers", headers=h, json={"question": 0, "chosen": 0})).status_code == 404
    q0 = (await client.get(f"{API}/course/lessons/1", headers=h)).json()["questions"][0]
    assert q0["chosen"] == wrong and q0["answer"] == right and q0["explanation"]

    today["day"] = START + timedelta(days=2)
    c = (await client.get(f"{API}/course", headers=h)).json()
    assert c["today"] == 3 and [l["unlocked"] for l in c["lessons"][:4]] == [True, True, True, False]
    assert c["answered"] == 1 and c["right"] == 0 and c["lessons"][0]["done"] is False
    today["day"] = START + timedelta(days=90)
    assert (await client.get(f"{API}/course", headers=h)).json()["today"] == 30


async def _answer_all(client: AsyncClient, h: dict, right_days: int) -> dict:
    """Answers every question: right on the first ``right_days`` days, wrong after."""
    last = None
    for row in service.lessons():
        for i, q in enumerate(row["questions"]):
            chosen = q["answer"] if row["day"] <= right_days else (q["answer"] + 1) % 4
            r = await client.post(f"{API}/course/lessons/{row['day']}/answers", headers=h, json={"question": i, "chosen": chosen})
            assert r.status_code == 200, r.text
            last = r.json()
    return last


async def test_finishing_above_the_pass_mark_issues_a_certificate_anyone_can_check(
    client: AsyncClient, strong_password: str, today, monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "COURSE_ENROLMENT_OPEN", True)
    h, _ = await _register(client, strong_password, "asha@example.com", "Asha  Verma")
    await client.post(f"{API}/course/enrol", headers=h)
    assert (await client.post(f"{API}/course/certificate", headers=h)).status_code == 409  # not finished
    today["day"] = START + timedelta(days=29)
    last = await _answer_all(client, h, right_days=25)  # 75 of 90
    assert last["completed"] is True
    c = (await client.get(f"{API}/course", headers=h)).json()
    assert c["completed"] and c["passed"] and c["right"] == 75 and c["certificate"] is None
    assert (await client.post(f"{API}/course/restart", headers=h)).status_code == 409  # passed: no restart

    r = await client.post(f"{API}/course/certificate", headers=h)
    assert r.status_code == 200, r.text
    cert = r.json()
    assert re.fullmatch(r"NCL-[A-Z2-9]{4}-[A-Z2-9]{4}", cert["code"]) and cert["name"] == "Asha Verma"
    assert (await client.post(f"{API}/course/certificate", headers=h)).json()["code"] == cert["code"]  # issued once

    page = await client.get(cert["url"])
    assert page.status_code == 200
    assert "Asha Verma" in page.text and "83%" in page.text and cert["code"] in page.text
    assert "sections 4, 63, 69, 85, 103" in page.text  # in course order
    assert 'content="noindex"' in page.text and page.headers["x-robots-tag"] == "noindex"
    assert f"/api/v1/share-cards/certificates/{cert['code']}.jpg" in page.text
    # Networking only (30 Dec 2026): the certificate stays checkable; the page invites to the network, not the course.
    assert '<a class="primary" href="/auth/register?utm_source=certificate" rel="nofollow">Join free</a>' in page.text
    assert "Take the course" not in page.text and 'href="/app/' not in page.text
    assert (await client.get(f"/certificates/{cert['code'].lower()}/")).status_code == 200
    img = await client.get(f"{API}/share-cards/certificates/{cert['code']}.jpg")
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg" and img.content[:2] == b"\xff\xd8"
    assert (await client.get("/certificates/NCL-AAAA-AAAA/")).status_code == 404
    assert (await client.get(f"{API}/share-cards/certificates/NCL-AAAA-AAAA.jpg")).status_code == 404


async def test_below_the_pass_mark_there_is_no_certificate_and_the_member_can_start_again(
    client: AsyncClient, strong_password: str, today, monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "COURSE_ENROLMENT_OPEN", True)
    h, _ = await _register(client, strong_password, "asha@example.com", "Asha Verma")
    await client.post(f"{API}/course/enrol", headers=h)
    today["day"] = START + timedelta(days=40)
    await _answer_all(client, h, right_days=17)  # 51 of 90
    c = (await client.get(f"{API}/course", headers=h)).json()
    assert c["completed"] and not c["passed"] and c["right"] == 51
    r = await client.post(f"{API}/course/certificate", headers=h)
    assert r.status_code == 409 and "54 of 90" in r.json()["detail"]
    r = await client.post(f"{API}/course/restart", headers=h)
    assert r.status_code == 200
    c = r.json()
    assert c["attempt"] == 2 and c["today"] == 1 and c["answered"] == 0 and not c["completed"]
    # The new attempt answers afresh.
    r = await client.post(f"{API}/course/lessons/1/answers", headers=h, json={"question": 0, "chosen": service.lesson(1)["questions"][0]["answer"]})
    assert r.json()["correct"] is True


async def test_the_leaderboard_ranks_the_members_court_and_names_only_listed_members(
    client: AsyncClient, strong_password: str, session_factory, today, monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "COURSE_ENROLMENT_OPEN", True)
    people = []
    for email, name, court in (("asha@example.com", "Asha Verma", "Allahabad High Court"),
                               ("ravi@example.com", "Ravi Kumar", "Allahabad High Court, Lucknow Bench"),
                               ("meena@example.com", "Meena Rao", "Allahabad High Court"),
                               ("delhi@example.com", "Dev Singh", "Delhi High Court")):
        h, uid = await _register(client, strong_password, email, name, court)
        await client.post(f"{API}/course/enrol", headers=h)
        people.append((h, uid))
    async with session_factory() as s:
        assert len((await s.scalars(select(ProfessionalProfile))).all()) == 4
        await s.execute(update(NetworkIdentity).where(NetworkIdentity.user_id == people[1][1]).values(discoverable=True, audience="everyone"))
        await s.execute(update(NetworkIdentity).where(NetworkIdentity.user_id == people[2][1]).values(discoverable=False))
        await s.commit()
    today["day"] = START + timedelta(days=5)
    for day in (1, 2):  # Ravi finishes two days, Meena one
        for i, q in enumerate(service.lesson(day)["questions"]):
            await client.post(f"{API}/course/lessons/{day}/answers", headers=people[1][0], json={"question": i, "chosen": q["answer"]})
    for i, q in enumerate(service.lesson(1)["questions"]):
        await client.post(f"{API}/course/lessons/1/answers", headers=people[2][0], json={"question": i, "chosen": q["answer"]})

    r = await client.get(f"{API}/course/leaderboard", headers=people[0][0])
    assert r.status_code == 200, r.text
    board = r.json()
    assert board["court"] == "Allahabad High Court"
    assert [(m["name"], m["days_done"]) for m in board["members"]] == [("Ravi Kumar", 2), ("A member", 1), ("You", 0)]
    assert board["members"][2]["me"] is True and board["members"][0]["right"] == 6
    assert board["courts"] == [{"name": "Allahabad High Court", "enrolled": 3}, {"name": "Delhi High Court", "enrolled": 1}]


async def test_the_evening_push_reminds_members_with_a_lesson_waiting_once_a_day(
    client: AsyncClient, strong_password: str, session_factory, today, monkeypatch,
) -> None:
    monkeypatch.setattr(settings, "COURSE_ENROLMENT_OPEN", True)
    h, uid = await _register(client, strong_password, "asha@example.com", "Asha Verma")
    h2, uid2 = await _register(client, strong_password, "ravi@example.com", "Ravi Kumar")
    for x in (h, h2):
        await client.post(f"{API}/course/enrol", headers=x)
    async with session_factory() as s:
        s.add(PushDevice(user_id=uid, token="tok-asha", platform="android"))
        s.add(PushDevice(user_id=uid2, token="tok-ravi", platform="android"))
        await s.commit()
    for i, q in enumerate(service.lesson(1)["questions"]):  # Ravi has done today's lesson
        await client.post(f"{API}/course/lessons/1/answers", headers=h2, json={"question": i, "chosen": q["answer"]})

    push = PushRecorder()
    async with session_factory() as s:
        assert await service.send_reminders(s, push, START) == {"sent": 1, "already": 0, "failed": 0}
        assert await service.send_reminders(s, push, START) == {"sent": 0, "already": 1, "failed": 0}
        await s.commit()
    token, message = push.sent[0]
    assert token == "tok-asha" and message.title == "Day 1 of 30: New Criminal Laws in 30 Days"
    assert message.link == "/app/course/day/1?from=push" and service.lesson(1)["title"] in message.body

    # The next day both have a lesson waiting; Asha's is still day 1 (catching up comes first).
    async with session_factory() as s:
        rows = await service.reminder_recipients(s, START + timedelta(days=1))
        assert sorted((u.email, d) for u, d, _ in rows) == [("asha@example.com", 1), ("ravi@example.com", 2)]
        assert len((await s.scalars(select(CourseReminderSend))).all()) == 1

        # The morning email names the next lesson; nothing once finished.
        block = await service.email_block(s, uid2, START + timedelta(days=1))
        assert block["day"] == 2 and block["path"] == "/app/course/day/2?from=email"
        user = await s.get(User, uid2)
        msg = brief_email.render(user, {"lead": "quiz", "section": None, "judgment": None, "news": [], "on_this_day": None,
                                        "quiz": {"question": "Q?", "options": ["a", "b", "c", "d"], "topic": "BNS"}},
                                 None, START, "https://vidhisangh.com/u", course=block)
        assert "YOUR COURSE · DAY 2 OF 30" in msg.body and "/app/course/day/2?from=email" in msg.html
        await s.execute(update(CourseEnrolment).where(CourseEnrolment.user_id == uid2).values(completed_at=START))
        assert await service.email_block(s, uid2, START) is None
