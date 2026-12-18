"""Advocate names as the courts record them → one key per person (as far as spelling allows).

"K.S.Awasthi", "K.S. Awasthi" and "Adv. K S Awasthi" are one key (`k s awasthi`); "Alok Kr. Misra" and
"Alok Kumar Misra" are one key ("kr" is expanded). Honorifics and role words are dropped. A single word
("Pankaj", "Govt"), an office ("A.G.A.", "Standing Counsel") or anything with a digit is not a person
and gets no page. Different people with the same name share a key: the page says so.
"""

from __future__ import annotations

import re
import unicodedata

# Leading/trailing words that are titles or roles, never part of the name.
TITLES = frozenset({
    "adv", "advocate", "advocates", "advs", "sri", "shri", "sh", "smt", "mr", "ms", "mrs", "miss", "dr", "ld",
    "learned", "sr", "senior", "counsel", "mt", "pt", "kum", "km", "kumari", "mohtarma", "janab", "hon", "honble",
    "justice", "prof", "er", "ca", "late", "lt", "col", "capt", "major", "retd",
})
# Abbreviations the registries use for common name parts.
ABBREVIATIONS = {
    "kr": "kumar", "pd": "prasad", "pr": "prasad", "md": "mohammad", "mohd": "mohammad", "mohmd": "mohammad",
    "mohammed": "mohammad", "muhammad": "mohammad", "mohamad": "mohammad", "sk": "shaikh", "ch": "chandra",
    "chd": "chandra", "nr": "narayan", "bh": "bhushan", "sm": "sharma",
}
# Whole keys (after cleaning) that are offices or absences, not people.
NOT_NAMES = frozenset({
    "govt advocate", "government advocate", "govt counsel", "government counsel", "standing counsel",
    "chief standing counsel", "additional chief standing counsel", "addl chief standing counsel",
    "in person", "party in person", "petitioner in person", "legal aid", "legal aid counsel", "amicus curiae",
    "public prosecutor", "additional public prosecutor", "state counsel", "central govt counsel",
    "central government counsel", "not available", "none of them", "no one", "govt pleader", "government pleader",
    "additional govt advocate", "additional government advocate", "deputy advocate general", "advocate general",
    "additional advocate general", "assistant solicitor general", "additional solicitor general",
    "union of india", "state of up", "state of uttar pradesh", "state of punjab", "state of haryana",
    "state of uttarakhand", "panel lawyer", "brief holder", "proxy counsel", "senior panel counsel",
})
# A key whose first word is one of these is an office or a party, not a person.
NOT_NAME_STARTS = frozenset({
    "govt", "government", "state", "union", "public", "central", "district", "municipal", "nagar", "gram",
    "bank", "board", "corporation", "commissioner", "collector", "secretary", "director", "manager", "chief",
    "additional", "addl", "deputy", "assistant", "asst", "standing", "panel", "legal", "law", "office",
})

_SPLIT_RE = re.compile(r"[^a-z]+")


def name_key(raw: str | None) -> str | None:
    """The grouping key for a recorded name, or None when it is not a person's name."""
    if not raw or any(ch.isdigit() for ch in raw):
        return None
    text = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode().lower().replace("'", "")
    tokens = [t for t in _SPLIT_RE.split(text) if t]
    while tokens and tokens[0] in TITLES:
        tokens.pop(0)
    while tokens and tokens[-1] in TITLES:
        tokens.pop()
    tokens = [ABBREVIATIONS.get(t, t) for t in tokens]
    if len(tokens) < 2 or len(tokens) > 7:
        return None
    if all(len(t) == 1 for t in tokens):  # "A.G.A.", "C.S.C." — an office abbreviation
        return None
    if sum(len(t) for t in tokens) < 4:
        return None
    key = " ".join(tokens)
    if key in NOT_NAMES or tokens[0] in NOT_NAME_STARTS:
        return None
    if len(key) > 80:
        return None
    return key


def page_slug(display: str) -> str:
    """URL part of a page: `anil-kumar-yadav`."""
    text = unicodedata.normalize("NFKD", display).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:120] or "advocate"


def display_name(raw: str) -> str:
    """The recorded spelling, tidied: one space between words, honorific-free, initials spaced ("K.S.Awasthi" → "K.S. Awasthi")."""
    text = " ".join(raw.replace("'", "").split())
    text = re.sub(r"^(?:(?:adv|advocate|shri|sri|smt|mr|mrs|ms|dr|sh|ld|learned)\.?\s+)+", "", text, flags=re.I)
    text = re.sub(r"\.(?=[A-Za-z]{2,})", ". ", text)  # "K.S.Awasthi" → "K.S. Awasthi"; "A.K." keeps its dots
    return text.strip(" .,;-")[:120]


def names_compatible(a: str | None, b: str | None) -> bool:
    """Could two keys be the same person? Equal, or one spells out what the other abbreviates
    ("r k sharma" ~ "rajesh kumar sharma"), with the surname equal."""
    if not a or not b:
        return False
    if a == b:
        return True
    ta, tb = a.split(), b.split()
    if ta[-1] != tb[-1]:
        return False
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    if len(short) < 2:
        return False
    rest_long = long_[:-1]
    for token in short[:-1]:
        match = next((i for i, cand in enumerate(rest_long) if cand == token or (len(token) == 1 and cand.startswith(token))
                      or (len(cand) == 1 and token.startswith(cand))), None)
        if match is None:
            return False
        rest_long = rest_long[match + 1:]
    return True


# ── Courts in the corpus ─────────────────────────────────────────────
# judgments.court → (slug shared with /courts/<slug>/, short display name). Unknown courts get a slug from the name.
COURTS: dict[str, tuple[str, str]] = {
    "Supreme Court of India": ("supreme-court-of-india", "Supreme Court of India"),
    "Allahabad High Court": ("allahabad-high-court", "Allahabad High Court"),
    "High Court of Punjab and Haryana": ("punjab-and-haryana-high-court", "Punjab and Haryana High Court"),
    "High Court of Delhi": ("delhi-high-court", "Delhi High Court"),
    "High Court of Uttarakhand": ("uttarakhand-high-court", "Uttarakhand High Court"),
}
_COURT_WORDS: tuple[tuple[str, str], ...] = (
    ("supreme", "supreme-court-of-india"),
    ("allahabad", "allahabad-high-court"), ("lucknow", "allahabad-high-court"), ("prayagraj", "allahabad-high-court"),
    ("uttar pradesh", "allahabad-high-court"),
    ("punjab", "punjab-and-haryana-high-court"), ("haryana", "punjab-and-haryana-high-court"), ("chandigarh", "punjab-and-haryana-high-court"),
    ("delhi", "delhi-high-court"),
    ("uttarakhand", "uttarakhand-high-court"), ("nainital", "uttarakhand-high-court"),
)


def court_slug(court: str) -> str:
    if court in COURTS:
        return COURTS[court][0]
    return page_slug(court)[:60]


def court_short(court: str) -> str:
    return COURTS.get(court, ("", court))[1]


def court_slug_for_text(text: str | None) -> str | None:
    """The corpus court a free-text court or city refers to ("Allahabad High Court, Lucknow Bench" → allahabad-high-court);
    None when the corpus has no such court (a district court, another High Court)."""
    low = (text or "").lower()
    if not low:
        return None
    if "district" in low and "high court" not in low:
        return None
    return next((slug for word, slug in _COURT_WORDS if word in low), None)
