"""New Criminal Laws in 30 Days: the member's course (enrol, lessons, answers, certificate, leaderboard)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Path, status

from app.core.deps import AuthSessionDep, CurrentUserDep, require_permission
from app.modules.course import service
from app.modules.course.schemas import AnswerIn, AnswerRead, CertificateRead, CourseRead, LeaderboardRead, LessonRead
from app.modules.identity.models import User

router = APIRouter(prefix="/course", tags=["course"])
READ = [require_permission("post:read")]
Day = Path(ge=1, le=60)


async def _user(session, current) -> User:  # noqa: ANN001
    user = await session.get(User, current.id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    return user


async def _enrolment(session, current):  # noqa: ANN001, ANN202
    e = await service.enrolment_for(session, current.id)
    if e is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Enrol in the course first.")
    return e


@router.get("", dependencies=READ, response_model=CourseRead, summary="The course and this member's progress")
async def course(current: CurrentUserDep, session: AuthSessionDep) -> CourseRead:
    return CourseRead.model_validate(await service.overview(session, await _user(session, current)))


@router.post("/enrol", dependencies=READ, response_model=CourseRead, summary="Enrol (day 1 opens today)")
async def enrol(current: CurrentUserDep, session: AuthSessionDep) -> CourseRead:
    user = await _user(session, current)
    if not service.can_enrol(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Enrolment opens soon.")
    await service.enrol(session, user)
    return CourseRead.model_validate(await service.overview(session, user))


@router.get("/lessons/{day}", dependencies=READ, response_model=LessonRead, summary="One day's lesson")
async def lesson(current: CurrentUserDep, session: AuthSessionDep, day: int = Day) -> LessonRead:
    view = await service.lesson_view(session, await _enrolment(session, current), day)
    if view is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This day is not open yet.")
    return LessonRead.model_validate(view)


@router.post("/lessons/{day}/answers", dependencies=READ, response_model=AnswerRead, summary="Answer one question (one attempt)")
async def answer(body: AnswerIn, current: CurrentUserDep, session: AuthSessionDep, day: int = Day) -> AnswerRead:
    result = await service.answer(session, await _enrolment(session, current), day, body.question, body.chosen)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="That question is not open.")
    return AnswerRead.model_validate(result)


@router.post("/certificate", dependencies=READ, response_model=CertificateRead, summary="Issue the certificate")
async def certificate(current: CurrentUserDep, session: AuthSessionDep) -> CertificateRead:
    user = await _user(session, current)
    try:
        return CertificateRead.model_validate(await service.issue_certificate(session, user, await _enrolment(session, current)))
    except service.CertificateRefused as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/restart", dependencies=READ, response_model=CourseRead, summary="Start again (below the pass mark)")
async def restart(current: CurrentUserDep, session: AuthSessionDep) -> CourseRead:
    user = await _user(session, current)
    try:
        await service.restart(session, await _enrolment(session, current))
    except service.CertificateRefused as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return CourseRead.model_validate(await service.overview(session, user))


@router.get("/leaderboard", dependencies=READ, response_model=LeaderboardRead, summary="The member's court and the top courts")
async def leaderboard(current: CurrentUserDep, session: AuthSessionDep) -> LeaderboardRead:
    return LeaderboardRead.model_validate(await service.leaderboard(session, await _user(session, current)))
