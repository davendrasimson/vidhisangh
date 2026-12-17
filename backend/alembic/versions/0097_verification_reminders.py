"""Finish-setting-up reminders for members whose email is still unconfirmed: counter and last-sent time on users.

Revision ID: 0097_verification_reminders
Revises: 0096_connection_accept_tokens
"""

import sqlalchemy as sa

from alembic import op

revision = "0097_verification_reminders"
down_revision = "0096_connection_accept_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verification_reminders", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("email_verification_reminded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "email_verification_reminded_at")
    op.drop_column("users", "email_verification_reminders")
