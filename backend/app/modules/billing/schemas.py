"""Pydantic schemas for the billing module."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.billing.models import (
    InvoiceDocumentType,
    InvoiceRecurrence,
    InvoiceStatus,
    TimeEntrySource,
    TimeEntryStatus,
)


class LineItemCreate(BaseModel):
    description: str = Field(min_length=1, max_length=300)
    # The columns are Numeric(10, 2) and Numeric(12, 2): anything larger used to answer 500.
    quantity: Decimal = Field(default=Decimal(1), gt=0, le=Decimal("99999999.99"))
    unit_price: Decimal = Field(ge=0, le=Decimal("9999999999.99"))


class MatterInvoicePrepare(BaseModel):
    event_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=5000)


class LineItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal


class InvoiceCreate(BaseModel):
    client_name: str = Field(min_length=1, max_length=200)
    client_id: uuid.UUID | None = None
    matter_id: uuid.UUID | None = None
    issue_date: date | None = None
    due_date: date | None = None
    currency: str = Field(default="INR", min_length=3, max_length=3)
    # Left out: from the client master (0 under reverse charge, 18 when the client
    # is GST-applicable, else 0); 0 without a client.
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100)
    notes: str | None = Field(default=None, max_length=5000)
    line_items: list[LineItemCreate] = Field(default_factory=list, max_length=100)
    document_type: InvoiceDocumentType = InvoiceDocumentType.TAX_INVOICE
    # Raise this document again every period (a draft copy, same lines) until recur_until.
    recurrence: InvoiceRecurrence | None = None
    recur_until: date | None = None


class InvoiceUpdate(BaseModel):
    client_name: str | None = Field(default=None, min_length=1, max_length=200)
    status: InvoiceStatus | None = None
    recurrence: InvoiceRecurrence | None = None   # null stops the repetition
    recur_until: date | None = None
    issue_date: date | None = None
    due_date: date | None = None
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100)
    notes: str | None = Field(default=None, max_length=5000)
    reverse_charge: bool | None = None
    place_of_supply_code: str | None = Field(default=None, pattern="^[0-9]{2}$")
    tds_section: str | None = Field(default=None, max_length=10)
    tds_rate: Decimal | None = Field(default=None, ge=0, le=100)


class InvoiceTaxFields(BaseModel):
    """The client's tax position as it stood when the invoice was made."""

    client_gstin: str | None = None
    gst_treatment: str | None = None
    place_of_supply_code: str | None = None
    place_of_supply: str | None = None
    supplier_state_code: str | None = None
    reverse_charge: bool = False
    tax_split: dict[str, Decimal] | None = None
    tds_section: str | None = None
    tds_rate: Decimal | None = None
    tds_amount: Decimal | None = None


class InvoiceRead(InvoiceTaxFields):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    invoice_number: str
    document_type: InvoiceDocumentType
    client_name: str
    client_id: uuid.UUID | None
    matter_id: uuid.UUID | None
    status: InvoiceStatus
    issue_date: date | None
    due_date: date | None
    currency: str
    tax_rate: Decimal
    subtotal: Decimal
    tax_amount: Decimal
    total: Decimal
    amount_paid: Decimal
    notes: str | None
    verification_code: str
    payment_token: str
    source_proforma_id: uuid.UUID | None
    converted_invoice_id: uuid.UUID | None
    next_follow_up_on: date | None
    last_follow_up_at: datetime | None
    recurrence: InvoiceRecurrence | None = None
    recur_until: date | None = None
    next_issue_on: date | None = None
    recurring_from_id: uuid.UUID | None = None
    created_at: datetime


class FollowUpCreate(BaseModel):
    channel: str = Field(default="phone", min_length=2, max_length=24)
    remark: str = Field(min_length=2, max_length=5000)
    outcome: str | None = Field(default=None, max_length=300)
    next_follow_up_on: date | None = None


class FollowUpRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    invoice_id: uuid.UUID
    channel: str
    remark: str
    outcome: str | None
    next_follow_up_on: date | None
    created_at: datetime


class ReceiptCreate(BaseModel):
    amount: Decimal = Field(gt=0)
    received_on: date | None = None
    payment_method: str = Field(default="bank_transfer", min_length=2, max_length=40)
    reference: str | None = Field(default=None, max_length=160)
    remarks: str | None = Field(default=None, max_length=2000)


class ReceiptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    receipt_number: str
    invoice_id: uuid.UUID
    payment_id: uuid.UUID | None
    amount: Decimal
    received_on: date
    payment_method: str
    reference: str | None
    remarks: str | None
    verification_code: str
    created_at: datetime


class InvoiceDetail(InvoiceRead):
    line_items: list[LineItemRead] = Field(default_factory=list)
    follow_ups: list[FollowUpRead] = Field(default_factory=list)
    receipts: list[ReceiptRead] = Field(default_factory=list)


class BillingSummary(BaseModel):
    pending_count: int
    pending_total: Decimal
    overdue_count: int
    follow_ups_due: int
    receipts_total: Decimal


_GSTIN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_PAN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class BillingBranding(BaseModel):
    template_id: str = Field(default="classic", pattern="^(classic|modern|minimal)$")
    legal_name: str = Field(default="", max_length=200)
    address: str = Field(default="", max_length=1000)
    email: str = Field(default="", max_length=320)
    phone: str = Field(default="", max_length=40)
    gstin: str = Field(default="", max_length=20)
    pan: str = Field(default="", max_length=20)
    logo_url: str = Field(default="", max_length=500)
    accent_color: str = Field(default="#215dcc", pattern="^#[0-9A-Fa-f]{6}$")
    bank_details: str = Field(default="", max_length=2000)
    payment_terms: str = Field(default="Payment due within 15 days.", max_length=1000)
    footer: str = Field(default="This is a system-generated document.", max_length=1000)
    signature_name: str = Field(default="", max_length=200)
    proforma_prefix: str = Field(default="PF", min_length=1, max_length=10)
    invoice_prefix: str = Field(default="INV", min_length=1, max_length=10)
    credit_note_prefix: str = Field(default="CN", min_length=1, max_length=10)
    receipt_prefix: str = Field(default="RCT", min_length=1, max_length=10)

    # The screen shows these in capitals whatever is typed; they were stored, and printed on every
    # invoice, exactly as typed ("gstin: 09aaafc5678l1zz", documents numbered "pf-0001").
    @field_validator("gstin", "pan", "proforma_prefix", "invoice_prefix", "credit_note_prefix", "receipt_prefix", mode="before")
    @classmethod
    def _capitals(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("gstin")
    @classmethod
    def _gstin(cls, value: str) -> str:
        # A GSTIN that is not one silently took the CGST/SGST/IGST lines off every invoice.
        if value and not _GSTIN.match(value):
            raise ValueError("This is not a GSTIN (15 characters, for example 09ABCDE1234F1Z5). Leave it blank if the firm has none.")
        return value

    @field_validator("pan")
    @classmethod
    def _pan(cls, value: str) -> str:
        if value and not _PAN.match(value):
            raise ValueError("This is not a PAN (10 characters, for example ABCDE1234F).")
        return value

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        value = value.strip()
        if value and not _EMAIL.match(value):
            raise ValueError("This is not an email address.")
        return value


class PublicInvoiceRead(InvoiceTaxFields):
    invoice_number: str
    document_type: InvoiceDocumentType
    client_name: str
    status: InvoiceStatus
    issue_date: date | None
    due_date: date | None
    currency: str
    subtotal: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    total: Decimal
    amount_paid: Decimal
    notes: str | None
    verification_code: str
    line_items: list[LineItemRead]
    branding: BillingBranding
    # False when no payment gateway is configured: the page then shows no "Pay securely" button.
    online_payment: bool = True


class BillingVerification(BaseModel):
    valid: bool
    document_type: InvoiceDocumentType | str
    number: str
    firm: str
    client_name: str | None = None
    issue_date: date | None = None
    received_on: date | None = None
    total: Decimal
    currency: str
    status: str


class TimeEntryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    matter_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    work_date: date
    duration_minutes: int = Field(ge=1, le=1440)
    description: str = Field(min_length=2, max_length=5000)
    activity_type: str = Field(default="Professional work", min_length=2, max_length=80)
    billable: bool = True


class TimeEntryUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    matter_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    work_date: date | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    description: str | None = Field(default=None, min_length=2, max_length=5000)
    activity_type: str | None = Field(default=None, min_length=2, max_length=80)
    billable: bool | None = None


class TimeEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID
    counsel_name: str = ""
    matter_id: uuid.UUID | None
    matter_number: str | None = None
    client_id: uuid.UUID | None
    client_name: str | None = None
    invoice_id: uuid.UUID | None
    work_date: date
    duration_minutes: int
    description: str
    activity_type: str
    billable: bool
    hourly_rate: Decimal
    amount: Decimal
    status: TimeEntryStatus
    source: TimeEntrySource
    rejection_reason: str | None
    created_at: datetime


class TimeEntryReject(BaseModel):
    entry_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=2, max_length=500)


class TimeEntryIds(BaseModel):
    entry_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class TimeInvoiceCreate(BaseModel):
    entry_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    document_type: InvoiceDocumentType = InvoiceDocumentType.PROFORMA
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100)  # None: from the client master
    due_date: date | None = None
    notes: str | None = Field(default=None, max_length=5000)


class TimeImportRow(BaseModel):
    row_number: int
    work_date: date | None = None
    counsel_email: str = ""
    matter_number: str = ""
    client_name: str = ""
    duration_minutes: int = 0
    description: str = ""
    activity_type: str = "Professional work"
    billable: bool = True
    errors: list[str] = Field(default_factory=list)


class TimeImportPreview(BaseModel):
    filename: str
    rows: list[TimeImportRow]
    valid_count: int
    error_count: int


class TimeImportCommit(BaseModel):
    rows: list[TimeImportRow] = Field(min_length=1, max_length=1000)
