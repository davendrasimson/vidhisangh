"""Rebuild ``app/modules/sharecards/acts.json`` from the bare-act texts in ``frontend/content/acts``.

The share cards (link previews) for section pages need each section's heading and opening words, but
the backend is deployed without the frontend's content folder, so a compact index travels with it.
Run after an Act is added or re-extracted:

    python -m app.scripts.build_share_index
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "frontend" / "content" / "acts"
TARGET = Path(__file__).resolve().parents[1] / "modules" / "sharecards" / "acts.json"
CRPC_SOURCE = ROOT / "frontend" / "content" / "correspondence" / "bnss.json"
CRPC_TARGET = TARGET.with_name("crpc.json")
EXCERPT = 240


def opening(paragraphs: list[str]) -> str:
    """The section's first words, without its own number ("103. (1) Whoever…" → "(1) Whoever…")."""
    text = re.sub(r"\s+", " ", " ".join(paragraphs)).strip()
    text = re.sub(r"^\d+[A-Z]*\.\s*", "", text)
    return text if len(text) <= EXCERPT else text[:EXCERPT].rsplit(" ", 1)[0] + "…"


def build() -> dict:
    acts = {}
    for path in sorted(SOURCE.glob("*.json")):
        act = json.loads(path.read_text(encoding="utf-8"))
        sections: dict[str, list[str]] = {}
        for sec in act["sections"]:
            key = sec["number"].lower()
            if key not in sections:  # the page generator keeps the first of a repeated number too
                sections[key] = [sec["number"], sec.get("heading") or "", opening(sec.get("paragraphs") or [])]
        acts[act["id"]] = {"title": act["title"], "short": act["short"], "repealed": act.get("status") == "repealed",
                           "sections": sections}
    return acts


def crpc_sections() -> list[str]:
    """CrPC sections with a converter page (/acts/crpc-to-bnss/section-<n>/): the CrPC text itself is not
    on the site, so a headnote citing the CrPC links there."""
    table = json.loads(CRPC_SOURCE.read_text(encoding="utf-8"))
    return sorted({o.lower() for e in table["entries"] for o in e["old"]}, key=lambda n: (int(re.match(r"\d+", n).group()), n))


def main() -> None:
    acts = build()
    TARGET.write_text(json.dumps(acts, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    CRPC_TARGET.write_text(json.dumps(crpc_sections()), encoding="utf-8")
    print(f"{TARGET.name}: {len(acts)} Acts, {sum(len(a['sections']) for a in acts.values())} sections")


if __name__ == "__main__":
    main()
