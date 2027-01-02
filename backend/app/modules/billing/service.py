"""Billing service — invoices, line items, GST totals, pay + reconcile."""

from __future__ import annotations

import calendar
import secrets
import uuid
from collections.abc import Iterable
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.core.payments import PaymentProvider
from app.modules.billing.models import (
    RECURRENCE_MONTHS,
    BillingReceipt,
    Invoice,
    InvoiceDocumentType,
    InvoiceFollowUp,
    InvoiceLineItem,
    InvoiceRecurrence,
    InvoiceStatus,
)
from app.modules.billing.repository import BillingRepository
from app.modules.billing.schemas import (
    BillingBranding,
    BillingSummary,
    FollowUpCreate,
    InvoiceCreate,
    InvoiceUpdate,
    LineItemCreate,
    MatterInvoicePrepare,
    ReceiptCreate,
)
from app.modules.clients.models import Client
from app.modules.matters.models import FeeEventKind, FeeEventStatus, Matter, MatterFeeEvent
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.payments.schemas import MOST_ONLINE_PAISE, OrderCreate
from app.modules.payments.service import PaymentService
from app.modules.tenancy.models import Tenant

_CENTS = Decimal("0.01")
# The money columns are Numeric(12, 2): a larger figure used to reach the database and come back as a 500.
MOST_AMOUNT = Decimal("9999999999.99")


def money(value: Decimal) -> Decimal:
    """To the paisa, half a paisa going up (83.325 is 83.33). The default rounding takes it to the even
    digit, 83.32, which is not what an advocate's calculator or the GST rules give."""
    return Decimal(value).quantize(_CENTS, rounding=ROUND_HALF_UP)
_BILLING_SETTINGS_KEY = "billing"


def add_months(start: date, months: int) -> date:
    """Same day `months` later; the 31st becomes the last day of a shorter month."""
    month = start.month - 1 + months
    year, month = start.year + month // 12, month % 12 + 1
    last = calendar.monthrange(year, month)[1]
    return date(year, month, min(start.day, last))


def next_issue_on(
    issue_date: date | None, recurrence: InvoiceRecurrence | str | None, until: date | None, *, after: date | None = None
) -> date | None:
    """When the next copy of a recurring invoice is due: the first period boundary
    after ``after`` (default: the issue date itself), or None once past ``until``."""
    if not recurrence or issue_date is None:
        return None
    months = RECURRENCE_MONTHS[InvoiceRecurrence(recurrence)]
    floor = after or issue_date
    n = 1
    while (candidate := add_months(issue_date, n * months)) <= floor:
        n += 1
    if until is not None and candidate > until:
        return None
    return candidate


def _code() -> str:
    return secrets.token_hex(12).upper()


class BillingService:
    def __init__(self, session: AsyncSession, user_id: uuid.UUID, tenant_id: uuid.UUID) -> None:
        self.session = session
        self.user_id = user_id
        self.tenant_id = tenant_id
        self.repo = BillingRepository(session)

    async def _require(self, invoice_id: uuid.UUID, *, detail: bool = False) -> Invoice:
        invoice = await self.repo.get(self.tenant_id, invoice_id, detail=detail)
        if invoice is None:
            raise NotFoundError("Invoice not found.")
        return invoice

    def _line(self, invoice_id: uuid.UUID, data: LineItemCreate) -> InvoiceLineItem:
        amount = money(data.quantity * data.unit_price)
        if amount > MOST_AMOUNT:
            raise ValidationError("This amount is too large for one line. Split it into smaller lines.")
        return InvoiceLineItem(
            tenant_id=self.tenant_id,
            invoice_id=invoice_id,
            description=data.description,
            quantity=data.quantity,
            unit_price=data.unit_price,
            amount=amount,
        )

    def _apply_totals(self, invoice: Invoice, items: Iterable[InvoiceLineItem]) -> None:
        subtotal = money(sum((item.amount for item in items), Decimal(0)))
        if invoice.supplier_state_code and invoice.supplier_state_code == invoice.place_of_supply_code:
            # Within the state the tax is CGST + SGST, each at half the rate and each rounded on its own:
            # the two are always equal (halving a rounded total left them a paisa apart).
            tax = 2 * money(subtotal * invoice.tax_rate / Decimal(200))
        else:
            tax = money(subtotal * invoice.tax_rate / Decimal(100))
        if subtotal + tax > MOST_AMOUNT:
            raise ValidationError("The total is too large for one document. Split it into smaller documents.")
        invoice.subtotal = subtotal
        invoice.tax_amount = tax
        invoice.total = money(subtotal + tax)

    async def branding(self) -> BillingBranding:
        tenant = await self.session.scalar(select(Tenant).where(Tenant.id == self.tenant_id))
        block = dict((tenant.settings if tenant else {}).get(_BILLING_SETTINGS_KEY) or {})
        if tenant and not block.get("legal_name"):
            block["legal_name"] = tenant.name
        return BillingBranding(
            **{key: value for key, value in block.items() if key in BillingBranding.model_fields}
        )

    async def set_branding(self, data: BillingBranding) -> BillingBranding:
        tenant = await self.session.scalar(select(Tenant).where(Tenant.id == self.tenant_id))
        if tenant is None:
            raise NotFoundError("Organisation not found.")
        settings = dict(tenant.settings or {})
        settings[_BILLING_SETTINGS_KEY] = data.model_dump()
        tenant.settings = settings
        return data

    async def _number(self, kind: InvoiceDocumentType) -> str:
        branding = await self.branding()
        prefix = {
            InvoiceDocumentType.PROFORMA: branding.proforma_prefix,
            InvoiceDocumentType.TAX_INVOICE: branding.invoice_prefix,
            InvoiceDocumentType.CREDIT_NOTE: branding.credit_note_prefix,
        }[kind]
        await self._one_number_at_a_time()
        return f"{prefix}-{await self.repo.next_serial(self.tenant_id, prefix):04d}"

    async def _one_number_at_a_time(self) -> None:
        """Hold this organisation's numbering until the transaction ends.

        The next number is "how many exist, plus one". Two documents made in the same moment (two colleagues,
        or a colleague and the nightly recurring run) counted the same and the second was refused by the
        unique index with a 500. PostgreSQL only: the SQLite the tests use has one writer at a time anyway.
        """
        if self.session.get_bind().dialect.name != "postgresql":
            return
        await self.session.execute(
            text("select pg_advisory_xact_lock(hashtext(:key))"), {"key": f"billing-number:{self.tenant_id}"}
        )

    # ── Invoices ────────────────────────────────────────────────────
    async def _client(self, client_id: uuid.UUID | None) -> Client | None:
        if client_id is None:
            return None
        return await self.session.scalar(select(Client).where(
            Client.id == client_id, Client.tenant_id == self.tenant_id, Client.deleted_at.is_(None)))

    async def _tax_position(self, invoice: Invoice, client: Client | None, tax_rate: Decimal | None) -> None:
        """Copy the client master's tax position onto a new invoice."""
        gstin = (await self.branding()).gstin.strip()
        invoice.supplier_state_code = gstin[:2] if gstin[:2].isdigit() else None
        if client is not None:
            invoice.client_gstin = client.gstin or None
            invoice.gst_treatment = str(client.gst_treatment) if client.gst_treatment else None
            invoice.place_of_supply_code = client.place_of_supply_code or client.state_code
            invoice.reverse_charge = bool(client.reverse_charge)
            if client.tds_applicable and client.tds_rate:
                invoice.tds_section, invoice.tds_rate = client.tds_section, Decimal(str(client.tds_rate)).quantize(_CENTS)
        if tax_rate is None:
            tax_rate = Decimal(0) if client is None or client.reverse_charge else Decimal(18 if client.gst_applicable else 0)
        invoice.tax_rate = Decimal(tax_rate).quantize(_CENTS)

    @staticmethod
    def _check_repeat(recurrence: object, until: date | None, issued: date) -> None:
        """A repetition that ends before it can start repeats nothing: it was accepted and the
        document simply never came again."""
        if recurrence and until is not None and until <= max(issued, date.today()):
            raise ValidationError(
                "“Repeat until” must be a date after today. Leave it empty to repeat without an end."
            )

    async def create_invoice(self, data: InvoiceCreate) -> Invoice:
        self._check_repeat(data.recurrence, data.recur_until, data.issue_date or date.today())
        number = await self._number(data.document_type)
        invoice = Invoice(
            tenant_id=self.tenant_id,
            invoice_number=number,
            document_type=data.document_type,
            client_name=data.client_name,
            client_id=data.client_id,
            matter_id=data.matter_id,
            issue_date=data.issue_date or date.today(),
            due_date=data.due_date,
            currency=data.currency,
            notes=data.notes,
            verification_code=_code(),
            payment_token=secrets.token_urlsafe(24),
            created_by=self.user_id,
            recurrence=data.recurrence,
            recur_until=data.recur_until,
        )
        invoice.next_issue_on = next_issue_on(invoice.issue_date, data.recurrence, data.recur_until)
        await self._tax_position(invoice, await self._client(data.client_id), data.tax_rate)
        invoice.line_items = [self._line(invoice.id, li) for li in data.line_items]
        self.repo.add(invoice)
        self._apply_totals(invoice, invoice.line_items)
        await self.session.flush()
        return await self._require(invoice.id, detail=True)

    async def prepare_matter_invoice(
        self, matter_id: uuid.UUID, data: MatterInvoicePrepare
    ) -> Invoice:
        matter = (
            await self.session.execute(
                select(Matter).where(
                    Matter.id == matter_id,
                    Matter.tenant_id == self.tenant_id,
                    Matter.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if matter is None:
            raise NotFoundError("Matter not found.")
        stmt = select(MatterFeeEvent).where(
            MatterFeeEvent.matter_id == matter_id,
            MatterFeeEvent.tenant_id == self.tenant_id,
            MatterFeeEvent.deleted_at.is_(None),
            MatterFeeEvent.status == FeeEventStatus.UNBILLED,
        )
        if data.event_ids:
            stmt = stmt.where(MatterFeeEvent.id.in_(data.event_ids))
        events = list(
            (await self.session.execute(stmt.order_by(MatterFeeEvent.occurred_on))).scalars().all()
        )
        if not events:
            raise ValidationError("This matter has no selected unbilled fee events.")
        client = await self._client(matter.client_id)
        invoice = await self.create_invoice(
            InvoiceCreate(
                client_id=matter.client_id,
                client_name=client.display_name if client else matter.client_name,
                matter_id=matter.id,
                due_date=data.due_date,
                notes=data.notes,
                line_items=[
                    LineItemCreate(
                        description=(f"Expense: {e.description}" if e.kind == FeeEventKind.EXPENSE else e.description)[:300],
                        quantity=Decimal(1), unit_price=e.amount,
                    )
                    for e in events
                ],
            )
        )
        for event in events:
            event.status = FeeEventStatus.INVOICED
            event.invoice_id = invoice.id
        await self.session.flush()
        return await self._require(invoice.id, detail=True)

    async def list_invoices(
        self,
        status: InvoiceStatus | None,
        limit: int,
        offset: int,
        *,
        client_id: uuid.UUID | None = None,
        matter_id: uuid.UUID | None = None,
    ) -> list[Invoice]:
        return await self.repo.list(
            self.tenant_id, status, limit, offset, client_id=client_id, matter_id=matter_id
        )

    async def pending_invoices(self, limit: int = 100, offset: int = 0) -> list[Invoice]:
        return await self.repo.list_pending(self.tenant_id, limit, offset)

    async def summary(self) -> BillingSummary:
        count, outstanding, overdue, follow_ups = await self.repo.pending_figures(
            self.tenant_id, date.today()
        )
        return BillingSummary(
            pending_count=count,
            pending_total=money(outstanding),
            overdue_count=overdue,
            follow_ups_due=follow_ups,
            receipts_total=money(await self.repo.receipts_total(self.tenant_id)),
        )

    async def get_invoice(self, invoice_id: uuid.UUID) -> Invoice:
        return await self._require(invoice_id, detail=True)

    async def update_invoice(self, invoice_id: uuid.UUID, data: InvoiceUpdate) -> Invoice:
        invoice = await self._require(invoice_id, detail=True)
        if data.status is not None and data.status != invoice.status:
            self._check_status_change(invoice, data.status)
        for field, value in data.model_dump(exclude_unset=True).items():
            if field == "reverse_charge" and value is None:
                continue
            if field in ("tax_rate", "tds_rate") and value is not None:
                value = Decimal(value).quantize(_CENTS)
            setattr(invoice, field, value)
        if "tax_rate" in data.model_dump(exclude_unset=True):
            if invoice.tax_rate is None:  # "from the client" again
                await self._tax_position(invoice, await self._client(invoice.client_id), None)
            self._apply_totals(invoice, invoice.line_items)  # tax changed → recompute
        if data.model_fields_set & {"recurrence", "recur_until"}:
            self._check_repeat(invoice.recurrence, invoice.recur_until, invoice.issue_date)
            # The next copy falls on the first period boundary after today.
            invoice.next_issue_on = next_issue_on(
                invoice.issue_date, invoice.recurrence, invoice.recur_until, after=date.today()
            )
        return await self._require(invoice_id, detail=True)

    @staticmethod
    def _check_status_change(invoice: Invoice, to: InvoiceStatus) -> None:
        """A status must agree with the money. It used to be settable to anything: "paid" with nothing
        received (the document then left Pending collection), or a paid or cancelled one back to draft."""
        if invoice.status == InvoiceStatus.CANCELLED:
            raise ValidationError("A cancelled document cannot be reopened. Create a new one.")
        if invoice.status == InvoiceStatus.PAID:
            raise ValidationError("A paid document cannot be changed. Issue a credit note to reverse it.")
        if to == InvoiceStatus.PAID and (invoice.total <= 0 or invoice.amount_paid < invoice.total):
            raise ValidationError(
                "Record the receipt instead: a document becomes paid when the full amount is received."
            )
        if to == InvoiceStatus.DRAFT and invoice.amount_paid > 0:
            raise ValidationError("A document with a receipt against it cannot go back to draft.")
        if to == InvoiceStatus.CANCELLED and invoice.amount_paid > 0:
            raise ValidationError("A document with a receipt against it cannot be cancelled.")

    async def delete_invoice(self, invoice_id: uuid.UUID) -> None:
        invoice = await self._require(invoice_id)
        invoice.deleted_at = datetime.now(UTC)

    # ── Follow-up / collections ─────────────────────────────────────
    async def add_follow_up(self, invoice_id: uuid.UUID, data: FollowUpCreate) -> Invoice:
        invoice = await self._require(invoice_id, detail=True)
        row = InvoiceFollowUp(
            tenant_id=self.tenant_id,
            invoice_id=invoice.id,
            channel=data.channel,
            remark=data.remark,
            outcome=data.outcome,
            next_follow_up_on=data.next_follow_up_on,
            created_by=self.user_id,
        )
        self.repo.add(row)
        invoice.last_follow_up_at = datetime.now(UTC)
        invoice.next_follow_up_on = data.next_follow_up_on
        await self.session.flush()
        # The invoice's log is already loaded: read it again, or the answer comes back without the new entry
        # (it showed only after a reload of the page).
        await self.session.refresh(invoice, attribute_names=["follow_ups"])
        return await self._require(invoice.id, detail=True)

    async def list_follow_ups(self, limit: int, offset: int) -> list[InvoiceFollowUp]:
        return await self.repo.list_follow_ups(self.tenant_id, limit, offset)

    async def list_receipts(self, limit: int, offset: int) -> list[BillingReceipt]:
        return await self.repo.list_receipts(self.tenant_id, limit, offset)

    async def _new_receipt(
        self,
        invoice: Invoice,
        *,
        amount: Decimal,
        received_on: date,
        payment_method: str,
        reference: str | None,
        remarks: str | None,
        payment_id: uuid.UUID | None = None,
    ) -> BillingReceipt:
        branding = await self.branding()
        await self._one_number_at_a_time()
        serial = await self.repo.next_serial(self.tenant_id, branding.receipt_prefix, receipts=True)
        receipt = BillingReceipt(
            tenant_id=self.tenant_id,
            receipt_number=f"{branding.receipt_prefix}-{serial:04d}",
            invoice_id=invoice.id,
            payment_id=payment_id,
            amount=money(amount),
            received_on=received_on,
            payment_method=payment_method,
            reference=reference,
            remarks=remarks,
            verification_code=_code(),
            created_by=self.user_id,
            invoice=invoice,
        )
        self.repo.add(receipt)
        await self.session.flush()
        return receipt

    async def record_receipt(self, invoice_id: uuid.UUID, data: ReceiptCreate) -> Invoice:
        invoice = await self._require(invoice_id, detail=True)
        balance = invoice.total - invoice.amount_paid
        if data.amount > balance:
            raise ValidationError("Receipt amount cannot exceed the outstanding balance.")
        await self._new_receipt(
            invoice,
            amount=data.amount,
            received_on=data.received_on or date.today(),
            payment_method=data.payment_method,
            reference=data.reference,
            remarks=data.remarks,
        )
        invoice.amount_paid = money(invoice.amount_paid + data.amount)
        await self._complete_paid_document(invoice)
        await self.session.flush()
        return await self._require(invoice.id, detail=True)

    async def _complete_paid_document(self, invoice: Invoice) -> Invoice | None:
        if invoice.total <= 0 or invoice.amount_paid < invoice.total:
            return None
        invoice.status = InvoiceStatus.PAID
        if invoice.document_type != InvoiceDocumentType.PROFORMA:
            return None
        if invoice.converted_invoice_id:
            return await self._require(invoice.converted_invoice_id, detail=True)
        tax_invoice = await self.create_invoice(
            InvoiceCreate(
                client_name=invoice.client_name,
                client_id=invoice.client_id,
                matter_id=invoice.matter_id,
                issue_date=date.today(),
                due_date=date.today(),
                currency=invoice.currency,
                tax_rate=invoice.tax_rate,
                notes=f"Automatically issued against paid proforma {invoice.invoice_number}.",
                document_type=InvoiceDocumentType.TAX_INVOICE,
                line_items=[
                    LineItemCreate(
                        description=item.description,
                        quantity=item.quantity,
                        unit_price=item.unit_price,
                    )
                    for item in invoice.line_items
                ],
            )
        )
        tax_invoice.status = InvoiceStatus.PAID
        tax_invoice.amount_paid = invoice.amount_paid
        tax_invoice.source_proforma_id = invoice.id
        invoice.converted_invoice_id = tax_invoice.id
        for receipt in invoice.receipts:
            receipt.invoice_id = tax_invoice.id
        await self.session.flush()
        return tax_invoice

    # ── Line items ──────────────────────────────────────────────────
    async def add_line_item(self, invoice_id: uuid.UUID, data: LineItemCreate) -> Invoice:
        invoice = await self._require(invoice_id, detail=True)
        if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.SENT):
            raise ValidationError("Line items can only change on a draft or sent invoice.")
        invoice.line_items.append(self._line(invoice.id, data))
        self._apply_totals(invoice, invoice.line_items)
        await self.session.flush()
        return await self._require(invoice_id, detail=True)

    async def remove_line_item(self, item_id: uuid.UUID) -> Invoice:
        item = await self.repo.get_line_item(self.tenant_id, item_id)
        if item is None:
            raise NotFoundError("Line item not found.")
        invoice = await self._require(item.invoice_id, detail=True)
        if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.SENT):
            raise ValidationError("Line items can only change on a draft or sent invoice.")
        remaining = [li for li in invoice.line_items if li.id != item_id]
        left = sum((li.amount for li in remaining), Decimal(0))
        if invoice.amount_paid > 0 and left * (1 + invoice.tax_rate / Decimal(100)) < invoice.amount_paid:
            raise ValidationError("Removing this line would leave the total below what has been received.")
        await self.repo.delete(item)
        self._apply_totals(invoice, remaining)
        await self.session.flush()
        return await self._require(item.invoice_id, detail=True)

    # ── Payment ─────────────────────────────────────────────────────
    async def pay(self, invoice_id: uuid.UUID, provider: PaymentProvider) -> Payment:
        invoice = await self._require(invoice_id)
        if invoice.status == InvoiceStatus.CANCELLED:
            raise ValidationError("This invoice is cancelled.")
        balance = invoice.total - invoice.amount_paid
        if balance <= 0:
            raise ValidationError("This invoice is already fully paid.")
        if balance * 100 > MOST_ONLINE_PAISE:
            raise ValidationError(
                "Online payment takes up to ₹2,00,00,000 at a time. Record a larger amount as a receipt "
                "(bank transfer or cheque)."
            )
        payments = PaymentService(self.session, self.user_id, self.tenant_id, provider)
        return await payments.create_order(
            OrderCreate(
                amount=int((balance * 100).to_integral_value()),  # rupees → paise
                currency=invoice.currency,
                description=f"Invoice {invoice.invoice_number}",
                receipt=invoice.invoice_number,
                matter_id=invoice.matter_id,
                invoice_id=invoice.id,
            )
        )

    async def reconcile(self, invoice_id: uuid.UUID) -> Invoice:
        invoice = await self._require(invoice_id, detail=True)
        payments = list(
            (
                await self.session.execute(
                    select(Payment).where(
                        Payment.tenant_id == self.tenant_id,
                        Payment.invoice_id == invoice_id,
                        Payment.status == PaymentStatus.PAID,
                    )
                )
            )
            .scalars()
            .all()
        )
        for payment in payments:
            if await self.repo.receipt_for_payment(self.tenant_id, payment.id) is None:
                await self._new_receipt(
                    invoice,
                    amount=Decimal(payment.amount) / Decimal(100),
                    received_on=payment.paid_at.date() if payment.paid_at else date.today(),
                    payment_method=payment.provider,
                    reference=payment.provider_payment_id,
                    remarks="Automatically generated from online payment.",
                    payment_id=payment.id,
                )
        await self.session.flush()
        fresh = await self._require(invoice_id, detail=True)
        fresh.amount_paid = money(sum((row.amount for row in fresh.receipts), Decimal(0)))
        await self._complete_paid_document(fresh)
        await self.session.flush()
        return await self._require(invoice_id, detail=True)
