"""Build `counsel_pages` from the judgment corpus (nightly; the first run takes a few minutes).

The database aggregates the recorded names per court and side (PostgreSQL: `jsonb_array_elements_text`
over the two advocate columns, one row per spelling); Python turns spellings into one key per person
(`names.name_key`) and upserts one page per (court, key). Pages keep their slug, status and claim across
runs; a name the corpus no longer carries keeps its row with `appearances` 0 (the page answers 404).
Then the invitation contacts whose roll name matches a page are linked to it, so their email can say
"your orders are already here".
"""

from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

import structlog
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.counsel.models import CounselPage, PageStatus
from app.modules.counsel.names import court_slug, court_slug_for_text, display_name, name_key, page_slug
from app.modules.outreach.models import OutreachContact, OutreachStatus
from app.modules.research.models import Judgment

log = structlog.get_logger(__name__)

RECENT_FROM = date(2022, 1, 1)
BATCH = 2000
MAX_SPELLINGS = 8

# One pass over the 16 GB judgments table (a UNION ALL of two selects scanned it twice): both advocate
# columns are unnested per row through a LATERAL subquery. Verified identical to the two-scan form.
_PG_AGGREGATE = """
WITH names AS (
    SELECT j.court, s.side, s.raw, j.judgment_date
    FROM judgments j
    CROSS JOIN LATERAL (
        SELECT 'p' AS side, jsonb_array_elements_text(j.petitioner_advocates::jsonb) AS raw
        WHERE j.petitioner_advocates IS NOT NULL AND jsonb_typeof(j.petitioner_advocates::jsonb) = 'array'
        UNION ALL
        SELECT 'r', jsonb_array_elements_text(j.respondent_advocates::jsonb)
        WHERE j.respondent_advocates IS NOT NULL AND jsonb_typeof(j.respondent_advocates::jsonb) = 'array'
    ) AS s
    WHERE j.deleted_at IS NULL
)
SELECT court, side, raw, count(*) AS n, min(judgment_date) AS first, max(judgment_date) AS last,
       count(*) FILTER (WHERE judgment_date >= :recent) AS recent
FROM names
GROUP BY court, side, raw
"""


@dataclass
class _Agg:
    court: str
    spellings: Counter = field(default_factory=Counter)
    petitioner: int = 0
    respondent: int = 0
    recent: int = 0
    first: date | None = None
    last: date | None = None


async def _spelling_rows(session: AsyncSession) -> AsyncIterator[tuple[str, str, str, int, date | None, date | None, int]]:
    """(court, side, raw spelling, count, first date, last date, count since RECENT_FROM)."""
    if session.bind.dialect.name == "postgresql":
        # The app's 30 s statement_timeout (app/core/database.py) would cancel the scan; ~10 M name rows are
        # hashed for the GROUP BY, and the server default work_mem (4 MB) would spill to disk at once.
        # SET LOCAL lasts for this transaction only.
        await session.execute(text("SET LOCAL statement_timeout = 0"))
        await session.execute(text("SET LOCAL work_mem = '512MB'"))
        result = await session.stream(text(_PG_AGGREGATE), {"recent": RECENT_FROM})
        async for row in result:
            yield tuple(row)
        return
    # SQLite (tests) and anything else: aggregate in Python.
    agg: dict[tuple[str, str, str], list] = {}
    rows = await session.execute(
        select(Judgment.court, Judgment.judgment_date, Judgment.petitioner_advocates, Judgment.respondent_advocates)
        .where(Judgment.deleted_at.is_(None))
    )
    for court, day, pet, resp in rows:
        for side, names in (("p", pet), ("r", resp)):
            for raw in names or []:
                if not isinstance(raw, str):
                    continue
                cell = agg.setdefault((court, side, raw), [0, None, None, 0])
                cell[0] += 1
                if day is not None:
                    cell[1] = day if cell[1] is None or day < cell[1] else cell[1]
                    cell[2] = day if cell[2] is None or day > cell[2] else cell[2]
                    if day >= RECENT_FROM:
                        cell[3] += 1
    for (court, side, raw), (n, first, last, recent) in agg.items():
        yield court, side, raw, n, first, last, recent


async def collect(session: AsyncSession) -> dict[tuple[str, str], _Agg]:
    """Every (court slug, name key) in the corpus with its counts and spellings."""
    pages: dict[tuple[str, str], _Agg] = {}
    seen = 0
    async for court, side, raw, n, first, last, recent in _spelling_rows(session):
        seen += 1
        key = name_key(raw)
        if key is None:
            continue
        agg = pages.get((court_slug(court), key))
        if agg is None:
            agg = pages[(court_slug(court), key)] = _Agg(court=court)
        agg.spellings[raw.strip()] += n
        if side == "p":
            agg.petitioner += n
        else:
            agg.respondent += n
        agg.recent += recent
        if first is not None and (agg.first is None or first < agg.first):
            agg.first = first
        if last is not None and (agg.last is None or last > agg.last):
            agg.last = last
    log.info("counsel_collected", spellings=seen, pages=len(pages))
    return pages


def _insert_for(session: AsyncSession):  # noqa: ANN202
    if session.bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    else:
        from sqlalchemy.dialects.sqlite import insert
    return insert


async def rebuild(session: AsyncSession, now: datetime | None = None) -> dict[str, int]:
    """Collect and upsert every page. Returns counts."""
    started = now or datetime.now(UTC)
    pages = await collect(session)

    existing = {
        (cs, key): (pid, slug)
        for pid, cs, key, slug in (await session.execute(
            select(CounselPage.id, CounselPage.court_slug, CounselPage.name_key, CounselPage.slug))).all()
    }
    taken = {(cs, slug) for (cs, _), (_, slug) in existing.items()}
    insert = _insert_for(session)
    rows: list[dict] = []
    new = 0

    def flush() -> list[dict]:
        return []

    async def write(batch: list[dict]) -> None:
        if not batch:
            return
        stmt = insert(CounselPage).values(batch)
        stmt = stmt.on_conflict_do_update(
            index_elements=["court_slug", "name_key"],
            set_={
                "court": stmt.excluded.court, "name": stmt.excluded.name, "spellings": stmt.excluded.spellings,
                "appearances": stmt.excluded.appearances, "petitioner_appearances": stmt.excluded.petitioner_appearances,
                "respondent_appearances": stmt.excluded.respondent_appearances, "recent_appearances": stmt.excluded.recent_appearances,
                "first_date": stmt.excluded.first_date, "last_date": stmt.excluded.last_date,
                "indexed_at": stmt.excluded.indexed_at, "updated_at": func.now(),
            },
        )
        await session.execute(stmt)

    for (cs, key), agg in pages.items():
        spellings = [s for s, _ in agg.spellings.most_common(MAX_SPELLINGS)]
        name = display_name(spellings[0])
        if (cs, key) in existing:
            pid, slug = existing[(cs, key)]
        else:
            pid, base = uuid.uuid4(), page_slug(name)
            slug, n = base, 1
            while (cs, slug) in taken:
                n += 1
                slug = f"{base}-{n}"
            taken.add((cs, slug))
            new += 1
        rows.append({
            "id": pid, "court": agg.court, "court_slug": cs, "name": name, "name_key": key, "slug": slug,
            "spellings": spellings, "appearances": agg.petitioner + agg.respondent,
            "petitioner_appearances": agg.petitioner, "respondent_appearances": agg.respondent,
            "recent_appearances": agg.recent, "first_date": agg.first, "last_date": agg.last,
            "status": PageStatus.LISTED.value, "indexed_at": started,
        })
        if len(rows) >= BATCH:
            await write(rows)
            rows = flush()
    await write(rows)

    # Names the corpus no longer carries: keep the row (claims, URL) but the page goes dark.
    gone = await session.execute(
        update(CounselPage)
        .where((CounselPage.indexed_at.is_(None)) | (CounselPage.indexed_at < started), CounselPage.appearances > 0)
        .values(appearances=0, petitioner_appearances=0, respondent_appearances=0, recent_appearances=0)
    )
    await session.flush()
    report = {"pages": len(pages), "new": new, "gone": gone.rowcount or 0}
    log.info("counsel_rebuilt", **report)
    return report


async def match_contacts(session: AsyncSession) -> dict[str, int]:
    """Link queued and sent invitation contacts to the page their roll name matches in their court."""
    visible = (await session.execute(
        select(CounselPage.court_slug, CounselPage.name_key, CounselPage.id)
        .where(CounselPage.status == PageStatus.LISTED, CounselPage.appearances > 0, CounselPage.deleted_at.is_(None))
    )).all()
    by_key = {(cs, key): pid for cs, key, pid in visible}
    contacts = (await session.execute(
        select(OutreachContact.id, OutreachContact.name, OutreachContact.court)
        .where(OutreachContact.status.in_([OutreachStatus.QUEUED, OutreachStatus.SENT]),
               OutreachContact.counsel_page_id.is_(None), OutreachContact.deleted_at.is_(None),
               OutreachContact.name.is_not(None), OutreachContact.court.is_not(None))
    )).all()
    updates: list[dict] = []
    for cid, name, court in contacts:
        slug = court_slug_for_text(court)
        key = name_key(name)
        if slug is None or key is None:
            continue
        pid = by_key.get((slug, key))
        if pid is not None:
            updates.append({"id": cid, "counsel_page_id": pid})
    for start in range(0, len(updates), BATCH):  # ORM bulk UPDATE by primary key
        await session.execute(update(OutreachContact), updates[start:start + BATCH])
    await session.flush()
    report = {"contacts_checked": len(contacts), "contacts_matched": len(updates)}
    log.info("counsel_contacts_matched", **report)
    return report
