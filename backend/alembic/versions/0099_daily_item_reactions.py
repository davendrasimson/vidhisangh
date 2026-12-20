"""VidhiSangh Daily: one reaction per member per Daily item (global table, no RLS)."""

import sqlalchemy as sa

from alembic import op

revision = "0099_daily_item_reactions"
down_revision = "0098_counsel_pages"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "daily_item_reactions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("item_key", sa.String(80), nullable=False),
        sa.Column("reaction", sa.String(20), nullable=False),
        sa.UniqueConstraint("user_id", "item_key", name="uq_daily_item_reaction_user_item"),
    )
    op.create_index("ix_daily_item_reactions_user_id", "daily_item_reactions", ["user_id"])
    op.create_index("ix_daily_item_reactions_item_key", "daily_item_reactions", ["item_key"])


def downgrade():
    op.drop_table("daily_item_reactions")
