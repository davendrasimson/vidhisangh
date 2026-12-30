"""What VidhiSangh is: the fraternity's network and nothing else (owner, 30 Dec 2026, after member feedback).

``settings.NETWORK_ONLY`` (env ``VS_NETWORK_ONLY``, on by default) is the backend half of the frontend's
``core/product/network-only.ts``. While it is on:

* the morning email and notification are the network digest (``brief/digest.py``), not VidhiSangh Daily;
* the official account posts legal news only, and its older "section of the day" and "judgment of the
  day" posts are left out of the feed;
* sign-up makes no sample workspace (matters, clients, invoices);
* the jobs that write to members about retired features do nothing (``retired`` below);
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
    print(f"{job}: nothing to do, VidhiSangh is the network only (VS_NETWORK_ONLY).")
    return True
