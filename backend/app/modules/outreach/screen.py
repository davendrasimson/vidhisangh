"""Which invitation addresses not to send to, before sending (20 Dec 2026).

Bounces had reached 12% (1,295 of 8,619): an address on a court roll is often years old. Measured on what
was sent, the losses are concentrated:

* old Yahoo and Rediff family mailboxes (yahoo.com 54%, rediffmail.com 40%, ymail/rocketmail/rediff.com
  45–71%) — mostly abandoned accounts;
* misspelt domains copied into the rolls (gamil.com 79%, gmai.com, gmial.com, …);
* a few lists far worse than the rest (some legal-services panels 15–28%).

Gmail itself bounces about 8% on these lists, and no free check can tell a deleted Gmail account from a live
one before sending, so the rest is handled by watching each list's bounce rate (``source_breaker``) and
capping the daily number while recent bounces are high (``guarded_budget``).

Held contacts keep their row with status ``held`` and the reason in ``last_error``; nothing is deleted.
"""

from __future__ import annotations

import re

# Providers whose old addresses are mostly dead (measured above). A member can still sign up with one.
RETIRED_PROVIDERS = re.compile(r"^(yahoo\.[a-z.]+|ymail\.com|rocketmail\.com|rediffmail\.com|rediff\.com)$")

# Big providers whose misspellings show up in the rolls.
_BIG = ("gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com", "rediffmail.com")
_KNOWN_TYPOS = frozenset({
    "gamil.com", "gmai.com", "gmial.com", "gmil.com", "gmal.com", "gmails.com", "gmaii.com", "gmaill.com",
    "gnail.com", "gmail.co", "gmail.con", "gmail.cm", "gmail.om", "gmail.in", "gmali.com", "gemail.com",
    "gimail.com", "gmeil.com", "gmsil.com", "gmaul.com", "hotmal.com", "hotmial.com", "outlok.com",
    "yaho.com", "yahooo.com", "yahoo.con", "redifmail.com", "rediffmai.com",
})
# Real providers that happen to be a letter or two from a big one.
_REAL = frozenset({
    "mail.com", "email.com", "gmx.com", "gmx.net", "live.com", "live.in", "msn.com", "aol.com", "zoho.com",
    "zohomail.in", "icloud.com", "me.com", "mac.com", "yandex.com", "proton.me", "protonmail.com", "hotmail.co.uk",
    "outlook.in", "hotmail.co.in", "inbox.com", "fastmail.com", "tutanota.com", "sify.com", "vsnl.net",
})
_LOCAL_OK = re.compile(r"^[a-z0-9](?:[a-z0-9._%+-]{0,62}[a-z0-9_-])?$")
_DOMAIN_OK = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")


def _distance(a: str, b: str, cap: int = 2) -> int:
    """Levenshtein distance, stopping early once it exceeds ``cap``."""
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def looks_misspelt(domain: str) -> bool:
    """gamil.com, gmial.com, gmail.co … : one or two letters away from a big provider, but not it."""
    if domain in _KNOWN_TYPOS:
        return True
    if domain in _BIG or domain in _REAL or RETIRED_PROVIDERS.match(domain):
        return False
    return any(_distance(domain, big) <= (1 if len(big) <= 9 else 2) for big in _BIG)


# Where a misspelt domain may be corrected to (21 Dec 2026, owner: "gmial should be gmail … correct those, rest
# leave as held"). Yahoo and Rediff are left out: a corrected address there would be held as an old provider anyway.
_FIX_TO = ("gmail.com", "hotmail.com", "outlook.com", "outlook.in")


def corrected_domain(domain: str) -> str | None:
    """The provider a misspelt domain was clearly meant to be, or None when it is not clear.

    * ``gmail.<anything else>`` (gmail.coms, gmail.cm, gmail.in …) is gmail.com;
    * otherwise the single nearest of ``_FIX_TO``, within one letter (two for the longer names), starting with the
      same letter (``hmail.com`` could be Gmail or Hotmail: left alone);
    * never when the domain is a provider with characters in front (``2gmail.com``, ``wgmail.com``): those are
      probably the end of the mailbox name, and "fixing" the domain could reach someone else's mailbox.
    """
    domain = domain.lower()
    if domain in _FIX_TO or domain in _REAL:
        return None
    for target in _FIX_TO:
        if domain.endswith(target) and domain != target:
            return None  # 2gmail.com, wgmail.com
    if domain.startswith("gmail."):
        return "gmail.com"
    ranked = sorted((_slips(domain, t), t) for t in _FIX_TO)
    (d, target), (d2, _) = ranked[0], ranked[1]
    if d > (1 if len(target) <= 9 else 2) or d == d2 or domain[0] != target[0]:
        return None  # too far, two equally near, or the first letter differs (hmail.com: Gmail or Hotmail?)
    return target


def _slips(a: str, b: str) -> int:
    """Typing slips between two strings: a letter added, dropped, changed, or two neighbours swapped."""
    rows = [list(range(len(b) + 1))] + [[i] + [0] * len(b) for i in range(1, len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = a[i - 1] != b[j - 1]
            rows[i][j] = min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
    return rows[-1][-1]


def corrected_email(email: str) -> str | None:
    """The address with its misspelt domain corrected, when the correction is clear and the result is sendable."""
    local, _, domain = (email or "").strip().lower().rpartition("@")
    if not local or not looks_misspelt(domain):
        return None
    fixed = corrected_domain(domain)
    if fixed is None:
        return None
    candidate = f"{local}@{fixed}"
    return candidate if screen_reason(candidate) is None else None


def screen_reason(email: str) -> str | None:
    """Why this address should not be sent an invitation, or None when it may be."""
    address = (email or "").strip().lower()
    local, _, domain = address.rpartition("@")
    if not local or not domain or ".." in address or not _LOCAL_OK.match(local) or not _DOMAIN_OK.match(domain):
        return "held: malformed address"
    if looks_misspelt(domain):
        return f"held: misspelt domain ({domain})"
    if RETIRED_PROVIDERS.match(domain):
        return f"held: old {domain.split('.')[0].capitalize()} address (most bounce)"
    return None


# ── Watching lists and the daily number ─────────────────────────────────
BREAKER_MIN_TRIED = 50     # judge a list only after this many sends to screened addresses
BREAKER_MAX_BOUNCE = 0.12  # hold the rest of a list once more than this share of its sends bounced
GUARD_WINDOW_DAYS = 7      # recent bounces …
GUARD_MAX_BOUNCE = 0.05    # … above this share the daily number cannot go over …
GUARD_DAILY = 300          # … this (the owner's pace, 23 Dec 2026). It was 100 from 20 Dec, and that never lifted:
                           #   screened lists still bounce about 8%, so the week never falls under 5%.
GUARD_HIGH_BOUNCE = 0.12   # … and above this share (the line at which a single list is stopped) it falls back to …
GUARD_HIGH_DAILY = 100     # … the week-one pace (2 Nov 2026)


def source_breaker(tried: int, bounced: int) -> bool:
    """True when a list has bounced too often to keep sending it."""
    return tried >= BREAKER_MIN_TRIED and bounced / tried > BREAKER_MAX_BOUNCE


def guarded_budget(daily_limit: int, recent_sent: int, recent_bounced: int) -> tuple[int, bool]:
    """The daily number after the bounce guard, and whether the guard is on."""
    if recent_sent < BREAKER_MIN_TRIED:
        return daily_limit, False
    share = recent_bounced / recent_sent
    if share > GUARD_HIGH_BOUNCE:
        return min(daily_limit, GUARD_HIGH_DAILY), True
    if share > GUARD_MAX_BOUNCE:
        return min(daily_limit, GUARD_DAILY), True
    return daily_limit, False
