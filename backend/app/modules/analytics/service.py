"""Aggregation logic for the analytics dashboards.

All queries filter by ``tenant_id`` explicitly (alongside RLS) and skip
soft-deleted rows. Queries avoid dialect-specific date functions so the same
code runs on PostgreSQL (production) and SQLite (tests); month bucketing for
the revenue trend is done in Python.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.analytics.schemas import (
    AnalyticsOverview,
    Bucket,
    MattersSummary,
    OperationsSummary,
    PipelineSummary,
    ProductivitySummary,
    RevenueSummary,
    TrendPoint,
)
from app.modules.billing.models import (
    BillingReceipt,
    Invoice,
    InvoiceStatus,
    TimeEntry,
    TimeEntryStatus,
)
from app.modules.crm.models import Lead, LeadStatus
from app.modules.documents.models import Document
from app.modules.matters.models import (
    Hearing,
    HearingStatus,
    Matter,
    MatterStatus,
    MatterTask,
    TaskStatus,
)
from app.modules.signing.models import EnvelopeStatus, SignatureEnvelope

TREND_MONTHS = 6


def _f(value: object) -> float:
    """Coerce a possibly-``None`` Decimal/number aggregate to a rounded float."""
    return round(float(value or 0), 2)


def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _recent_months(today: date, n: int) -> list[str]:
    """Return the last ``n`` month keys ending with ``today``'s month, in order."""
    keys: list[str] = []
    year, month = today.year, today.month
    for _ in range(n):
        keys.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    return list(reversed(keys))


class AnalyticsService:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID) -> None:
        self.session = session
        self.tenant_id = tenant_id

    async def overview(self, today: date) -> AnalyticsOverview:
        return AnalyticsOverview(
            revenue=await self._revenue(today),
            matters=await self._matters(),
            pipeline=await self._pipeline(),
            productivity=await self._productivity(today),
            operations=await self._operations(today),
            revenue_trend=await self._revenue_trend(today),
        )

    async def _operations(self, today: date) -> OperationsSummary:
        time_base = (TimeEntry.tenant_id == self.tenant_id, TimeEntry.deleted_at.is_(None))
        submitted = int(
            (
                await self.session.scalar(
                    select(func.count()).where(
                        *time_base, TimeEntry.status == TimeEntryStatus.SUBMITTED
                    )
                )
            )
            or 0
        )
        unbilled = (
            await self.session.execute(
                select(
                    func.count(),
                    func.coalesce(func.sum(TimeEntry.duration_minutes), 0),
                    func.coalesce(func.sum(TimeEntry.amount), 0),
                ).where(
                    *time_base,
                    TimeEntry.status == TimeEntryStatus.APPROVED,
                    TimeEntry.billable.is_(True),
                    TimeEntry.invoice_id.is_(None),
                )
            )
        ).one()
        pending_signatures = int(
            (
                await self.session.scalar(
                    select(func.count()).where(
                        SignatureEnvelope.tenant_id == self.tenant_id,
                        SignatureEnvelope.deleted_at.is_(None),
                        SignatureEnvelope.status == EnvelopeStatus.PENDING,
                    )
                )
            )
            or 0
        )
        matter_documents = int(
            (
                await self.session.scalar(
                    select(func.count()).where(
                        Document.tenant_id == self.tenant_id,
                        Document.deleted_at.is_(None),
                        Document.matter_id.is_not(None),
                    )
                )
            )
            or 0
        )
        follow_ups_due = int(
            (
                await self.session.scalar(
                    select(func.count()).where(
                        Invoice.tenant_id == self.tenant_id,
                        Invoice.deleted_at.is_(None),
                        Invoice.status.in_((InvoiceStatus.SENT, InvoiceStatus.OVERDUE)),
                        Invoice.next_follow_up_on.is_not(None),
                        Invoice.next_follow_up_on <= today,
                    )
                )
            )
            or 0
        )
        return OperationsSummary(
            submitted_time_entries=submitted,
            unbilled_time_entries=int(unbilled[0]),
            unbilled_time_hours=round(float(unbilled[1] or 0) / 60, 2),
            unbilled_time_value=_f(unbilled[2]),
            pending_signatures=pending_signatures,
            matter_documents=matter_documents,
            follow_ups_due=follow_ups_due,
        )

    # ─── Revenue ────────────────────────────────────────────────────
    def _billed(self) -> tuple:
        """What has been billed: issued documents. A draft is not billed yet (it used to be counted),
        and a proforma that became a tax invoice is counted once, as the tax invoice."""
        return (
            Invoice.tenant_id == self.tenant_id,
            Invoice.deleted_at.is_(None),
            Invoice.status.notin_((InvoiceStatus.CANCELLED, InvoiceStatus.DRAFT)),
            Invoice.converted_invoice_id.is_(None),
        )

    def _received(self) -> tuple:
        """Money received: the receipts, each once (a receipt moves with its proforma to the tax
        invoice), dated the day it came in."""
        return (BillingReceipt.tenant_id == self.tenant_id, BillingReceipt.deleted_at.is_(None))

    async def _revenue(self, today: date) -> RevenueSummary:
        live = (
            Invoice.tenant_id == self.tenant_id,
            Invoice.deleted_at.is_(None),
            Invoice.status != InvoiceStatus.CANCELLED,
        )
        totals = (
            await self.session.execute(
                select(func.coalesce(func.sum(Invoice.total), 0), func.count()).where(*self._billed())
            )
        ).one()
        invoiced, count = _f(totals[0]), int(totals[1])
        collected = _f(
            (
                await self.session.execute(
                    select(func.coalesce(func.sum(BillingReceipt.amount), 0)).where(*self._received())
                )
            ).scalar_one()
        )

        outstanding = _f(
            (
                await self.session.execute(
                    select(func.coalesce(func.sum(Invoice.total - Invoice.amount_paid), 0)).where(
                        *live, Invoice.status.in_((InvoiceStatus.SENT, InvoiceStatus.OVERDUE))
                    )
                )
            ).scalar_one()
        )
        overdue = _f(
            (
                await self.session.execute(
                    select(func.coalesce(func.sum(Invoice.total - Invoice.amount_paid), 0)).where(
                        *live,
                        Invoice.status.in_((InvoiceStatus.SENT, InvoiceStatus.OVERDUE)),
                        Invoice.due_date.is_not(None),
                        Invoice.due_date < today,
                    )
                )
            ).scalar_one()
        )

        by_status = [
            Bucket(key=str(status), count=int(cnt), amount=_f(amt))
            for status, cnt, amt in (
                await self.session.execute(
                    select(Invoice.status, func.count(), func.coalesce(func.sum(Invoice.total), 0))
                    .where(Invoice.tenant_id == self.tenant_id, Invoice.deleted_at.is_(None))
                    .group_by(Invoice.status)
                )
            ).all()
        ]
        return RevenueSummary(
            total_invoiced=invoiced,
            total_collected=collected,
            outstanding=outstanding,
            overdue_amount=overdue,
            invoice_count=count,
            by_status=by_status,
        )

    # ─── Matters / caseload ─────────────────────────────────────────
    async def _matters(self) -> MattersSummary:
        base = (Matter.tenant_id == self.tenant_id, Matter.deleted_at.is_(None))

        async def grouped(column) -> list[Bucket]:
            rows = (
                await self.session.execute(
                    select(column, func.count()).where(*base).group_by(column)
                )
            ).all()
            return [Bucket(key=str(key), count=int(cnt)) for key, cnt in rows]

        total = int(
            (await self.session.execute(select(func.count()).where(*base))).scalar_one()
        )
        open_count = int(
            (
                await self.session.execute(
                    select(func.count()).where(*base, Matter.status == MatterStatus.OPEN)
                )
            ).scalar_one()
        )
        return MattersSummary(
            total=total,
            open=open_count,
            by_status=await grouped(Matter.status),
            by_type=await grouped(Matter.matter_type),
            by_stage=await grouped(Matter.stage),
        )

    # ─── CRM pipeline ───────────────────────────────────────────────
    async def _pipeline(self) -> PipelineSummary:
        base = (Lead.tenant_id == self.tenant_id, Lead.deleted_at.is_(None))
        rows = (
            await self.session.execute(
                select(
                    Lead.status, func.count(), func.coalesce(func.sum(Lead.estimated_value), 0)
                )
                .where(*base)
                .group_by(Lead.status)
            )
        ).all()

        by_status: list[Bucket] = []
        total = won_count = lost_count = 0
        open_value = won_value = 0.0
        for status, cnt, value in rows:
            cnt = int(cnt)
            total += cnt
            by_status.append(Bucket(key=str(status), count=cnt, amount=_f(value)))
            if status == LeadStatus.WON:
                won_count, won_value = cnt, _f(value)
            elif status == LeadStatus.LOST:
                lost_count = cnt
            else:
                open_value += _f(value)

        decided = won_count + lost_count
        return PipelineSummary(
            total_leads=total,
            open_value=round(open_value, 2),
            won_value=won_value,
            won_count=won_count,
            lost_count=lost_count,
            conversion_rate=round(won_count / decided, 4) if decided else 0.0,
            by_status=by_status,
        )

    # ─── Productivity ───────────────────────────────────────────────
    async def _productivity(self, today: date) -> ProductivitySummary:
        live_matters = select(Matter.id).where(Matter.tenant_id == self.tenant_id, Matter.deleted_at.is_(None))
        task_base = (
            MatterTask.tenant_id == self.tenant_id,
            MatterTask.deleted_at.is_(None),
            MatterTask.status == TaskStatus.OPEN,
            MatterTask.matter_id.in_(live_matters),  # a deleted matter's tasks were still counted
        )
        open_tasks = int(
            (await self.session.execute(select(func.count()).where(*task_base))).scalar_one()
        )
        overdue_tasks = int(
            (
                await self.session.execute(
                    select(func.count()).where(
                        *task_base, MatterTask.due_on.is_not(None), MatterTask.due_on < today
                    )
                )
            ).scalar_one()
        )

        start = datetime.combine(today, time.min)

        async def hearings_within(days: int) -> int:
            return int(
                (
                    await self.session.execute(
                        select(func.count()).where(
                            Hearing.tenant_id == self.tenant_id,
                            Hearing.deleted_at.is_(None),
                            Hearing.matter_id.in_(live_matters),
                            Hearing.status == HearingStatus.SCHEDULED,
                            Hearing.scheduled_on >= start,
                            # "within 7 days" counts the seventh day too: it stopped a day short.
                            Hearing.scheduled_on < start + timedelta(days=days + 1),
                        )
                    )
                ).scalar_one()
            )

        return ProductivitySummary(
            open_tasks=open_tasks,
            overdue_tasks=overdue_tasks,
            upcoming_hearings=await hearings_within(30),
            hearings_next_7d=await hearings_within(7),
        )

    # ─── Revenue trend (monthly) ────────────────────────────────────
    async def _revenue_trend(self, today: date) -> list[TrendPoint]:
        months = _recent_months(today, TREND_MONTHS)
        window_start = date(int(months[0][:4]), int(months[0][5:7]), 1)
        buckets = {m: {"invoiced": 0.0, "collected": 0.0} for m in months}

        rows = (
            await self.session.execute(
                select(Invoice.issue_date, Invoice.total).where(
                    *self._billed(),
                    Invoice.issue_date.is_not(None),
                    Invoice.issue_date >= window_start,
                )
            )
        ).all()
        for issue_date, total in rows:
            key = _month_key(issue_date)
            if key in buckets:  # guard against a row dated in the current, partial month edge
                buckets[key]["invoiced"] += float(total or 0)
        # Collected in the month the money came in. It was put in the month the invoice was issued, so
        # December's receipts against a November invoice showed as November's collection.
        received = (
            await self.session.execute(
                select(BillingReceipt.received_on, BillingReceipt.amount).where(
                    *self._received(), BillingReceipt.received_on >= window_start
                )
            )
        ).all()
        for received_on, amount in received:
            key = _month_key(received_on)
            if key in buckets:
                buckets[key]["collected"] += float(amount or 0)

        return [
            TrendPoint(
                month=m,
                invoiced=round(buckets[m]["invoiced"], 2),
                collected=round(buckets[m]["collected"], 2),
            )
            for m in months
        ]
