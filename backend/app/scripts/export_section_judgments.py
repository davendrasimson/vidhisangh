"""Export, per bare-act section, the Supreme Court headnotes that apply it, for the public section pages.

The section pages are static (``frontend/scripts/build-act-pages.mjs``), so the judgment lists are a
content file built from the production database and committed:

    # on the server (read-only):
    cd /opt/vidhisangh/backend && (set -a && . ./.env && . ./.env.admin && set +a && \\
        PYTHONPATH=$PWD .venv/bin/python -m app.scripts.export_section_judgments /tmp/section-judgments.json)
    # here:
    scp vidhisangh:/tmp/section-judgments.json frontend/content/section-judgments.json

Each section keeps its most-cited judgments first (citations in the corpus), then the newest, at most
``PER_SECTION``. Only judgments with a published headnote (they have a public page) are listed.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

PER_SECTION = 8
SUMMARY = 220


def _short(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= SUMMARY else text[:SUMMARY].rsplit(" ", 1)[0] + "…"


async def collect(session: AsyncSession) -> dict:
    from app.modules.network.official import case_title
    from app.modules.research.models import Judgment, JudgmentAlias
    from app.modules.research.provisions import act_id, section_numbers, section_page
    from app.modules.research.public_pages import _published, judgment_path

    cited = dict((await session.execute(
        select(JudgmentAlias.judgment_id, func.sum(JudgmentAlias.support)).group_by(JudgmentAlias.judgment_id)
    )).all())
    found: dict[tuple[str, str], list[tuple]] = defaultdict(list)
    rows = await session.scalars(select(Judgment).where(*_published()).options(  # never the full texts
        load_only(Judgment.id, Judgment.cause_title, Judgment.case_name, Judgment.judgment_date, Judgment.ai_headnote)))
    for j in rows:
        hn = j.ai_headnote or {}
        seen: set[tuple[str, str]] = set()
        for p in hn.get("provisions") or []:
            act = act_id(p.get("act") or "")
            if act is None:
                continue
            for n in section_numbers(p.get("provision") or ""):
                if (act, n) in seen or section_page(act, n) is None:
                    continue
                seen.add((act, n))
                found[(act, n)].append((
                    -int(cited.get(j.id) or 0), -(j.judgment_date.toordinal() if j.judgment_date else 0),
                    [str(j.id), case_title(j.cause_title or j.case_name),
                     j.judgment_date.isoformat() if j.judgment_date else None, judgment_path(j), _short(hn.get("summary") or "")],
                ))
    acts: dict[str, dict[str, list]] = defaultdict(dict)
    for (act, n), items in sorted(found.items()):
        items.sort(key=lambda t: (t[0], t[1]))
        acts[act][n] = [t[2] for t in items[:PER_SECTION]]
    return {"generated": datetime.now(UTC).date().isoformat(), "per_section": PER_SECTION, "acts": dict(acts)}


async def main(out: str) -> None:
    from app.core.database import session_scope

    async with session_scope(bypass_rls=True) as session:
        data = await collect(session)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    counts = {a: len(s) for a, s in data["acts"].items()}
    print(f"{out}: {sum(counts.values())} sections with judgments", counts)


if __name__ == "__main__":
    from app.core.product import case_data_retired

    if not case_data_retired("section judgments export"):
        asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "section-judgments.json"))
