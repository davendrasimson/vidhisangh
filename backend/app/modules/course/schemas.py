from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class CertificateRead(BaseModel):
    code: str
    name: str
    issued_at: datetime
    url: str


class LessonSummary(BaseModel):
    day: int
    act: str
    section: str
    title: str
    unlocked: bool
    done: bool
    right: int


class CourseRead(BaseModel):
    title: str
    open: bool
    can_enrol: bool
    days: int
    questions: int
    pass_mark: int
    enrolled: bool
    enrolments: int
    started_on: date | None = None
    today: int | None = None           # the last day open to the member
    attempt: int | None = None
    answered: int
    right: int
    completed: bool
    passed: bool
    certificate: CertificateRead | None = None
    lessons: list[LessonSummary]


class OldProvision(BaseModel):
    act: str
    section: str


class LessonJudgment(BaseModel):
    id: str
    title: str
    date: str | None = None
    path: str
    summary: str | None = None
    under: str | None = None           # "IPC 302" when decided under the provision this one replaced


class LessonQuestion(BaseModel):
    index: int
    question: str
    options: list[str]
    # Filled in once this member has answered (never before, so the page cannot leak the answer).
    chosen: int | None = None
    answer: int | None = None
    correct: bool | None = None
    explanation: str | None = None


class LessonRead(BaseModel):
    day: int
    days: int
    act: str
    section: str
    title: str
    old: list[OldProvision]
    what_it_says: str
    what_changed: list[str]
    remember: str
    judgments: list[LessonJudgment] = []
    link: str
    questions: list[LessonQuestion]


class AnswerIn(BaseModel):
    question: int = Field(ge=0, le=9)
    chosen: int = Field(ge=0, le=9)


class AnswerRead(BaseModel):
    day: int
    index: int
    chosen: int
    answer: int
    correct: bool
    explanation: str
    completed: bool


class LeaderRow(BaseModel):
    rank: int
    name: str
    me: bool
    days_done: int
    right: int


class CourtRow(BaseModel):
    name: str
    enrolled: int


class LeaderboardRead(BaseModel):
    court: str | None
    members: list[LeaderRow]
    courts: list[CourtRow]
