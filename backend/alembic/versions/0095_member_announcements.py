"""Service announcements to members: member_announcement_sends (global table, no RLS).

Revision ID: 0095_member_announcements
Revises: 0094_user_blocks
"""

import sqlalchemy as sa

from alembic import op

revision = "0095_member_announcements"
down_revision = "0094_user_blocks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "member_announcement_sends",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("announcement", sa.String(40), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("detail", sa.String(200)),
        sa.UniqueConstraint("announcement", "user_id", name="uq_member_announcement_user"),
    )
    op.create_index("ix_member_announcement_sends_announcement", "member_announcement_sends", ["announcement"])
    op.create_index("ix_member_announcement_sends_user_id", "member_announcement_sends", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_member_announcement_sends_user_id", table_name="member_announcement_sends")
    op.drop_index("ix_member_announcement_sends_announcement", table_name="member_announcement_sends")
    op.drop_table("member_announcement_sends")
