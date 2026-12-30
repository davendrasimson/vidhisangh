"""What VidhiSangh is: the fraternity's network first (owner, 30 Dec 2026, after member feedback), with the
practice tools kept free as they were (owner, the same evening: "Do not remove my desk section, matter and
practice tools will remain a free service to users as it is").

``settings.NETWORK_ONLY`` (env ``VS_NETWORK_ONLY``, on by default) is the backend half of the frontend's
``core/product/network-only.ts``. While it is on:

* the morning email and notification are the network digest (``brief/digest.py``), not VidhiSangh Daily;
* the official account posts legal news only, and its older "section of the day" and "judgment of the
  day" posts are left out of the feed;
* the jobs that write to members about retired content do nothing (``retired`` below): course reminders
  and the Supreme Court order digest. Hearing reminders and the matter board digest belong to the practice
  tools and run as before, and a firm that asks for the sample workspace at sign-up still gets it;
* invitations lead with the network (``outreach/email.py``).

Nothing is deleted: the modules, their tables and their tests stay, and switching the setting off brings
the old behaviour back. The test-suite runs with it off (``tests/conftest.py``) so those modules stay
covered; ``tests/test_network_only.py`` covers the product as it runs.
"""

from __future__ import annotations

from app.core.config import settings


def network_only() -> bool:
    return bool(settings.NETWORK_ONLY)


def retired(job: str) -> bool:
    """For a job script's entry point: True (and a line for the journal) when the job belongs to a retired feature."""
    if not network_only():
        return False
    print(f"{job}: nothing to do, this content is retired (VS_NETWORK_ONLY).")
    return True


# ── The judgment corpus ─────────────────────────────────────────────────
# Owner, 30 Dec 2026: "We wouldn't be doing any AI headnote etc any more. We wouldn't be listing case or
# search the cases. All of our 5.6 million case data parked separately. That should not be part of app
# anymore." ``settings.CASE_DATA`` (env ``VS_CASE_DATA``, off by default) is that switch. While it is off:
#
# * /judgments/…, /advocates/… and their sitemaps answer 410 Gone (``case_data_gone``, used by a middleware
#   in ``app.main``); the research, counsel and Supreme Court order APIs answer 410 as well;
# * the jobs that read or write the corpus do nothing (``case_data_retired``): order retrieval and digests,
#   the counsel index, enrichment, ingestion and AI headnotes;
# * the Bare Acts pages (static, built by the frontend) no longer list judgments.
#
# The tests run with it on (``tests/conftest.py``) so the modules stay covered.
CASE_PAGE_PREFIXES = ("/judgments", "/advocates", "/sitemap-judgments", "/sitemap-advocates")
CASE_API_PREFIXES = ("/research", "/counsel", "/notifications/daily-orders", "/share-cards/judgments")


def case_data() -> bool:
    return bool(settings.CASE_DATA)


def case_data_gone(path: str) -> str | None:
    """``"page"`` or ``"api"`` when ``path`` belongs to the withdrawn case data, else None."""
    if case_data():
        return None
    if path.startswith(CASE_PAGE_PREFIXES):
        return "page"
    api = settings.API_V1_PREFIX
    if path.startswith(api) and path[len(api):].startswith(CASE_API_PREFIXES):
        return "api"
    return None


def case_data_retired(job: str) -> bool:
    """For a job script's entry point: True (and a line for the journal) when the corpus is not part of the app."""
    if case_data():
        return False
    print(f"{job}: nothing to do, the case data is parked outside the app (VS_CASE_DATA).")
    return True
