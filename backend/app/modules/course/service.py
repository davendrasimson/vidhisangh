"""New Criminal Laws in 30 Days: a free daily course on the BNS, BNSS and BSA (22 Dec 2026).

Thirty lessons (``lessons.json`` beside this module), one section a day: what it says, what changed
from the old law, what to remember, the Supreme Court judgments on it (or on the provision it replaced)
and three questions. Day 1 opens on the day a member enrols (India time) and one more day opens each
day after, so the course is daily but a member who misses days can catch up.

Each question has one attempt; the score is the number of right first answers (90 at most). A member
who answers every question of all 30 days with at least ``PASS_MARK`` right gets a certificate with
the name on their account and a public page anyone can use to check it (``/certificates/<code>/``).
Below the pass mark they can start again (a new attempt; the earlier answers stay).

Until the launch (``settings.COURSE_ENROLMENT_OPEN``) only superusers can enrol, to review it.
"""

from __future__ import annotations

import json
import re
import secrets
import uuid
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.modules.brief.service import today_ist
from app.modules.course.models import CourseAnswer, CourseEnrolment
from app.modules.identity.models import User

COURSE = "ncl30"
TITLE = "New Criminal Laws in 30 Days"
QUESTIONS_PER_DAY = 3
PASS_MARK = 54                      # of 90: 60 per cent
PAGE = "/app/course"
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I
_HERE = Path(__file__).parent


@lru_cache(maxsize=1)
def lessons() -> list[dict]:
    rows = json.loads((_HERE / "lessons.json").read_text(encoding="utf-8"))
    return sorted(rows, key=lambda r: r["day"])


def days() -> int:
    return len(lessons())


def total_questions() -> int:
    return days() * QUESTIONS_PER_DAY


def lesson(day: int) -> dict | None:
    return lessons()[day - 1] if 1 <= day <= days() else None


def is_open() -> bool:
    return settings.COURSE_ENROLMENT_OPEN


def can_enrol(user: User) -> bool:
    return is_open() or bool(user.is_superuser)


def unlocked_through(enrolment: CourseEnrolment, today: date | None = None) -> int:
    """The last day open to the member: day 1 on the start date, one more each day after."""
    passed = ((today or today_ist()) - enrolment.started_on).days
    return max(1, min(days(), passed + 1))


async def enrolment_for(session: AsyncSession, user_id: uuid.UUID) -> CourseEnrolment | None:
    return await session.scalar(select(CourseEnrolment).where(
        CourseEnrolment.user_id == user_id, CourseEnrolment.course == COURSE))


async def enrol(session: AsyncSession, user: User) -> CourseEnrolment:
    """Enrols the member (a second call returns the same enrolment)."""
    row = await enrolment_for(session, user.id)
    if row is None:
        row = CourseEnrolment(user_id=user.id, course=COURSE, started_on=today_ist(), attempt=1)
        session.add(row)
        await session.flush()
    return row


async def _answers(session: AsyncSession, enrolment: CourseEnrolment) -> list[CourseAnswer]:
    return list(await session.scalars(select(CourseAnswer).where(
        CourseAnswer.user_id == enrolment.user_id, CourseAnswer.course == COURSE,
        CourseAnswer.attempt == enrolment.attempt)))


def _progress(answers: list[CourseAnswer]) -> dict[int, dict]:
    out: dict[int, dict] = {}
    for a in answers:
        d = out.setdefault(a.day, {"answered": 0, "right": 0})
        d["answered"] += 1
        d["right"] += int(a.correct)
    return out


def _certificate(e: CourseEnrolment) -> dict | None:
    if not e.certificate_code:
        return None
    return {"code": e.certificate_code, "name": e.certificate_name, "issued_at": e.certificate_issued_at,
            "url": f"/certificates/{e.certificate_code}/"}


async def overview(session: AsyncSession, user: User) -> dict:
    """The course page: open or not, the member's enrolment, each day's state, score and certificate."""
    e = await enrolment_for(session, user.id)
    out = {"title": TITLE, "open": is_open(), "can_enrol": can_enrol(user), "days": days(),
           "questions": total_questions(), "pass_mark": PASS_MARK, "enrolled": e is not None,
           "enrolments": int(await session.scalar(select(func.count()).select_from(CourseEnrolment).where(
               CourseEnrolment.course == COURSE)) or 0),
           "started_on": None, "today": None, "attempt": None, "answered": 0, "right": 0,
           "completed": False, "passed": False, "certificate": None, "lessons": []}
    progress: dict[int, dict] = {}
    if e is not None:
        progress = _progress(await _answers(session, e))
        out.update(started_on=e.started_on, today=unlocked_through(e), attempt=e.attempt,
                   answered=sum(p["answered"] for p in progress.values()),
                   right=sum(p["right"] for p in progress.values()),
                   completed=e.completed_at is not None, passed=e.completed_at is not None and (e.score or 0) >= PASS_MARK,
                   certificate=_certificate(e))
    for row in lessons():
        p = progress.get(row["day"], {"answered": 0, "right": 0})
        out["lessons"].append({
            "day": row["day"], "act": row["act"], "section": row["section"], "title": row["title"],
            "unlocked": e is not None and row["day"] <= out["today"],
            "done": p["answered"] >= QUESTIONS_PER_DAY, "right": p["right"]})
    return out


async def lesson_view(session: AsyncSession, enrolment: CourseEnrolment, day: int) -> dict | None:
    """The day's lesson; each question's answer and explanation only once the member has answered it.
    None when the day does not exist or is not open yet."""
    row = lesson(day)
    if row is None or day > unlocked_through(enrolment):
        return None
    mine = {a.question: a for a in await _answers(session, enrolment) if a.day == day}
    questions = []
    for i, q in enumerate(row["questions"]):
        a = mine.get(i)
        questions.append({"index": i, "question": q["question"], "options": q["options"],
                          "chosen": a.chosen if a else None, "answer": q["answer"] if a else None,
                          "correct": a.correct if a else None, "explanation": q["explanation"] if a else None})
    return {**{k: row.get(k) for k in ("day", "act", "section", "title", "old", "what_it_says", "what_changed",
                                        "remember", "judgments")},
            "days": days(), "questions": questions, "link": section_url(row["act"], row["section"])}


def section_url(act: str, section: str) -> str:
    number = re.match(r"\d+[a-z]*", section.lower())
    return f"/acts/{act}/section-{number.group() if number else section}/"


async def answer(session: AsyncSession, enrolment: CourseEnrolment, day: int, question: int, chosen: int) -> dict | None:
    """Records the member's one attempt at a question (a second call returns the first). None when the
    day is not open, or the question or option does not exist. Finishing the last question of the
    course records completion and the score."""
    row = lesson(day)
    if row is None or day > unlocked_through(enrolment) or not 0 <= question < len(row["questions"]):
        return None
    q = row["questions"][question]
    if not 0 <= chosen < len(q["options"]):
        return None
    a = await session.scalar(select(CourseAnswer).where(
        CourseAnswer.user_id == enrolment.user_id, CourseAnswer.course == COURSE, CourseAnswer.attempt == enrolment.attempt,
        CourseAnswer.day == day, CourseAnswer.question == question))
    if a is None:
        a = CourseAnswer(user_id=enrolment.user_id, course=COURSE, attempt=enrolment.attempt, day=day,
                         question=question, chosen=chosen, correct=chosen == q["answer"])
        session.add(a)
        await session.flush()
        answers = await _answers(session, enrolment)
        if len(answers) >= total_questions() and enrolment.completed_at is None:
            enrolment.completed_at = datetime.now(UTC)
            enrolment.score = sum(int(x.correct) for x in answers)
            await session.flush()
    return {"day": day, "index": question, "chosen": a.chosen, "answer": q["answer"], "correct": a.correct,
            "explanation": q["explanation"], "completed": enrolment.completed_at is not None}


def new_code() -> str:
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    return f"NCL-{raw[:4]}-{raw[4:]}"


class CertificateRefused(Exception):
    pass


async def issue_certificate(session: AsyncSession, user: User, enrolment: CourseEnrolment) -> dict:
    """The certificate, issued once with the account's name; refused before completion or below the pass mark."""
    if enrolment.certificate_code:
        return _certificate(enrolment)
    if enrolment.completed_at is None:
        raise CertificateRefused("Finish all 30 days first.")
    if (enrolment.score or 0) < PASS_MARK:
        raise CertificateRefused(f"The certificate needs {PASS_MARK} of {total_questions()} right. You can start again.")
    name = " ".join((user.full_name or "").split())
    if len(name) < 2:
        raise CertificateRefused("Add your name to your account first.")
    for _ in range(5):
        code = new_code()
        if not await session.scalar(select(CourseEnrolment.id).where(CourseEnrolment.certificate_code == code)):
            break
    enrolment.certificate_code, enrolment.certificate_name = code, name[:200]
    enrolment.certificate_issued_at = datetime.now(UTC)
    await session.flush()
    return _certificate(enrolment)


async def restart(session: AsyncSession, enrolment: CourseEnrolment) -> CourseEnrolment:
    """A new attempt from day 1 today, for a member who finished below the pass mark."""
    if enrolment.completed_at is None or enrolment.certificate_code or (enrolment.score or 0) >= PASS_MARK:
        raise CertificateRefused("Only a finished course below the pass mark can be started again.")
    enrolment.attempt += 1
    enrolment.started_on = today_ist()
    enrolment.completed_at, enrolment.score = None, None
    await session.flush()
    return enrolment


async def certificate_by_code(session: AsyncSession, code: str) -> CourseEnrolment | None:
    code = code.strip().upper()
    if not code.startswith("NCL-") or len(code) != 13:
        return None
    return await session.scalar(select(CourseEnrolment).where(
        CourseEnrolment.certificate_code == code, CourseEnrolment.deleted_at.is_(None)))


def percent(score: int | None) -> int:
    return round(100 * (score or 0) / total_questions()) if total_questions() else 0


# ── Leaderboard by court ────────────────────────────────────────────────
LEADERS = 10


def _shown_name(identity) -> str | None:  # noqa: ANN001 - a NetworkIdentity
    """A name appears on a leaderboard only for members listed in the directory to everyone; judicial
    officers are never shown (the network's own rule)."""
    if identity is None or not identity.discoverable or identity.is_judicial or identity.audience != "everyone":
        return None
    return identity.display_name


async def leaderboard(session: AsyncSession, user: User) -> dict:
    """The member's court (from their profile) with its enrolled members ranked by days finished, then
    right answers; and the courts with the most enrolments. Members not listed to everyone count but
    are shown as "A member". Needs a session that can read every member's profile (RLS bypass)."""
    from app.modules.courts import service as courts
    from app.modules.network.models import NetworkIdentity
    from app.modules.profile.models import ProfessionalProfile

    enrolments = list(await session.scalars(select(CourseEnrolment).where(
        CourseEnrolment.course == COURSE, CourseEnrolment.deleted_at.is_(None))))
    ids = [e.user_id for e in enrolments]
    if not ids:
        return {"court": None, "members": [], "courts": []}
    profiles = {p.user_id: p for p in await session.scalars(select(ProfessionalProfile).where(ProfessionalProfile.user_id.in_(ids)))}
    identities = {i.user_id: i for i in await session.scalars(select(NetworkIdentity).where(NetworkIdentity.user_id.in_(ids)))}
    rows = (await session.execute(
        select(CourseAnswer.user_id, CourseAnswer.attempt, CourseAnswer.day,
               func.count(), func.count().filter(CourseAnswer.correct.is_(True)))
        .where(CourseAnswer.course == COURSE, CourseAnswer.user_id.in_(ids))
        .group_by(CourseAnswer.user_id, CourseAnswer.attempt, CourseAnswer.day))).all()
    attempt = {e.user_id: e.attempt for e in enrolments}
    done: dict[uuid.UUID, int] = {}
    right: dict[uuid.UUID, int] = {}
    for uid, att, _day, n, r in rows:
        if att != attempt.get(uid):
            continue
        done[uid] = done.get(uid, 0) + int(n >= QUESTIONS_PER_DAY)
        right[uid] = right.get(uid, 0) + int(r or 0)
    court_of = {uid: courts.court_for_profile(profiles.get(uid)) for uid in ids}
    by_court: dict[str, int] = {}
    for c in court_of.values():
        if c is not None:
            by_court[c.name] = by_court.get(c.name, 0) + 1
    mine = court_of.get(user.id)
    members = []
    if mine is not None:
        same = [uid for uid in ids if court_of[uid] is not None and court_of[uid].slug == mine.slug]
        same.sort(key=lambda uid: (-done.get(uid, 0), -right.get(uid, 0)))
        for rank, uid in enumerate(same, 1):
            if rank > LEADERS and uid != user.id:
                continue
            members.append({"rank": rank, "name": "You" if uid == user.id else (_shown_name(identities.get(uid)) or "A member"),
                            "me": uid == user.id, "days_done": done.get(uid, 0), "right": right.get(uid, 0)})
    top = sorted(by_court.items(), key=lambda kv: (-kv[1], kv[0]))[:LEADERS]
    return {"court": mine.name if mine else None, "members": members,
            "courts": [{"name": name, "enrolled": n} for name, n in top]}


# ── The evening reminder (push) ─────────────────────────────────────────
async def reminder_recipients(session: AsyncSession, day: date) -> list[tuple[User, int, str]]:
    """Enrolled members with the app and push allowed, not finished, whose newest open day has
    unanswered questions: (member, the day to do, its title). Needs RLS bypass."""
    from app.modules.brief.service import recipients as push_recipients

    users = {u.id: u for u in await push_recipients(session)}
    if not users:
        return []
    out = []
    for e in await session.scalars(select(CourseEnrolment).where(
            CourseEnrolment.course == COURSE, CourseEnrolment.completed_at.is_(None),
            CourseEnrolment.deleted_at.is_(None), CourseEnrolment.user_id.in_(list(users)))):
        progress = _progress(await _answers(session, e))
        through = unlocked_through(e, day)
        todo = next((d for d in range(1, through + 1) if progress.get(d, {}).get("answered", 0) < QUESTIONS_PER_DAY), None)
        if todo is not None:
            out.append((users[e.user_id], todo, lesson(todo)["title"]))
    return out


def reminder_message(todo: int, title: str) -> tuple[str, str]:
    return f"Day {todo} of {days()}: {TITLE}", f"{title}. Three questions, about five minutes."


async def send_reminders(session: AsyncSession, push, day: date) -> dict[str, int]:  # noqa: ANN001 - a PushSender
    """One push a day to each member with a lesson waiting, claimed before sending (a rerun never sends twice)."""
    from app.core.push import PushMessage
    from app.modules.brief.service import _commit
    from app.modules.course.models import CourseReminderSend
    from app.modules.notifications.models import PushDevice

    report = {"sent": 0, "already": 0, "failed": 0}
    for user, todo, title in await reminder_recipients(session, day):
        if await session.scalar(select(CourseReminderSend.id).where(
                CourseReminderSend.user_id == user.id, CourseReminderSend.for_date == day)):
            report["already"] += 1
            continue
        row = CourseReminderSend(user_id=user.id, for_date=day, day=todo, status="sending")
        session.add(row)
        await _commit(session)
        head, body = reminder_message(todo, title)
        sent = 0
        for device in (await session.scalars(select(PushDevice).where(PushDevice.user_id == user.id))).all():
            result = await push.send(device.token, PushMessage(title=head, body=body, link=f"{PAGE}/day/{todo}?from=push"))
            if result == "sent":
                sent += 1
            elif result == "unregistered":
                await session.delete(device)
        row.status, row.detail = ("sent", f"push x{sent}") if sent else ("failed", "push: not delivered")
        report["sent" if sent else "failed"] += 1
        await _commit(session)
    return report


async def email_block(session: AsyncSession, user_id: uuid.UUID, day: date) -> dict | None:
    """For the morning Daily email: the member's next lesson, if they are enrolled and not finished."""
    e = await enrolment_for(session, user_id)
    if e is None or e.completed_at is not None:
        return None
    progress = _progress(await _answers(session, e))
    through = unlocked_through(e, day)
    todo = next((d for d in range(1, through + 1) if progress.get(d, {}).get("answered", 0) < QUESTIONS_PER_DAY), None)
    if todo is None:
        return None
    row = lesson(todo)
    return {"day": todo, "days": days(), "title": row["title"], "act": row["act"], "section": row["section"],
            "path": f"{PAGE}/day/{todo}?from=email"}
