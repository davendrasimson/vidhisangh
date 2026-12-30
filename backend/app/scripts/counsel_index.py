"""Rebuild the counsel pages from the judgment corpus and link invitation contacts to their page
(timer vidhisangh-counsel-index, nightly 21:30 UTC = 03:00 IST).

    python -m app.scripts.counsel_index                 # pages + contacts
    python -m app.scripts.counsel_index --contacts-only # just the contact matching (seconds)

Prints counts only. The first full run over 5.9 million judgments takes several minutes.
"""

from __future__ import annotations

import argparse
import asyncio
import time

from app.core.database import session_scope
from app.modules.counsel import index


async def run(contacts_only: bool) -> dict:
    started = time.monotonic()
    async with session_scope(bypass_rls=True) as session:
        report = {} if contacts_only else await index.rebuild(session)
        report |= await index.match_contacts(session)
    report["seconds"] = round(time.monotonic() - started)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--contacts-only", action="store_true", help="skip the page rebuild")
    contacts_only = parser.parse_args().contacts_only
    from app.core.product import case_data_retired

    if not case_data_retired("counsel index"):
        print(asyncio.run(run(contacts_only)))
