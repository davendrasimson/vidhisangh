"""Data-access layer for billing. Filters by ``tenant_id`` alongside RLS."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.billing.models import (
    BillingReceipt,
    Invoice,
    InvoiceDocumentType,
    InvoiceFollowUp,
    InvoiceLineItem,
    InvoiceStatus,
)


class BillingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, obj: object) -> None:
        self.session.add(obj)

    async def delete(self, obj: object) -> None:
        await self.session.delete(obj)

    async def count(self, tenant_id: uuid.UUID) -> int:
        res = await self.session.execute(
            select(func.count()).select_from(Invoice).where(Invoice.tenant_id == tenant_id)
        )
        return int(res.scalar_one())

    async def get(
        self, tenant_id: uuid.UUID, invoice_id: uuid.UUID, *, detail: bool = False
    ) -> Invoice | None:
        stmt = select(Invoice).where(
            Invoice.id == invoice_id,
            Invoice.tenant_id == tenant_id,
            Invoice.deleted_at.is_(None),
        )
        if detail:
            stmt = stmt.options(
                selectinload(Invoice.line_items),
                selectinload(Invoice.follow_ups),
                selectinload(Invoice.receipts),
            )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def list(
        self,
        tenant_id: uuid.UUID,
        status: InvoiceStatus | None,
        limit: int,
        offset: int,
        *,
        client_id: uuid.UUID | None = None,
        matter_id: uuid.UUID | None = None,
    ) -> list[Invoice]:
        stmt = select(Invoice).where(Invoice.tenant_id == tenant_id, Invoice.deleted_at.is_(None))
        if status == InvoiceStatus.OVERDUE:
            # Nothing ever sets this status: overdue is a fact about the due date. The same test as the
            # Overdue figure on the billing screen, which used to count documents this list never showed.
            stmt = stmt.where(
                Invoice.status.notin_((InvoiceStatus.PAID, InvoiceStatus.CANCELLED)),
                Invoice.total > Invoice.amount_paid,
                Invoice.due_date < date.today(),
            )
        elif status is not None:
            stmt = stmt.where(Invoice.status == status)
        if client_id is not None:
            stmt = stmt.where(Invoice.client_id == client_id)
        if matter_id is not None:
            stmt = stmt.where(Invoice.matter_id == matter_id)
        res = await self.session.execute(
            stmt.order_by(Invoice.created_at.desc()).limit(limit).offset(offset)
        )
        return list(res.scalars().all())

    @staticmethod
    def _pending(tenant_id: uuid.UUID) -> tuple:
        """Money still to come in: not paid, not cancelled, and less received than billed."""
        return (
            Invoice.tenant_id == tenant_id,
            Invoice.deleted_at.is_(None),
            Invoice.status.notin_((InvoiceStatus.PAID, InvoiceStatus.CANCELLED)),
            Invoice.total > Invoice.amount_paid,
        )

    async def list_pending(self, tenant_id: uuid.UUID, limit: int, offset: int) -> list[Invoice]:
        res = await self.session.execute(
            select(Invoice)
            .where(*self._pending(tenant_id))
            .order_by(Invoice.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(res.scalars().all())

    async def pending_figures(self, tenant_id: uuid.UUID, today: date) -> tuple[int, Decimal, int, int]:
        """Count, amount outstanding, how many are overdue and how many follow-ups are due: worked out
        by the database over every pending document. They used to be added up from the first 500
        documents of any status, so a larger practice saw figures that were too small."""
        res = await self.session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(Invoice.total - Invoice.amount_paid), 0),
                func.coalesce(func.sum(case((Invoice.due_date < today, 1), else_=0)), 0),
                func.coalesce(func.sum(case((Invoice.next_follow_up_on <= today, 1), else_=0)), 0),
            ).where(*self._pending(tenant_id))
        )
        count, outstanding, overdue, follow_ups = res.one()
        return int(count), Decimal(str(outstanding)), int(overdue), int(follow_ups)

    async def receipts_total(self, tenant_id: uuid.UUID) -> Decimal:
        res = await self.session.execute(
            select(func.coalesce(func.sum(BillingReceipt.amount), 0)).where(
                BillingReceipt.tenant_id == tenant_id, BillingReceipt.deleted_at.is_(None)
            )
        )
        return Decimal(str(res.scalar_one()))

    async def count_type(self, tenant_id: uuid.UUID, kind: InvoiceDocumentType) -> int:
        res = await self.session.execute(
            select(func.count())
            .select_from(Invoice)
            .where(Invoice.tenant_id == tenant_id, Invoice.document_type == kind)
        )
        return int(res.scalar_one())

    async def next_serial(self, tenant_id: uuid.UUID, prefix: str, *, receipts: bool = False) -> int:
        """One past the highest "<prefix>-<digits>" this organisation has used, deleted documents included.

        Numbers used to be "how many exist, plus one". Deleting the sample data removes the sample proforma,
        so the count fell below numbers already issued and the next document was refused with a 500.
        """
        column = BillingReceipt.receipt_number if receipts else Invoice.invoice_number
        owner = BillingReceipt.tenant_id if receipts else Invoice.tenant_id
        res = await self.session.execute(select(column).where(owner == tenant_id, column.like(f"{prefix}-%")))
        tails = (n[len(prefix) + 1:] for (n,) in res.all())
        return max((int(t) for t in tails if t.isdigit()), default=0) + 1

    async def receipt_count(self, tenant_id: uuid.UUID) -> int:
        res = await self.session.execute(
            select(func.count())
            .select_from(BillingReceipt)
            .where(BillingReceipt.tenant_id == tenant_id)
        )
        return int(res.scalar_one())

    async def list_receipts(
        self, tenant_id: uuid.UUID, limit: int, offset: int
    ) -> list[BillingReceipt]:
        res = await self.session.execute(
            select(BillingReceipt)
            .where(BillingReceipt.tenant_id == tenant_id, BillingReceipt.deleted_at.is_(None))
            .order_by(BillingReceipt.received_on.desc(), BillingReceipt.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(res.scalars().all())

    async def list_follow_ups(
        self, tenant_id: uuid.UUID, limit: int, offset: int
    ) -> list[InvoiceFollowUp]:
        res = await self.session.execute(
            select(InvoiceFollowUp)
            .where(InvoiceFollowUp.tenant_id == tenant_id, InvoiceFollowUp.deleted_at.is_(None))
            .order_by(InvoiceFollowUp.next_follow_up_on.asc(), InvoiceFollowUp.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(res.scalars().all())

    async def receipt_for_payment(
        self, tenant_id: uuid.UUID, payment_id: uuid.UUID
    ) -> BillingReceipt | None:
        return await self.session.scalar(
            select(BillingReceipt).where(
                BillingReceipt.tenant_id == tenant_id, BillingReceipt.payment_id == payment_id
            )
        )

    async def get_line_item(
        self, tenant_id: uuid.UUID, item_id: uuid.UUID
    ) -> InvoiceLineItem | None:
        res = await self.session.execute(
            select(InvoiceLineItem).where(
                InvoiceLineItem.id == item_id, InvoiceLineItem.tenant_id == tenant_id
            )
        )
        return res.scalar_one_or_none()
