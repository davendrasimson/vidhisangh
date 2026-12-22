"""Public share-card images, referenced by the ``og:image`` of the pages a Daily item links to:

* ``GET /share-cards/acts/{act}.jpg`` — a bare Act's contents page (``/acts/<act>/``);
* ``GET /share-cards/acts/{act}/{section}.jpg`` — a section page (``/acts/<act>/section-<n>/``);
* ``GET /share-cards/judgments/{id}.jpg`` — a Supreme Court headnote page (``/judgments/<id>/…``);
* ``GET /share-cards/certificates/{code}.jpg`` — a course certificate (``/certificates/<code>/``).

Only real pages get a card: the Act and section come from ``acts.json`` (built from the site's bare-act
texts by ``app.scripts.build_share_index``) and a judgment must have a published headnote, so the
endpoint cannot be made to draw arbitrary words on the VidhiSangh design. Rendered cards are kept in
memory (a small LRU) and may be cached by browsers and link-preview crawlers for a week.
"""

from __future__ import annotations

import json
import re
import uuid
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_auth_session
from app.modules.sharecards.render import card

router = APIRouter(prefix="/share-cards", tags=["share cards"], include_in_schema=False)

_ACT_ID = re.compile(r"^[a-z][a-z0-9-]{0,40}$")
_SECTION = re.compile(r"^[0-9]+[a-z]*$")
CACHE = "public, max-age=604800"
_judgment_cards: OrderedDict[tuple, bytes] = OrderedDict()
_JUDGMENT_CACHE = 256


@lru_cache(maxsize=1)
def acts() -> dict:
    return json.loads((Path(__file__).parent / "acts.json").read_text(encoding="utf-8"))


def _jpeg(data: bytes) -> Response:
    return Response(content=data, media_type="image/jpeg", headers={"Cache-Control": CACHE})


@lru_cache(maxsize=512)
def act_card(act_id: str, section: str | None) -> bytes | None:
    act = acts().get(act_id)
    if act is None:
        return None
    label = act["title"] + (" (repealed)" if act["repealed"] else "")
    if section is None:
        return card("Bare Act · free to read", act["title"], f"All {len(act['sections'])} sections, with the old and new law side by side where they correspond.")
    row = act["sections"].get(section)
    if row is None:
        return None
    number, heading, opening = row
    return card(f"Section {number} · {label}", heading or f"Section {number}, {act['short']}", opening)


@router.get("/acts/{act_id}.jpg")
async def act_image(act_id: str) -> Response:
    data = act_card(act_id, None) if _ACT_ID.match(act_id) else None
    if data is None:
        raise HTTPException(404)
    return _jpeg(data)


@router.get("/acts/{act_id}/{section}.jpg")
async def section_image(act_id: str, section: str) -> Response:
    section = section.lower()
    data = act_card(act_id, section) if _ACT_ID.match(act_id) and _SECTION.match(section) else None
    if data is None:
        raise HTTPException(404)
    return _jpeg(data)


@router.get("/judgments/{judgment_id}.jpg")
async def judgment_image(judgment_id: uuid.UUID, session: AsyncSession = Depends(get_auth_session)) -> Response:
    from app.modules.network.official import case_title
    from app.modules.research.models import Judgment
    from app.modules.research.public_pages import _day, _published

    j = await session.scalar(select(Judgment).where(Judgment.id == judgment_id, *_published()))
    if j is None:
        raise HTTPException(404)
    key = (j.id, j.ai_headnote_generated_at)
    data = _judgment_cards.get(key)
    if data is None:
        summary = (j.ai_headnote or {}).get("summary") or ""
        kicker = "Supreme Court of India" + (f" · {_day(j.judgment_date)}" if j.judgment_date else "") + " · AI headnote"
        data = card(kicker, case_title(j.cause_title or j.case_name), summary)  # as Daily writes it
        _judgment_cards[key] = data
        while len(_judgment_cards) > _JUDGMENT_CACHE:
            _judgment_cards.popitem(last=False)
    else:
        _judgment_cards.move_to_end(key)
    return _jpeg(data)


_certificate_cards: OrderedDict[str, bytes] = OrderedDict()


@router.get("/certificates/{code}.jpg")
async def certificate_image(code: str, session: AsyncSession = Depends(get_auth_session)) -> Response:
    from app.modules.brief.service import IST
    from app.modules.course import service as course

    e = await course.certificate_by_code(session, code)
    if e is None or not e.certificate_name or e.certificate_issued_at is None:
        raise HTTPException(404)
    data = _certificate_cards.get(e.certificate_code)
    if data is None:
        issued = e.certificate_issued_at.astimezone(IST).strftime("%d/%m/%Y")
        data = card(f"Certificate · {course.TITLE}", e.certificate_name,
                    f"Completed the course on the BNS, BNSS and BSA on {issued} with {course.percent(e.score)}% of the "
                    f"answers right. Certificate {e.certificate_code}, checkable at vidhisangh.com.")
        _certificate_cards[e.certificate_code] = data
        while len(_certificate_cards) > _JUDGMENT_CACHE:
            _certificate_cards.popitem(last=False)
    return _jpeg(data)
