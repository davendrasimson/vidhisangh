"""Evening reminder for New Criminal Laws in 30 Days (systemd timer vidhisangh-course-reminders, 18:30 IST daily).

    python -m app.scripts.course_reminders            # push "Day N of 30" to enrolled members with a lesson waiting
    python -m app.scripts.course_reminders --dry-run  # who would get it; nothing written or sent

Needs push (VS_FCM_CREDENTIALS_FILE); without it the job says so and does nothing. Members without the
app see their next lesson in the morning Daily email instead.
"""

from __future__ import annotations

import argparse
import asyncio

from app.core.product import retired
from app.core.database import session_scope
from app.core.push import get_push_sender
from app.modules.brief.service import today_ist
from app.modules.course import service


async def run(dry_run: bool) -> dict:
    day = today_ist()
    report: dict = {"day": day.isoformat()}
    async with session_scope(bypass_rls=True) as session:
        if dry_run:
            rows = await service.reminder_recipients(session, day)
            report["recipients"] = len(rows)
            report["sample"] = [service.reminder_message(todo, title) for _, todo, title in rows[:3]]
            return report
        push = get_push_sender()
        if push is None:
            report["push"] = "skipped: push is not configured (VS_FCM_CREDENTIALS_FILE)"
            return report
        report["push"] = await service.send_reminders(session, push, day)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    dry_run = parser.parse_args().dry_run
    if not retired("course reminders"):
        print(asyncio.run(run(dry_run)))
