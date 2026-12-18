"""Counsel pages: a public page per advocate name per court from the judgment corpus, claims and removal requests,
and the matched page on an invitation contact.

Revision ID: 0098_counsel_pages
Revises: 0097_verification_reminders
"""

import sqlalchemy as sa

from alembic import op

revision = "0098_counsel_pages"
down_revision = "0097_verification_reminders"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "counsel_pages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("court", sa.String(200), nullable=False),
        sa.Column("court_slug", sa.String(60), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("name_key", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(140), nullable=False),
        sa.Column("spellings", sa.JSON(), nullable=False),
        sa.Column("appearances", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("petitioner_appearances", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("respondent_appearances", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recent_appearances", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("first_date", sa.Date(), nullable=True),
        sa.Column("last_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="listed"),
        sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hidden_reason", sa.String(300), nullable=True),
        sa.Column("claimed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_counsel_pages"),
        sa.UniqueConstraint("court_slug", "name_key", name="uq_counsel_pages_court_name"),
    )
    op.create_index("ix_counsel_pages_court_slug_slug", "counsel_pages", ["court_slug", "slug"], unique=True)
    op.create_index("ix_counsel_pages_court_appearances", "counsel_pages", ["court_slug", "appearances"])
    op.create_index("ix_counsel_pages_status", "counsel_pages", ["status"])
    op.create_index("ix_counsel_pages_claimed_by_user_id", "counsel_pages", ["claimed_by_user_id"])
    op.create_index("ix_counsel_pages_deleted_at", "counsel_pages", ["deleted_at"])

    op.create_table(
        "counsel_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("page_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("contact", sa.String(320), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_counsel_requests"),
    )
    op.create_index("ix_counsel_requests_page_id", "counsel_requests", ["page_id"])
    op.create_index("ix_counsel_requests_status", "counsel_requests", ["status"])
    op.create_index("ix_counsel_requests_user_id", "counsel_requests", ["user_id"])
    op.create_index("ix_counsel_requests_deleted_at", "counsel_requests", ["deleted_at"])

    # The page an invitation contact's roll name matched (set by the nightly index), so the email can name it.
    op.add_column("outreach_contacts", sa.Column("counsel_page_id", sa.Uuid(), nullable=True))
    op.create_index("ix_outreach_contacts_counsel_page_id", "outreach_contacts", ["counsel_page_id"])


def downgrade() -> None:
    op.drop_index("ix_outreach_contacts_counsel_page_id", table_name="outreach_contacts")
    op.drop_column("outreach_contacts", "counsel_page_id")
    for name in ("ix_counsel_requests_deleted_at", "ix_counsel_requests_user_id", "ix_counsel_requests_status", "ix_counsel_requests_page_id"):
        op.drop_index(name, table_name="counsel_requests")
    op.drop_table("counsel_requests")
    for name in ("ix_counsel_pages_deleted_at", "ix_counsel_pages_claimed_by_user_id", "ix_counsel_pages_status",
                 "ix_counsel_pages_court_appearances", "ix_counsel_pages_court_slug_slug"):
        op.drop_index(name, table_name="counsel_pages")
    op.drop_table("counsel_pages")
