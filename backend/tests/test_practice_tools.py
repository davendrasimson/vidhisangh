"""The practice tools, as tested end to end on 2 Jan 2027 (PROJECT_STATUS, "Practice tools tested").

Each test is a fault a member would have met: a firm locked out of new matters after deleting its sample
data, figures on an invoice that disagreed with each other, a deleted matter still on the diary.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio

API = "/api/v1"
TODAY = date.today()


async def _user(client: AsyncClient, email: str, pw: str, *, sample: bool = False) -> tuple[dict, dict]:
    resp = await client.post(
        f"{API}/auth/register",
        json={"organisation_name": f"Chambers {email.split('@')[0]}", "full_name": "Adv. Tester", "email": email,
              "password": pw, "accept_terms": True, "add_sample_data": sample},
    )
    assert resp.status_code == 201, resp.text
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    return headers, (await client.get(f"{API}/auth/me", headers=headers)).json()


async def _matter(client: AsyncClient, h: dict, title: str = "A v. B", **more: object) -> dict:
    r = await client.post(f"{API}/matters", headers=h, json={"title": title, "client_name": "A", **more})
    assert r.status_code == 201, r.text
    return r.json()


async def _invoice(client: AsyncClient, h: dict, **more: object) -> dict:
    body = {"client_name": "Acme", "line_items": [{"description": "Fees", "quantity": "1", "unit_price": "1000"}], **more}
    r = await client.post(f"{API}/billing/invoices", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


# ── Numbers: one past the highest used, never "how many exist, plus one" ─────────────────────────────

async def test_matters_can_still_be_added_after_the_sample_data_is_deleted(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "numbers@firm.co", strong_password, sample=True)
    first, second = await _matter(client, h, "One"), await _matter(client, h, "Two")
    cleared = await client.post(f"{API}/sample-data/delete", headers=h, json={"confirmed": True})
    assert cleared.status_code == 200, cleared.text
    # Three sample rows are gone. Counting rows, the next matter asked for a number already in use.
    later = [await _matter(client, h, f"After {n}") for n in range(3)]
    numbers = [m["matter_number"] for m in (first, second, *later)]
    assert numbers == ["M-0001", "M-0002", "M-0003", "M-0004", "M-0005"]


async def test_a_deleted_matter_does_not_give_its_number_away(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "reuse@firm.co", strong_password)
    a = await _matter(client, h, "One")
    b = await _matter(client, h, "Two")
    assert (await client.delete(f"{API}/matters/{b['id']}", headers=h)).status_code == 204
    c = await _matter(client, h, "Three")
    assert [a["matter_number"], b["matter_number"], c["matter_number"]] == ["M-0001", "M-0002", "M-0003"]


async def test_billing_documents_can_still_be_made_after_the_sample_data_is_deleted(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "invnumbers@firm.co", strong_password, sample=True)
    one = await _invoice(client, h, document_type="proforma")
    two = await _invoice(client, h, document_type="proforma")
    assert (await client.post(f"{API}/sample-data/delete", headers=h, json={"confirmed": True})).status_code == 200
    three = await _invoice(client, h, document_type="proforma")
    four = await _invoice(client, h, document_type="proforma")
    numbers = [d["invoice_number"] for d in (one, two, three, four)]
    assert len(set(numbers)) == 4, numbers


# ── A deleted matter leaves the diary ────────────────────────────────────────────────────────────────

async def test_a_deleted_matters_hearings_and_tasks_leave_the_diary_and_the_figures(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "gone@firm.co", strong_password)
    m = await _matter(client, h)
    when = datetime.now(UTC) + timedelta(hours=2)
    assert (await client.post(f"{API}/matters/{m['id']}/hearings", headers=h,
                              json={"scheduled_on": when.isoformat(), "purpose": "Arguments"})).status_code == 201
    assert (await client.post(f"{API}/matters/{m['id']}/tasks", headers=h,
                              json={"title": "File reply", "due_on": TODAY.isoformat()})).status_code == 201
    span = {"start": (when - timedelta(days=1)).isoformat(), "end": (when + timedelta(days=1)).isoformat()}

    async def on_diary() -> set[str]:
        items = (await client.get(f"{API}/calendar/agenda", headers=h, params=span)).json()
        return {i["kind"] for i in items}

    assert {"hearing", "deadline"} <= await on_diary()
    before = (await client.get(f"{API}/analytics/overview", headers=h)).json()["productivity"]
    assert before["open_tasks"] == 1

    assert (await client.delete(f"{API}/matters/{m['id']}", headers=h)).status_code == 204
    assert await on_diary() == set()
    assert (await client.get(f"{API}/matters/hearings/upcoming", headers=h)).json() == []
    after = (await client.get(f"{API}/analytics/overview", headers=h)).json()["productivity"]
    assert after["open_tasks"] == 0 and after["hearings_next_7d"] == 0 and after["upcoming_hearings"] == 0


async def test_the_next_hearing_typed_on_a_new_matter_is_on_the_diary(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "first@firm.co", strong_password)
    on = TODAY + timedelta(days=4)
    m = await _matter(client, h, next_hearing_date=on.isoformat(), hearing_purpose="Framing of issues")
    detail = (await client.get(f"{API}/matters/{m['id']}", headers=h)).json()
    assert len(detail["hearings"]) == 1
    hearing = detail["hearings"][0]
    assert hearing["purpose"] == "Framing of issues"
    # 10:30 am in India, whatever the server's clock.
    at = datetime.fromisoformat(hearing["scheduled_on"].replace("Z", "+00:00"))
    assert (at if at.tzinfo else at.replace(tzinfo=UTC)).astimezone(UTC).strftime("%H:%M") == "05:00"
    span = {"start": datetime.combine(on, datetime.min.time(), UTC).isoformat(),
            "end": datetime.combine(on + timedelta(days=1), datetime.min.time(), UTC).isoformat()}
    kinds = [i["kind"] for i in (await client.get(f"{API}/calendar/agenda", headers=h, params=span)).json()]
    assert "hearing" in kinds
    # A date already past is a record, not an appointment.
    old = await _matter(client, h, "Old", next_hearing_date=(TODAY - timedelta(days=3)).isoformat())
    assert (await client.get(f"{API}/matters/{old['id']}", headers=h)).json()["hearings"] == []


async def test_hearings_come_in_date_order_and_notes_newest_first(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "order@firm.co", strong_password)
    m = await _matter(client, h)
    base = datetime.now(UTC).replace(microsecond=0)
    for days in (20, 3, 11):
        r = await client.post(f"{API}/matters/{m['id']}/hearings", headers=h, json={"scheduled_on": (base + timedelta(days=days)).isoformat()})
        assert r.status_code == 201, r.text
    hearings = (await client.get(f"{API}/matters/{m['id']}", headers=h)).json()["hearings"]
    # Editing one used to shuffle the list.
    await client.patch(f"{API}/matters/hearings/{hearings[0]['id']}", headers=h, json={"item_number": "34"})
    dates = [x["scheduled_on"] for x in (await client.get(f"{API}/matters/{m['id']}", headers=h)).json()["hearings"]]
    assert dates == sorted(dates) and len(dates) == 3


async def test_my_matters_means_the_same_on_the_list_as_on_the_board(client: AsyncClient, strong_password: str) -> None:
    h, me = await _user(client, "mine@firm.co", strong_password)
    await _matter(client, h, "Assigned to me", assigned_to=me["id"])
    await _matter(client, h, "Nobody's")
    mine = (await client.get(f"{API}/matters", headers=h, params={"user_id": me["id"]})).json()
    assert [m["title"] for m in mine] == ["Assigned to me"]


# ── Invoices: figures that agree ─────────────────────────────────────────────────────────────────────

async def _intra_state_client(client: AsyncClient, h: dict) -> str:
    branding = await client.put(f"{API}/billing/settings/branding", headers=h, json={"legal_name": "Chambers LLP", "gstin": "09AAAFC5678L1ZZ"})
    assert branding.status_code == 200, branding.text
    c = await client.post(f"{API}/clients", headers=h, json={
        "kind": "business", "display_name": "UP Traders", "state_code": "09", "gst_applicable": True})
    assert c.status_code == 201, c.text
    return c.json()["id"]


async def test_cgst_and_sgst_are_equal_and_half_a_paisa_rounds_up(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "gst@firm.co", strong_password)
    cid = await _intra_state_client(client, h)
    # 18% of 6,000.50 is 1,080.09: halved it was 540.04 and 540.05.
    inv = await _invoice(client, h, client_id=cid, client_name="UP Traders", tax_rate="18",
                         line_items=[{"description": "Fees", "quantity": "1", "unit_price": "6000.50"}])
    split = inv["tax_split"]
    assert split["cgst"] == split["sgst"]
    assert Decimal(str(split["cgst"])) * 2 == Decimal(str(inv["tax_amount"]))
    assert Decimal(str(inv["total"])) == Decimal(str(inv["subtotal"])) + Decimal(str(inv["tax_amount"]))

    # 2.5 x 33.33 = 83.325: an advocate's calculator says 83.33.
    odd = await _invoice(client, h, tax_rate="0", line_items=[{"description": "Copies", "quantity": "2.5", "unit_price": "33.33"}])
    assert Decimal(str(odd["subtotal"])) == Decimal("83.33")


async def test_a_status_must_agree_with_the_money(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "status@firm.co", strong_password)
    inv = await _invoice(client, h, tax_rate="0")
    url = f"{API}/billing/invoices/{inv['id']}"

    paid = await client.patch(url, headers=h, json={"status": "paid"})
    assert paid.status_code == 422 and "receipt" in paid.text.lower()
    assert (await client.patch(url, headers=h, json={"status": "sent"})).status_code == 200

    part = await client.post(f"{url}/receipts", headers=h, json={"amount": "400", "payment_method": "upi"})
    assert part.status_code in (200, 201), part.text
    assert (await client.patch(url, headers=h, json={"status": "draft"})).status_code == 422
    assert (await client.patch(url, headers=h, json={"status": "cancelled"})).status_code == 422

    full = await client.post(f"{url}/receipts", headers=h, json={"amount": "600", "payment_method": "upi"})
    assert full.json()["status"] == "paid"
    assert (await client.patch(url, headers=h, json={"status": "draft"})).status_code == 422
    line = full.json()["line_items"][0]["id"]
    assert (await client.delete(f"{API}/billing/line-items/{line}", headers=h)).status_code == 422

    other = await _invoice(client, h)
    assert (await client.patch(f"{API}/billing/invoices/{other['id']}", headers=h, json={"status": "cancelled"})).status_code == 200
    assert (await client.patch(f"{API}/billing/invoices/{other['id']}", headers=h, json={"status": "draft"})).status_code == 422


async def test_a_follow_up_is_in_the_answer_that_records_it(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "chase@firm.co", strong_password)
    inv = await _invoice(client, h)
    r = await client.post(f"{API}/billing/invoices/{inv['id']}/follow-ups", headers=h,
                          json={"channel": "phone", "remark": "Promised by Friday"})
    assert r.status_code in (200, 201), r.text
    assert [f["remark"] for f in r.json()["follow_ups"]] == ["Promised by Friday"]
    again = await client.post(f"{API}/billing/invoices/{inv['id']}/follow-ups", headers=h,
                              json={"channel": "email", "remark": "Reminder sent"})
    assert {f["remark"] for f in again.json()["follow_ups"]} == {"Promised by Friday", "Reminder sent"}


async def test_the_overdue_list_shows_what_the_overdue_figure_counts(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "late@firm.co", strong_password)
    late = await _invoice(client, h, due_date=(TODAY - timedelta(days=10)).isoformat())
    await client.patch(f"{API}/billing/invoices/{late['id']}", headers=h, json={"status": "sent"})
    await _invoice(client, h, due_date=(TODAY + timedelta(days=10)).isoformat())
    assert (await client.get(f"{API}/billing/summary", headers=h)).json()["overdue_count"] == 1
    listed = (await client.get(f"{API}/billing/invoices", headers=h, params={"status": "overdue"})).json()
    assert [i["id"] for i in listed] == [late["id"]]


async def test_amounts_too_large_are_refused_with_a_message_not_an_error(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "huge@firm.co", strong_password)
    m = await _matter(client, h)
    huge = "99999999999999"
    line = await client.post(f"{API}/billing/invoices", headers=h, json={
        "client_name": "Acme", "line_items": [{"description": "Fees", "quantity": "1", "unit_price": huge}]})
    assert line.status_code == 422
    many = await client.post(f"{API}/billing/invoices", headers=h, json={
        "client_name": "Acme", "tax_rate": "18", "line_items": [{"description": "Fees", "quantity": "1", "unit_price": "9999999999"}]})
    assert many.status_code == 422 and "too large" in many.text
    assert (await client.post(f"{API}/matters/{m['id']}/fees/events", headers=h, json={"description": "Fee", "amount": huge})).status_code == 422
    assert (await client.post(f"{API}/payments/orders", headers=h, json={"amount": 9999999999900})).status_code == 422
    # 3 crore is a fine invoice; it is only too much for one online payment.
    big = await _invoice(client, h, tax_rate="0", line_items=[{"description": "Fees", "quantity": "1", "unit_price": "30000000"}])
    pay = await client.post(f"{API}/billing/invoices/{big['id']}/pay", headers=h)
    assert pay.status_code == 422 and "2,00,00,000" in pay.text


async def test_the_firms_tax_numbers_are_kept_in_capitals_and_checked(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "brand@firm.co", strong_password)
    url = f"{API}/billing/settings/branding"
    saved = await client.put(url, headers=h, json={
        "legal_name": "O'Brien & Sons LLP", "gstin": "09aaafc5678l1zz", "pan": "aaafc5678l", "proforma_prefix": "pf", "invoice_prefix": "ob/26-27"})
    assert saved.status_code == 200, saved.text
    got = (await client.get(url, headers=h)).json()
    assert (got["gstin"], got["pan"], got["proforma_prefix"], got["invoice_prefix"]) == ("09AAAFC5678L1ZZ", "AAAFC5678L", "PF", "OB/26-27")
    for bad in ({"gstin": "not-a-gstin"}, {"pan": "123"}, {"email": "nope"}):
        assert (await client.put(url, headers=h, json=bad)).status_code == 422, bad

    inv = await _invoice(client, h)
    assert inv["invoice_number"].startswith("OB/26-27-")
    # The verification page names the firm the invoice names, not the workspace.
    seen = (await client.get(f"{API}/billing/verify/{inv['verification_code']}")).json()
    assert seen["valid"] is True and seen["firm"] == "O'Brien & Sons LLP"


# ── Time ─────────────────────────────────────────────────────────────────────────────────────────────

async def test_time_written_before_a_rate_was_set_is_priced_at_approval_and_billed_as_shown(client: AsyncClient, strong_password: str) -> None:
    h, me = await _user(client, "time@firm.co", strong_password)
    c = (await client.post(f"{API}/clients", headers=h, json={"kind": "business", "display_name": "Time Client"})).json()
    m = await _matter(client, h, client_id=c["id"], client_name="Time Client")
    entry = await client.post(f"{API}/billing/time-entries", headers=h, json={
        "matter_id": m["id"], "work_date": "2026-12-01", "duration_minutes": 40, "description": "Drafting the reply",
        "activity_type": "Drafting", "billable": True})
    assert entry.status_code == 201, entry.text
    assert float(entry.json()["amount"]) == 0
    eid = entry.json()["id"]
    await client.post(f"{API}/billing/time-entries/{eid}/submit", headers=h)

    stuck = await client.post(f"{API}/billing/time-entries/approve", headers=h, json={"entry_ids": [eid]})
    assert stuck.status_code == 422
    rate = await client.post(f"{API}/rates", headers=h, json={"user_id": me["id"], "basis": "hourly", "amount": 5000, "effective_from": "2026-11-01"})
    assert rate.status_code == 201, rate.text
    # Submitted time cannot be edited: it stayed at nil for good.
    approved = await client.post(f"{API}/billing/time-entries/approve", headers=h, json={"entry_ids": [eid]})
    assert approved.status_code == 204, approved.text
    shown = (await client.get(f"{API}/billing/time-entries/all", headers=h)).json()[0]
    assert Decimal(str(shown["amount"])) == Decimal("3333.33")

    inv = await client.post(f"{API}/billing/time-entries/invoice", headers=h, json={"entry_ids": [eid], "document_type": "proforma", "tax_rate": 0})
    assert inv.status_code == 201, inv.text
    # 0.67 h x 5,000 was 3,350.00 on the invoice against 3,333.33 on the timesheet.
    assert Decimal(str(inv.json()["subtotal"])) == Decimal("3333.33")
    assert "40 min at 5,000.00 an hour" in inv.json()["line_items"][0]["description"]


# ── Clients ──────────────────────────────────────────────────────────────────────────────────────────

async def test_a_blank_send_to_on_the_kyc_link_emails_nobody(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "kyc@firm.co", strong_password)
    c = (await client.post(f"{API}/clients", headers=h, json={
        "kind": "business", "display_name": "Tarang & Co", "trade_name": "Tarang Textiles", "contact_person_name": "Meera Joshi",
        "email": "accounts@tarang.example.com"})).json()
    link_only = await client.post(f"{API}/clients/{c['id']}/kyc", headers=h, json={"send_to_email": None})
    assert link_only.status_code == 201, link_only.text
    assert link_only.json()["sent_to_email"] is None and "/kyc/" in link_only.json()["url"]
    # Saying nothing about the address still means the client's own.
    default = await client.post(f"{API}/clients/{c['id']}/kyc", headers=h, json={})
    assert default.json()["sent_to_email"] == "accounts@tarang.example.com"

    for q in ("textiles", "meera"):
        found = (await client.get(f"{API}/clients", headers=h, params={"q": q})).json()
        assert [x["display_name"] for x in found] == ["Tarang & Co"], q


# ── Online payment only where a gateway exists ──────────────────────────────────────────────────────

async def test_online_payment_is_not_offered_without_a_gateway(client: AsyncClient, strong_password: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import payments as seam
    from app.core.config import settings

    # The rule itself: production with the stand-in provider has no way to take a payment.
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    assert seam.online_payment_available(seam.MockPaymentProvider()) is False
    monkeypatch.undo()
    assert seam.online_payment_available(seam.MockPaymentProvider()) is True

    h, _ = await _user(client, "nogateway@firm.co", strong_password)
    inv = await _invoice(client, h)
    token = (await client.get(f"{API}/billing/invoices/{inv['id']}", headers=h)).json()["payment_token"]
    assert (await client.get(f"{API}/billing/public/invoices/{token}")).json()["online_payment"] is True

    monkeypatch.setattr(seam, "online_payment_available", lambda provider: False)
    assert (await client.get(f"{API}/billing/public/invoices/{token}")).json()["online_payment"] is False
    for call in (client.post(f"{API}/billing/invoices/{inv['id']}/pay", headers=h),
                 client.post(f"{API}/billing/public/invoices/{token}/pay"),
                 client.post(f"{API}/payments/orders", headers=h, json={"amount": 50000})):
        refused = await call
        assert refused.status_code == 422 and "not switched on" in refused.text, refused.text
    # No order is left behind on the firm's Payments screen.
    assert (await client.get(f"{API}/payments", headers=h)).json() == []


# ── Documents ────────────────────────────────────────────────────────────────


async def test_the_top_level_lists_only_files_that_are_in_no_folder(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "folders@example.in", strong_password)
    folder = (await client.post(f"{API}/documents/folders", headers=h, json={"name": "Pleadings"})).json()
    inside = await client.post(f"{API}/documents", headers=h, data={"folder_id": folder["id"]},
                               files={"file": ("plaint.txt", b"plaint", "text/plain")})
    assert inside.status_code == 201, inside.text
    await client.post(f"{API}/documents", headers=h, files={"file": ("loose.txt", b"loose", "text/plain")})

    top = (await client.get(f"{API}/documents", headers=h, params={"root": "true"})).json()
    assert [d["name"] for d in top] == ["loose.txt"]
    opened = (await client.get(f"{API}/documents", headers=h, params={"folder_id": folder["id"]})).json()
    assert [d["name"] for d in opened] == ["plaint.txt"]
    # A search, and one matter's or one client's documents, still look everywhere.
    assert len((await client.get(f"{API}/documents", headers=h)).json()) == 2


async def test_the_client_stays_on_a_document_through_versions_and_check_out(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "docclient@example.in", strong_password)
    c = (await client.post(f"{API}/clients", headers=h, json={"kind": "individual", "display_name": "Priya Sharma"})).json()
    doc = (await client.post(f"{API}/documents", headers=h, data={"client_id": c["id"]},
                             files={"file": ("brief.txt", b"one", "text/plain")})).json()
    out = await client.post(f"{API}/documents/{doc['id']}/checkout", headers=h)
    back = await client.post(f"{API}/documents/{doc['id']}/checkin", headers=h)
    again = await client.post(f"{API}/documents/{doc['id']}/versions", headers=h,
                              files={"file": ("brief.txt", b"two", "text/plain")})
    one = await client.get(f"{API}/documents/{doc['id']}", headers=h)
    for answer in (out, back, again, one):
        assert answer.status_code in (200, 201), answer.text
        assert answer.json()["client_name"] == "Priya Sharma"


async def test_a_document_sent_for_signature_cannot_be_deleted(client: AsyncClient, strong_password: str) -> None:
    h, me = await _user(client, "signed@example.in", strong_password)
    doc = (await client.post(f"{API}/documents", headers=h,
                             files={"file": ("agreement.txt", b"Agreed final wording", "text/plain")})).json()
    other = (await client.post(f"{API}/documents", headers=h,
                               files={"file": ("note.txt", b"a note", "text/plain")})).json()
    sent = await client.post(
        f"{API}/signing/documents/{doc['id']}", headers=h,
        json={"title": "Final agreement", "message": "Please sign", "sequential": True,
              "signers": [{"kind": "internal", "user_id": me["id"], "name": me["full_name"], "email": me["email"]}]},
    )
    assert sent.status_code == 201, sent.text

    refused = await client.delete(f"{API}/documents/{doc['id']}", headers=h)
    assert refused.status_code == 409 and "sent for signature" in refused.text
    assert (await client.get(f"{API}/documents/{doc['id']}", headers=h)).status_code == 200
    assert (await client.delete(f"{API}/documents/{other['id']}", headers=h)).status_code == 204


async def test_todays_diary_does_not_show_yesterdays_deadline(client: AsyncClient, strong_password: str) -> None:
    """The screens ask for "today" as instants: in India the day starts at 18:30 UTC the day before."""
    h, _ = await _user(client, "window@example.in", strong_password)
    m = await _matter(client, h)
    for title, day in (("Yesterday", TODAY - timedelta(days=1)), ("Today", TODAY), ("Day after", TODAY + timedelta(days=1))):
        made = await client.post(f"{API}/matters/{m['id']}/tasks", headers=h, json={"title": title, "due_on": day.isoformat()})
        assert made.status_code == 201, made.text
    start = datetime.combine(TODAY, datetime.min.time()) - timedelta(hours=5, minutes=30)     # 00:00 IST, in UTC
    window = {"start": f"{start.isoformat()}Z", "end": f"{(start + timedelta(days=1)).isoformat()}Z"}
    items = (await client.get(f"{API}/calendar/agenda", headers=h, params=window)).json()
    assert [i["title"] for i in items if i["kind"] == "deadline"] == ["Today"]
