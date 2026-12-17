"""Connection requests by email: accept_token (one-tap Accept link) and notified_at on connections.

Revision ID: 0096_connection_accept_tokens
Revises: 0095_member_announcements
"""

import sqlalchemy as sa

from alembic import op

revision = "0096_connection_accept_tokens"
down_revision = "0095_member_announcements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("connections", sa.Column("accept_token", sa.String(64), nullable=True))
    op.add_column("connections", sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_connections_accept_token", "connections", ["accept_token"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_connections_accept_token", table_name="connections")
    op.drop_column("connections", "notified_at")
    op.drop_column("connections", "accept_token")
