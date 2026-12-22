"""Which bare-act section page an AI headnote's provision points to.

A headnote lists provisions as the model wrote them: act "Indian Penal Code, 1860", provision
"Sections 302 and 323", "Section 13(1)(d)", "Section 405 (criminal breach of trust)". The public site
has a page per section of 24 Acts (``/acts/<id>/section-<n>/``, built by the frontend from
``frontend/content/acts``; the share-card index ``sharecards/acts.json`` lists them), plus the CrPC to
BNSS converter, which is the site's only page per CrPC section. These helpers resolve one to the other
for the section pages' "Judgments" lists and the headnote pages' links back (22 Dec 2026).
"""

from __future__ import annotations

import re
from functools import lru_cache

# Act names the model uses that differ from the bare-act titles, and the CrPC (converter pages only).
_ALIASES = {
    "code of criminal procedure 1973": "crpc",
    "criminal procedure code 1973": "crpc",
    "indian penal code": "ipc",
    "penal code 1860": "ipc",
    "evidence act 1872": "evidence",
    "negotiable instruments act": "cheque",
}


def _norm(name: str) -> str:
    text = re.sub(r"[^a-z0-9 ]+", " ", (name or "").lower().replace("&", " and "))
    text = re.sub(r"^the\s+", "", re.sub(r"\s+", " ", text).strip())
    return text


@lru_cache(maxsize=1)
def _titles() -> dict[str, str]:
    from app.modules.sharecards.router import acts

    return {_norm(a["title"]): act_id for act_id, a in acts().items()}


def act_id(name: str) -> str | None:
    """'Indian Penal Code, 1860' → 'ipc'; None for an Act without pages."""
    key = _norm(name)
    if not key:
        return None
    if key in _titles():
        return _titles()[key]
    for alias, act in _ALIASES.items():
        if key == alias or key.startswith(alias):
            return act
    return None


def section_numbers(provision: str) -> list[str]:
    """'Sections 302 and 323' → ['302', '323']; 'Section 13(1)(d)' → ['13']; 'Article 21' → [].
    Lower-case, as the page addresses use them."""
    text = (provision or "").strip()
    if not re.match(r"(?i)^(sections?|ss?\.)\s*\d", text):
        return []
    text = re.sub(r"\([^)]*\)", " ", text)  # sub-clauses and descriptions: the page is per section
    text = re.split(r"(?i)\b(?:of|under)\s+the\b", text)[0]  # "Section 9 of the Act": the number only
    out: list[str] = []
    for n in re.findall(r"\b(\d{1,4}[A-Za-z]{0,2})\b", text):
        n = n.lower()
        if n not in out:
            out.append(n)
    return out


@lru_cache(maxsize=1)
def _crpc() -> frozenset[str]:
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "sharecards" / "crpc.json"
    return frozenset(json.loads(path.read_text(encoding="utf-8")))


def section_page(act: str, number: str) -> str | None:
    """The public page for this section, if the site has one."""
    from app.modules.sharecards.router import acts

    if act == "crpc":
        return f"/acts/crpc-to-bnss/section-{number}/" if number in _crpc() else None
    entry = acts().get(act)
    if entry is None or number not in entry["sections"]:
        return None
    return f"/acts/{act}/section-{number}/"
