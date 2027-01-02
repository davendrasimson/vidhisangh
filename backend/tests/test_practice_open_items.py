"""The open items of the practice-tools test of 2 January 2027, corrected: billing figures, the invoice
form's rules, analytics, the audit log's names, and feature switches that do what they say."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.core.config import settings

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


async def _invoice(client: AsyncClient, h: dict, **more: object) -> dict:
    body = {"client_name": "Acme", "tax_rate": "0",
            "line_items": [{"description": "Fees", "quantity": "1", "unit_price": "1000"}], **more}
    r = await client.post(f"{API}/billing/invoices", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def _receive(client: AsyncClient, h: dict, invoice_id: str, amount: str, **more: object) -> dict:
    r = await client.post(f"{API}/billing/invoices/{invoice_id}/receipts", headers=h,
                          json={"amount": amount, "payment_method": "upi", **more})
    assert r.status_code in (200, 201), r.text
    return r.json()


# ── Billing ──────────────────────────────────────────────────────────────────────────────────────────


async def test_the_billing_figures_count_every_pending_document(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "figures@firm.co", strong_password)
    late = await _invoice(client, h, issue_date=(TODAY - timedelta(days=40)).isoformat(),
                          due_date=(TODAY - timedelta(days=10)).isoformat())
    part = await _invoice(client, h)
    await _receive(client, h, part["id"], "400")
    paid = await _invoice(client, h)
    await _receive(client, h, paid["id"], "1000")
    gone = await _invoice(client, h)
    assert (await client.patch(f"{API}/billing/invoices/{gone['id']}", headers=h, json={"status": "cancelled"})).status_code == 200

    summary = (await client.get(f"{API}/billing/summary", headers=h)).json()
    assert summary["pending_count"] == 2
    assert Decimal(str(summary["pending_total"])) == Decimal("1600.00")
    assert summary["overdue_count"] == 1
    assert Decimal(str(summary["receipts_total"])) == Decimal("1400.00")

    # The pending list is paged like every other list, and holds pending documents only.
    first = (await client.get(f"{API}/billing/invoices/pending", headers=h, params={"page": 1, "size": 1})).json()
    second = (await client.get(f"{API}/billing/invoices/pending", headers=h, params={"page": 2, "size": 1})).json()
    third = (await client.get(f"{API}/billing/invoices/pending", headers=h, params={"page": 3, "size": 1})).json()
    assert {first[0]["id"], second[0]["id"]} == {late["id"], part["id"]} and third == []


async def test_a_repetition_cannot_end_before_it_starts(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "repeat@firm.co", strong_password)
    body = {"client_name": "Acme", "line_items": [{"description": "Retainer", "quantity": "1", "unit_price": "5000"}],
            "recurrence": "monthly"}
    past = await client.post(f"{API}/billing/invoices", headers=h,
                             json={**body, "recur_until": (TODAY - timedelta(days=1)).isoformat()})
    assert past.status_code == 422 and "Repeat until" in past.text
    ahead = await client.post(f"{API}/billing/invoices", headers=h,
                              json={**body, "recur_until": (TODAY + timedelta(days=200)).isoformat()})
    assert ahead.status_code == 201, ahead.text
    later = await client.patch(f"{API}/billing/invoices/{ahead.json()['id']}", headers=h,
                               json={"recur_until": TODAY.isoformat()})
    assert later.status_code == 422
    # No end at all is allowed.
    assert (await client.post(f"{API}/billing/invoices", headers=h, json=body)).status_code == 201


# ── Analytics ────────────────────────────────────────────────────────────────────────────────────────


async def test_a_draft_is_not_billed_and_money_is_counted_when_it_came_in(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "figures2@firm.co", strong_password)
    last_month = (TODAY.replace(day=1) - timedelta(days=1)).replace(day=5)
    await _invoice(client, h)                                                        # a draft: not billed
    sent = await _invoice(client, h, issue_date=last_month.isoformat())
    assert (await client.patch(f"{API}/billing/invoices/{sent['id']}", headers=h, json={"status": "sent"})).status_code == 200
    await _receive(client, h, sent["id"], "600", received_on=TODAY.isoformat())    # paid this month

    data = (await client.get(f"{API}/analytics/overview", headers=h)).json()
    assert data["revenue"]["invoice_count"] == 1
    assert data["revenue"]["total_invoiced"] == 1000.0
    assert data["revenue"]["total_collected"] == 600.0
    trend = {p["month"]: p for p in data["revenue_trend"]}
    assert trend[last_month.strftime("%Y-%m")]["invoiced"] == 1000.0
    assert trend[last_month.strftime("%Y-%m")]["collected"] == 0.0
    assert trend[TODAY.strftime("%Y-%m")]["collected"] == 600.0


async def test_a_paid_proforma_and_its_tax_invoice_are_counted_once(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "proforma@firm.co", strong_password)
    proforma = await _invoice(client, h, document_type="proforma")
    assert (await client.patch(f"{API}/billing/invoices/{proforma['id']}", headers=h, json={"status": "sent"})).status_code == 200
    paid = await _receive(client, h, proforma["id"], "1000")
    assert paid["converted_invoice_id"]
    revenue = (await client.get(f"{API}/analytics/overview", headers=h)).json()["revenue"]
    assert revenue["invoice_count"] == 1
    assert revenue["total_invoiced"] == 1000.0 and revenue["total_collected"] == 1000.0


async def test_hearings_within_seven_days_count_the_seventh_day(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "seven@firm.co", strong_password)
    matter = (await client.post(f"{API}/matters", headers=h, json={"title": "A v. B", "client_name": "A"})).json()
    midday = datetime.combine(TODAY, datetime.min.time(), tzinfo=UTC) + timedelta(hours=6)
    for days in (7, 8, 30, 31):
        made = await client.post(f"{API}/matters/{matter['id']}/hearings", headers=h,
                                 json={"scheduled_on": (midday + timedelta(days=days)).isoformat(), "purpose": "Hearing"})
        assert made.status_code == 201, made.text
    figures = (await client.get(f"{API}/analytics/overview", headers=h)).json()["productivity"]
    assert figures["hearings_next_7d"] == 1 and figures["upcoming_hearings"] == 3


# ── Audit log ────────────────────────────────────────────────────────────────────────────────────────


async def test_the_audit_log_names_who_acted(client: AsyncClient, strong_password: str) -> None:
    h, me = await _user(client, "audit@firm.co", strong_password)
    doc = (await client.post(f"{API}/documents", headers=h,
                             files={"file": ("agreement.txt", b"Agreed final wording", "text/plain")})).json()
    sent = await client.post(
        f"{API}/signing/documents/{doc['id']}", headers=h,
        json={"title": "Final agreement", "message": "Please sign", "sequential": True,
              "signers": [{"kind": "internal", "user_id": me["id"], "name": me["full_name"], "email": me["email"]}]},
    )
    assert sent.status_code == 201, sent.text
    entries = (await client.get(f"{API}/admin/audit", headers=h, params={"size": 100})).json()
    acted = [e for e in entries if e["actor_id"]]
    assert acted and all(e["actor_label"] for e in acted)
    assert any(e["actor_label"] == "Adv. Tester" for e in acted)
    assert (await client.get(f"{API}/admin/audit/verify", headers=h)).json()["ok"] is True


# ── Feature switches ─────────────────────────────────────────────────────────────────────────────────


async def test_the_analytics_switch_closes_analytics(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "switch@firm.co", strong_password)
    assert (await client.get(f"{API}/analytics/overview", headers=h)).status_code == 200
    off = await client.put(f"{API}/admin/feature-flags/analytics", headers=h, json={"enabled": False})
    assert off.status_code == 200, off.text
    assert (await client.get(f"{API}/analytics/overview", headers=h)).status_code == 403
    await client.put(f"{API}/admin/feature-flags/analytics", headers=h, json={"enabled": True})
    assert (await client.get(f"{API}/analytics/overview", headers=h)).status_code == 200


async def test_the_portal_switch_closes_the_clients_link_too(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "portal@firm.co", strong_password)
    matter = (await client.post(f"{API}/matters", headers=h, json={"title": "A v. B", "client_name": "A"})).json()
    access = await client.post(f"{API}/portal/access", headers=h,
                               json={"matter_id": matter["id"], "client_name": "Acme Ltd", "client_email": "gc@acme.co"})
    assert access.status_code == 201, access.text
    link = f"{API}/portal/client/{access.json()['token']}"
    assert (await client.get(link)).status_code == 200
    await client.put(f"{API}/admin/feature-flags/client_portal", headers=h, json={"enabled": False})
    closed = await client.get(link)
    assert closed.status_code == 404 and "switched off" in closed.text
    await client.put(f"{API}/admin/feature-flags/client_portal", headers=h, json={"enabled": True})
    assert (await client.get(link)).status_code == 200


async def test_retired_areas_are_not_offered(client: AsyncClient, strong_password: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The product as it runs (network first): no switches, key scopes or samples for what is not in it."""
    monkeypatch.setattr(settings, "NETWORK_ONLY", True)
    h, _ = await _user(client, "retired@firm.co", strong_password, sample=True)

    switches = {f["key"] for f in (await client.get(f"{API}/admin/feature-flags", headers=h)).json()}
    assert switches == {"client_portal", "analytics", "online_payments"}

    scopes = (await client.get(f"{API}/api-keys/scopes", headers=h)).json()
    assert "matter:read" in scopes
    assert not [s for s in scopes if s.split(":")[0] in ("research", "knowledge", "marketplace", "news", "ai")]

    sample = (await client.get(f"{API}/sample-data", headers=h)).json()
    assert sample["counts"].get("matters") == 3
    assert "knowledge" not in sample["counts"] and "marketplace" not in sample["counts"]
    cleared = await client.post(f"{API}/sample-data/delete", headers=h, json={"confirmed": True})
    assert cleared.status_code == 200 and cleared.json()["counts"] == {}


# ── Contact details ──────────────────────────────────────────────────────────────────────────────────


async def test_a_bad_email_or_phone_is_refused_on_a_lead(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "contact@firm.co", strong_password)
    for body in ({"name": "Ram", "email": "ram@"}, {"name": "Ram", "phone": "98765"}, {"name": "Ram", "phone": "call after 6"}):
        refused = await client.post(f"{API}/crm/leads", headers=h, json=body)
        assert refused.status_code == 422, body
    lead = await client.post(f"{API}/crm/leads", headers=h, json={"name": "Ram", "email": " Ram@Example.IN ", "phone": "+91 98765 43210"})
    assert lead.status_code == 201, lead.text
    assert lead.json()["email"] == "ram@example.in" and lead.json()["phone"] == "+91 98765 43210"
    assert (await client.patch(f"{API}/crm/leads/{lead.json()['id']}", headers=h, json={"email": "nobody"})).status_code == 422
    assert (await client.patch(f"{API}/crm/leads/{lead.json()['id']}", headers=h, json={"email": "", "phone": ""})).status_code == 200

    # The client master keeps its own way: the record is saved and its problems are listed for the firm
    # (`client_issues`), so a client filling the KYC form is never turned away by a typing slip.
    made = await client.post(f"{API}/clients", headers=h, json={"kind": "individual", "display_name": "Priya", "mobile": "12"})
    assert made.status_code == 201, made.text
    assert any(i["field"] == "mobile" for i in made.json()["issues"])


# ── Documents and signing ────────────────────────────────────────────────────────────────────────────


async def test_a_new_version_of_another_kind_takes_the_new_ending(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "versions@firm.co", strong_password)
    doc = (await client.post(f"{API}/documents", headers=h,
                             files={"file": ("agreement.txt", b"first wording", "text/plain")})).json()
    same = await client.post(f"{API}/documents/{doc['id']}/versions", headers=h,
                             files={"file": ("final v2.txt", b"second wording", "text/plain")})
    assert same.status_code == 201 and same.json()["name"] == "agreement.txt"
    pdf = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n"
    other = await client.post(f"{API}/documents/{doc['id']}/versions", headers=h,
                              files={"file": ("signed copy.pdf", pdf, "application/pdf")})
    assert other.status_code == 201, other.text
    assert other.json()["name"] == "agreement.pdf" and other.json()["version_count"] == 3


async def test_the_signing_certificate_gives_the_time_in_india() -> None:
    from app.modules.signing.service import _when

    assert _when(datetime(2027, 1, 2, 9, 45, tzinfo=UTC)) == "02/01/2027, 03:15 PM IST (2027-01-02T09:45:00+00:00)"
    assert _when(datetime(2027, 1, 2, 9, 45)).startswith("02/01/2027, 03:15 PM IST")


async def test_a_removed_hearing_is_not_shown_to_the_client(client: AsyncClient, strong_password: str) -> None:
    h, _ = await _user(client, "portalhearing@firm.co", strong_password)
    matter = (await client.post(f"{API}/matters", headers=h, json={"title": "A v. B", "client_name": "A"})).json()
    when = datetime.now(UTC) + timedelta(days=3)
    kept = (await client.post(f"{API}/matters/{matter['id']}/hearings", headers=h,
                              json={"scheduled_on": when.isoformat(), "purpose": "Arguments"})).json()
    wrong = (await client.post(f"{API}/matters/{matter['id']}/hearings", headers=h,
                               json={"scheduled_on": (when + timedelta(days=9)).isoformat(), "purpose": "Entered by mistake"})).json()
    access = await client.post(f"{API}/portal/access", headers=h,
                               json={"matter_id": matter["id"], "client_name": "Acme Ltd", "client_email": "gc@acme.co"})
    link = f"{API}/portal/client/{access.json()['token']}"
    assert len((await client.get(link)).json()["hearings"]) == 2
    assert (await client.delete(f"{API}/matters/hearings/{wrong['id']}", headers=h)).status_code == 204
    shown = (await client.get(link)).json()["hearings"]
    assert [x["purpose"] for x in shown] == ["Arguments"] and kept["id"]
