"""Section pages ↔ headnotes: provision parsing, the export for the static pages, the links back (22 Dec 2026)."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.test_ai_headnotes import HEADNOTE, _seed
from tests.test_research import _user


@pytest.mark.parametrize(("provision", "numbers"), [
    ("Section 302", ["302"]),
    ("Sections 302 and 323", ["302", "323"]),
    ("Section 405 (criminal breach of trust)", ["405"]),
    ("Section 13(1)(d)", ["13"]),
    ("Section 498A", ["498a"]),
    ("Sections 302/34", ["302", "34"]),
    ("S. 482", ["482"]),
    ("Section 9 of the Act", ["9"]),
    ("Article 21", []),
    ("Order XXXIX Rule 1", []),
])
def test_section_numbers(provision: str, numbers: list[str]) -> None:
    from app.modules.research.provisions import section_numbers

    assert section_numbers(provision) == numbers


def test_act_names_resolve_to_pages() -> None:
    from app.modules.research.provisions import act_id, section_page

    assert act_id("Indian Penal Code, 1860") == "ipc"
    assert act_id("The Code of Criminal Procedure, 1973") == "crpc"
    assert act_id("Negotiable Instruments Act, 1881") == "cheque"
    assert act_id("Constitution of India") is None
    assert act_id("Consumer Protection Act, 1986") is None  # the site has the 2019 Act
    assert section_page("ipc", "302") == "/acts/ipc/section-302/"
    assert section_page("ipc", "99999") is None
    assert section_page("crpc", "438") == "/acts/crpc-to-bnss/section-438/"


async def test_export_lists_headnotes_per_section_and_the_page_links_back(
    session_factory, client: AsyncClient, strong_password: str
) -> None:
    from app.modules.research.ai_headnotes import apply_ai_headnote
    from app.scripts.export_section_judgments import collect

    await _user(client, "Sections LLP", "sections@firm.co", strong_password)
    ids = await _seed(session_factory)
    murder = {**HEADNOTE, "summary": "Conviction for murder upheld.", "provisions": [
        {"act": "Indian Penal Code, 1860", "provision": "Sections 302 and 34", "how_applied": "Common intention.", "paragraphs": ["9"]},
        {"act": "Code of Criminal Procedure, 1973", "provision": "Section 313", "how_applied": "Statement.", "paragraphs": []},
        {"act": "Constitution of India", "provision": "Article 21", "how_applied": "Fair trial.", "paragraphs": []},
    ]}
    async with session_factory() as session:
        await apply_ai_headnote(session, ids["new"], murder, model="m")
        await apply_ai_headnote(session, ids["mid"], {**murder, "summary": "An older murder appeal."}, model="m")
        await session.commit()
        data = await collect(session)

    ipc = data["acts"]["ipc"]
    assert set(ipc) == {"302", "34"} and set(data["acts"]["crpc"]) == {"313"}
    newest = ipc["302"][0]
    assert newest[0] == str(ids["new"]) and newest[2] == "2026-08-12"  # equal citations: newest first
    assert newest[3] == f"/judgments/{ids['new']}/new-v-state/" and newest[4] == "Conviction for murder upheld."
    assert [row[0] for row in ipc["302"]] == [str(ids["new"]), str(ids["mid"])]

    html = (await client.get(f"/judgments/{ids['new']}/new-v-state/")).text
    assert '<a class="read" href="/acts/ipc/section-302/">Read Section 302 IPC</a>' in html
    assert '<a class="read" href="/acts/ipc/section-34/">Read Section 34 IPC</a>' in html
    assert '<a class="read" href="/acts/crpc-to-bnss/section-313/">Read Section 313 CrPC</a>' in html
    assert "Article 21" in html and 'href="/acts/constitution' not in html
