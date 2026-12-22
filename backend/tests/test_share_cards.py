"""Share cards: the link-preview images of section, Act and headnote pages (22 Dec 2026)."""

from __future__ import annotations

import io
import json
from pathlib import Path

from httpx import AsyncClient
from PIL import Image

from tests.test_ai_headnotes import HEADNOTE, _seed
from tests.test_research import _user

API = "/api/v1/share-cards"


def _size(data: bytes) -> tuple[int, int]:
    return Image.open(io.BytesIO(data)).size


async def test_section_and_act_cards_are_public_jpegs_and_only_for_real_pages(client: AsyncClient) -> None:
    r = await client.get(f"{API}/acts/bns/103.jpg")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "public, max-age=604800"
    assert _size(r.content) == (1200, 630) and len(r.content) < 300_000  # WhatsApp skips large previews
    assert (await client.get(f"{API}/acts/bns/103A.jpg")).status_code in (200, 404)  # case-insensitive lookup
    assert _size((await client.get(f"{API}/acts/bns.jpg")).content) == (1200, 630)

    for bad in ("acts/bns/99999.jpg", "acts/nope/1.jpg", "acts/nope.jpg", "acts/bns/1%3Bx.jpg", "acts/BNS/1.jpg"):
        assert (await client.get(f"{API}/{bad}")).status_code == 404, bad


async def test_headnote_card_only_for_published_headnotes_and_the_page_points_to_it(
    session_factory, client: AsyncClient, strong_password: str
) -> None:
    from app.modules.research.ai_headnotes import apply_ai_headnote

    await _user(client, "Cards LLP", "cards@firm.co", strong_password)
    ids = await _seed(session_factory)
    async with session_factory() as session:
        await apply_ai_headnote(session, ids["new"], HEADNOTE, model="m")
        await session.commit()

    r = await client.get(f"{API}/judgments/{ids['new']}.jpg")
    assert r.status_code == 200 and _size(r.content) == (1200, 630)
    assert (await client.get(f"{API}/judgments/{ids['old']}.jpg")).status_code == 404  # no headnote: no public page
    assert (await client.get(f"{API}/judgments/not-a-uuid.jpg")).status_code in (404, 422)

    page = (await client.get(f"/judgments/{ids['new']}/new-v-state/")).text
    assert f'<meta property="og:image" content="https://vidhisangh.com/api/v1/share-cards/judgments/{ids["new"]}.jpg" />' in page
    assert '<meta property="og:image:height" content="630" />' in page


def test_card_draws_long_and_hindi_titles_inside_the_frame() -> None:
    from app.modules.sharecards.render import card

    long = card("Supreme Court of India · 01/01/2001", "A very long cause title " * 12, "Summary " * 80)
    hindi = card("धारा 103 · भारतीय न्याय संहिता", "हत्या के लिए दंड (Punishment for murder)", "")
    assert _size(long) == _size(hindi) == (1200, 630)


def test_the_section_index_matches_the_bare_act_texts() -> None:
    """acts.json travels with the backend; rebuild it (python -m app.scripts.build_share_index) when an Act changes."""
    from app.scripts.build_share_index import SOURCE, TARGET, build

    if not SOURCE.exists():  # the backend alone, without the frontend checkout
        return
    assert json.loads(Path(TARGET).read_text(encoding="utf-8")) == build()
