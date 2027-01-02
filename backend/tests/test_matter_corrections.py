"""What is saved on a matter can be corrected: hearings, tasks, notes, parties, priority.

Found in the test of the practice tools on 2 January 2027: after saving, nothing on a matter could be
edited or removed, so a mistyped date or a hearing entered on the wrong matter stayed for good.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient

from tests.test_access_control import _invite

pytestmark = pytest.mark.asyncio

API = "/api/v1"
IST = ZoneInfo("Asia/Kolkata")
TODAY = datetime.now(IST).date()


def _at(day: date, hour: int = 10, minute: int = 30) -> str:
    """An instant on `day`, Indian time, as the screens send it."""
    return datetime.combine(day, time(hour, minute), IST).astimezone(UTC).isoformat()


async def _user(client: AsyncClient, email: str, pw: str) -> tuple[dict, dict]:
    resp = await client.post(
        f"{API}/auth/register",
        json={"organisation_name": f"Chambers {email.split('@')[0]}", "full_name": "Adv. Tester", "email": email,
              "password": pw, "accept_terms": True},
    )
    assert resp.status_code == 201, resp.text
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    return headers, (await client.get(f"{API}/auth/me", headers=headers)).json()


async def _matter(client: AsyncClient, h: dict, **more: object) -> dict:
    r = await client.post(f"{API}/matters", headers=h, json={"title": "A v. B", "client_name": "A", **more})
    assert r.status_code == 201, r.text
    return r.json()


async def _detail(client: AsyncClient, h: dict, mid: str) -> dict:
    r = await client.get(f"{API}/matters/{mid}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def _agenda(client: AsyncClient, h: dict) -> list[dict]:
    start = datetime.combine(TODAY, time.min, IST).astimezone(UTC)
    r = await client.get(f"{API}/calendar/agenda", headers=h,
                         params={"start": start.isoformat(), "end": (start + timedelta(days=60)).isoformat()})
    assert r.status_code == 200, r.text
    return r.json()


# ── Hearings ─────────────────────────────────────────────────────────────────


async def test_a_hearing_can_be_corrected_and_the_next_hearing_follows(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "hearingfix@example.in", strong_password)
    m = await _matter(client, h)
    made = await client.post(f"{API}/matters/{m['id']}/hearings", headers=h,
                             json={"scheduled_on": _at(TODAY + timedelta(days=5)), "purpose": "Argumnts", "court": "Court 1"})
    assert made.status_code == 201, made.text
    hid = made.json()["id"]
    assert (await _detail(client, h, m["id"]))["next_hearing_date"] == (TODAY + timedelta(days=5)).isoformat()

    moved = await client.patch(f"{API}/matters/hearings/{hid}", headers=h, json={
        "scheduled_on": _at(TODAY + timedelta(days=9), 14, 0), "purpose": "Arguments", "court": "Court 12",
        "court_room": "12", "item_number": "34", "judge": "Hon'ble Justice X",
    })
    assert moved.status_code == 200, moved.text
    body = moved.json()
    assert (body["purpose"], body["court"], body["court_room"], body["item_number"], body["judge"]) == (
        "Arguments", "Court 12", "12", "34", "Hon'ble Justice X")

    detail = await _detail(client, h, m["id"])
    assert detail["next_hearing_date"] == (TODAY + timedelta(days=9)).isoformat()
    assert detail["hearing_purpose"] == "Arguments"
    assert [x["purpose"] for x in detail["hearings"]] == ["Arguments"]

    # Moved into the past by mistake-correction: the old day is not left behind as the next hearing.
    await client.patch(f"{API}/matters/hearings/{hid}", headers=h, json={"scheduled_on": _at(TODAY - timedelta(days=2))})
    assert (await _detail(client, h, m["id"]))["next_hearing_date"] is None


async def test_a_removed_hearing_leaves_the_matter_the_diary_and_the_next_hearing(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "hearinggone@example.in", strong_password)
    m = await _matter(client, h)
    ids = []
    for days, purpose in ((4, "Wrong entry"), (12, "Evidence")):
        r = await client.post(f"{API}/matters/{m['id']}/hearings", headers=h,
                              json={"scheduled_on": _at(TODAY + timedelta(days=days)), "purpose": purpose})
        ids.append(r.json()["id"])
    assert (await _detail(client, h, m["id"]))["next_hearing_date"] == (TODAY + timedelta(days=4)).isoformat()

    gone = await client.delete(f"{API}/matters/hearings/{ids[0]}", headers=h)
    assert gone.status_code == 204, gone.text
    detail = await _detail(client, h, m["id"])
    assert [x["purpose"] for x in detail["hearings"]] == ["Evidence"]
    assert detail["next_hearing_date"] == (TODAY + timedelta(days=12)).isoformat()
    assert detail["hearing_purpose"] == "Evidence"
    assert [i["title"] for i in await _agenda(client, h) if i["kind"] == "hearing"] == ["A v. B — Evidence"]
    timeline = (await client.get(f"{API}/matters/{m['id']}/timeline", headers=h)).json()
    assert "Wrong entry" not in [e["title"] for e in timeline]
    upcoming = (await client.get(f"{API}/matters/hearings/upcoming", headers=h)).json()
    assert [x["id"] for x in upcoming] == [ids[1]]

    # The last one too: nothing is left as "next hearing", and a removed hearing cannot be reached again.
    assert (await client.delete(f"{API}/matters/hearings/{ids[1]}", headers=h)).status_code == 204
    detail = await _detail(client, h, m["id"])
    assert detail["hearings"] == [] and detail["next_hearing_date"] is None and detail["hearing_purpose"] is None
    assert (await client.delete(f"{API}/matters/hearings/{ids[1]}", headers=h)).status_code == 404
    assert (await client.patch(f"{API}/matters/hearings/{ids[1]}", headers=h, json={"purpose": "x"})).status_code == 404


async def test_the_hearing_made_from_the_typed_next_date_can_be_removed(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "typed@example.in", strong_password)
    m = await _matter(client, h, next_hearing_date=(TODAY + timedelta(days=3)).isoformat())
    detail = await _detail(client, h, m["id"])
    assert len(detail["hearings"]) == 1
    assert (await client.delete(f"{API}/matters/hearings/{detail['hearings'][0]['id']}", headers=h)).status_code == 204
    detail = await _detail(client, h, m["id"])
    assert detail["hearings"] == [] and detail["next_hearing_date"] is None


async def test_a_hearing_with_a_fee_raised_is_kept_until_the_fee_is_waived(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "feehearing@example.in", strong_password)
    m = await _matter(client, h)
    arr = await client.post(f"{API}/matters/{m['id']}/fees", headers=h, json={"basis": "per_hearing", "per_hearing_fee": 20000})
    assert arr.status_code == 201, arr.text
    hid = (await client.post(f"{API}/matters/{m['id']}/hearings", headers=h,
                             json={"scheduled_on": _at(TODAY - timedelta(days=1)), "purpose": "Arguments"})).json()["id"]
    held = await client.patch(f"{API}/matters/hearings/{hid}", headers=h, json={"status": "held"})
    assert held.status_code == 200, held.text
    events = [e for e in (await _detail(client, h, m["id"]))["fee_events"] if e["hearing_id"] == hid]
    assert len(events) == 1

    refused = await client.delete(f"{API}/matters/hearings/{hid}", headers=h)
    assert refused.status_code == 409 and "fee was raised" in refused.text
    waived = await client.post(f"{API}/matters/{m['id']}/fees/events/{events[0]['id']}/status", headers=h, params={"status": "waived"})
    assert waived.status_code == 200, waived.text
    assert (await client.delete(f"{API}/matters/hearings/{hid}", headers=h)).status_code == 204
    detail = await _detail(client, h, m["id"])
    assert detail["hearings"] == [] and detail["last_hearing_date"] is None


# ── Tasks ────────────────────────────────────────────────────────────────────


async def test_a_task_can_be_corrected_reopened_and_removed(client: AsyncClient, strong_password: str) -> None:
    h, me = await _user(client, "taskfix@example.in", strong_password)
    m = await _matter(client, h)
    tid = (await client.post(f"{API}/matters/{m['id']}/tasks", headers=h,
                             json={"title": "File repli", "due_on": (TODAY + timedelta(days=2)).isoformat()})).json()["id"]

    fixed = await client.patch(f"{API}/matters/tasks/{tid}", headers=h, json={
        "title": "File reply", "due_on": (TODAY + timedelta(days=6)).isoformat(), "assigned_to": me["id"]})
    assert fixed.status_code == 200, fixed.text
    assert (fixed.json()["title"], fixed.json()["due_on"], fixed.json()["assigned_to"]) == (
        "File reply", (TODAY + timedelta(days=6)).isoformat(), me["id"])
    assert [i["title"] for i in await _agenda(client, h) if i["kind"] == "deadline"] == ["File reply"]

    # Only what is sent changes; an explicit null takes the date off.
    only_title = await client.patch(f"{API}/matters/tasks/{tid}", headers=h, json={"title": "File the reply"})
    assert only_title.json()["due_on"] == (TODAY + timedelta(days=6)).isoformat()
    no_date = await client.patch(f"{API}/matters/tasks/{tid}", headers=h, json={"due_on": None})
    assert no_date.json()["due_on"] is None and no_date.json()["title"] == "File the reply"
    assert (await client.patch(f"{API}/matters/tasks/{tid}", headers=h, json={"title": ""})).status_code == 422
    # Someone who is not in this firm cannot be given the task.
    stranger = await client.patch(f"{API}/matters/tasks/{tid}", headers=h, json={"assigned_to": "00000000-0000-4000-8000-000000000001"})
    assert stranger.status_code in (400, 404, 422), stranger.text

    done = await client.post(f"{API}/matters/tasks/{tid}/done", headers=h)
    assert done.json()["status"] == "done"
    reopened = await client.post(f"{API}/matters/tasks/{tid}/done", headers=h, params={"done": "false"})
    assert reopened.json()["status"] == "open" and reopened.json()["completed_at"] is None

    assert (await client.delete(f"{API}/matters/tasks/{tid}", headers=h)).status_code == 204
    assert (await _detail(client, h, m["id"]))["tasks"] == []
    timeline = (await client.get(f"{API}/matters/{m['id']}/timeline", headers=h)).json()
    assert [e["kind"] for e in timeline] == ["matter"]
    assert (await client.patch(f"{API}/matters/tasks/{tid}", headers=h, json={"title": "x"})).status_code == 404
    assert (await client.post(f"{API}/matters/tasks/{tid}/done", headers=h)).status_code == 404


# ── Notes and parties ────────────────────────────────────────────────────────


async def test_a_note_can_be_corrected_and_removed(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "notefix@example.in", strong_password)
    m = await _matter(client, h)
    other = await _matter(client, h, title="C v. D")
    nid = (await client.post(f"{API}/matters/{m['id']}/notes", headers=h, json={"body": "Spoke to cleint."})).json()["id"]

    fixed = await client.patch(f"{API}/matters/{m['id']}/notes/{nid}", headers=h, json={"body": "Spoke to client."})
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()["body"] == "Spoke to client." and fixed.json()["updated_at"]
    assert (await client.patch(f"{API}/matters/{m['id']}/notes/{nid}", headers=h, json={"body": ""})).status_code == 422
    # A note is reached through its own matter only.
    assert (await client.patch(f"{API}/matters/{other['id']}/notes/{nid}", headers=h, json={"body": "x"})).status_code == 404
    assert [n["body"] for n in (await _detail(client, h, m["id"]))["notes"]] == ["Spoke to client."]

    assert (await client.delete(f"{API}/matters/{m['id']}/notes/{nid}", headers=h)).status_code == 204
    assert (await _detail(client, h, m["id"]))["notes"] == []
    assert (await client.delete(f"{API}/matters/{m['id']}/notes/{nid}", headers=h)).status_code == 404


async def test_a_party_can_be_corrected_and_removed(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "partyfix@example.in", strong_password)
    m = await _matter(client, h)
    pid = (await client.post(f"{API}/matters/{m['id']}/parties", headers=h,
                             json={"name": "Shyam Lal", "role": "respondant", "side": "other"})).json()["id"]
    keep = (await client.post(f"{API}/matters/{m['id']}/parties", headers=h,
                              json={"name": "Ram Kumar", "role": "petitioner", "side": "ours"})).json()["id"]

    fixed = await client.patch(f"{API}/matters/{m['id']}/parties/{pid}", headers=h, json={
        "name": "Shyam Lal Gupta", "role": "respondent", "side": "opposing", "contact": "  "})
    assert fixed.status_code == 200, fixed.text
    assert (fixed.json()["name"], fixed.json()["role"], fixed.json()["side"], fixed.json()["contact"]) == (
        "Shyam Lal Gupta", "respondent", "opposing", None)
    assert (await client.patch(f"{API}/matters/{m['id']}/parties/{pid}", headers=h, json={"name": ""})).status_code == 422

    assert (await client.delete(f"{API}/matters/{m['id']}/parties/{pid}", headers=h)).status_code == 204
    assert [p["id"] for p in (await _detail(client, h, m["id"]))["parties"]] == [keep]
    assert (await client.patch(f"{API}/matters/{m['id']}/parties/{pid}", headers=h, json={"name": "x"})).status_code == 404


# ── Priority ─────────────────────────────────────────────────────────────────


async def test_priority_is_set_when_a_matter_is_added_and_can_be_changed(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "priority@example.in", strong_password)
    m = await _matter(client, h, priority="high")
    assert m["priority"] == "high"
    changed = await client.patch(f"{API}/matters/{m['id']}", headers=h, json={"priority": "low"})
    assert changed.status_code == 200 and changed.json()["priority"] == "low"
    assert (await client.patch(f"{API}/matters/{m['id']}", headers=h, json={"priority": "soon"})).status_code == 422


# ── Who may, and whose ───────────────────────────────────────────────────────


async def test_another_firm_cannot_correct_or_remove_anything(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "owner@example.in", strong_password)
    m = await _matter(client, h)
    mid = m["id"]
    hid = (await client.post(f"{API}/matters/{mid}/hearings", headers=h, json={"scheduled_on": _at(TODAY + timedelta(days=3))})).json()["id"]
    tid = (await client.post(f"{API}/matters/{mid}/tasks", headers=h, json={"title": "Task"})).json()["id"]
    nid = (await client.post(f"{API}/matters/{mid}/notes", headers=h, json={"body": "Note"})).json()["id"]
    pid = (await client.post(f"{API}/matters/{mid}/parties", headers=h, json={"name": "P", "role": "petitioner"})).json()["id"]

    x, _ = await _user(client, "stranger@example.in", strong_password)
    theirs = await _matter(client, x)
    for method, path, body in (
        ("PATCH", f"/matters/hearings/{hid}", {"purpose": "x"}), ("DELETE", f"/matters/hearings/{hid}", None),
        ("PATCH", f"/matters/tasks/{tid}", {"title": "x"}), ("DELETE", f"/matters/tasks/{tid}", None),
        ("PATCH", f"/matters/{mid}/notes/{nid}", {"body": "x"}), ("DELETE", f"/matters/{mid}/notes/{nid}", None),
        ("PATCH", f"/matters/{mid}/parties/{pid}", {"name": "x"}), ("DELETE", f"/matters/{mid}/parties/{pid}", None),
        # …and not through a matter of their own either.
        ("PATCH", f"/matters/{theirs['id']}/notes/{nid}", {"body": "x"}), ("DELETE", f"/matters/{theirs['id']}/parties/{pid}", None),
    ):
        r = await client.request(method, f"{API}{path}", headers=x, json=body)
        assert r.status_code == 404, (method, path, r.status_code)

    detail = await _detail(client, h, mid)
    assert (len(detail["hearings"]), len(detail["tasks"]), len(detail["notes"]), len(detail["parties"])) == (1, 1, 1, 1)
    assert detail["notes"][0]["body"] == "Note" and detail["parties"][0]["name"] == "P"


async def test_what_hangs_on_a_deleted_matter_cannot_be_changed(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "deleted@example.in", strong_password)
    m = await _matter(client, h)
    hid = (await client.post(f"{API}/matters/{m['id']}/hearings", headers=h, json={"scheduled_on": _at(TODAY + timedelta(days=3))})).json()["id"]
    tid = (await client.post(f"{API}/matters/{m['id']}/tasks", headers=h, json={"title": "Task"})).json()["id"]
    assert (await client.delete(f"{API}/matters/{m['id']}", headers=h)).status_code == 204
    assert (await client.patch(f"{API}/matters/hearings/{hid}", headers=h, json={"status": "held"})).status_code == 404
    assert (await client.post(f"{API}/matters/tasks/{tid}/done", headers=h)).status_code == 404


async def test_roles_an_associate_edits_a_hearing_but_does_not_remove_it_a_client_does_neither(
    client: AsyncClient, strong_password: str
) -> None:
    owner, _ = await _user(client, "roles@example.in", strong_password)
    m = await _matter(client, owner)
    hid = (await client.post(f"{API}/matters/{m['id']}/hearings", headers=owner, json={"scheduled_on": _at(TODAY + timedelta(days=3))})).json()["id"]
    tid = (await client.post(f"{API}/matters/{m['id']}/tasks", headers=owner, json={"title": "Task"})).json()["id"]
    nid = (await client.post(f"{API}/matters/{m['id']}/notes", headers=owner, json={"body": "Note"})).json()["id"]

    associate, _ = await _invite(client, owner, "associate@roles.co", ["associate"])
    assert (await client.patch(f"{API}/matters/hearings/{hid}", headers=associate, json={"purpose": "Arguments"})).status_code == 200
    assert (await client.delete(f"{API}/matters/hearings/{hid}", headers=associate)).status_code == 403   # hearing:update, not :delete
    assert (await client.patch(f"{API}/matters/tasks/{tid}", headers=associate, json={"title": "Task, corrected"})).status_code == 200
    assert (await client.patch(f"{API}/matters/{m['id']}/notes/{nid}", headers=associate, json={"body": "Note, corrected"})).status_code == 200

    outsider, _ = await _invite(client, owner, "client@roles.co", ["client"])
    for method, path, body in (
        ("PATCH", f"/matters/hearings/{hid}", {"purpose": "x"}), ("DELETE", f"/matters/hearings/{hid}", None),
        ("PATCH", f"/matters/tasks/{tid}", {"title": "x"}), ("DELETE", f"/matters/tasks/{tid}", None),
        ("PATCH", f"/matters/{m['id']}/notes/{nid}", {"body": "x"}), ("DELETE", f"/matters/{m['id']}/notes/{nid}", None),
    ):
        r = await client.request(method, f"{API}{path}", headers=outsider, json=body)
        assert r.status_code == 403, (method, path, r.status_code)


async def test_a_reassignment_tells_the_new_person_how_many_matters_not_how_many_roles(
    client: AsyncClient, strong_password: str
) -> None:
    owner, me = await _user(client, "reassign@example.in", strong_password)
    _, leaver = await _invite(client, owner, "leaver@reassign.co", ["associate"])
    taker_h, taker = await _invite(client, owner, "taker@reassign.co", ["associate"])
    one = await _matter(client, owner, lead_counsel_id=leaver["id"])
    two = await _matter(client, owner, title="C v. D", lead_counsel_id=leaver["id"])
    second_role = await client.post(f"{API}/matters/{one['id']}/team", headers=owner,
                                    json={"user_id": leaver["id"], "role": "arguing_counsel"})
    assert second_role.status_code == 201, second_role.text

    moved = await client.post(f"{API}/matters/team/transfer", headers=owner,
                              json={"from_user_id": leaver["id"], "to_user_id": taker["id"], "reason": "left_firm"})
    assert moved.status_code == 200, moved.text
    assert set(moved.json()["matter_numbers"]) == {one["matter_number"], two["matter_number"]}   # the screen counts these once

    notes = (await client.get(f"{API}/notifications", headers=taker_h)).json()
    items = notes if isinstance(notes, list) else notes.get("items", [])
    told = [n["message"] for n in items if "transferred to you" in (n.get("message") or "")]
    assert len(told) == 1 and told[0].startswith("2 matters transferred to you: ")
    assert told[0].count(one["matter_number"]) == 1
