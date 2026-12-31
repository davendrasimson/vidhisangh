"""Group posts as the feed's post card shows them: the kind of reaction, repost inside the group, saved posts.

Global tables (no RLS), as the other group tables.
"""

import sqlalchemy as sa

from alembic import op

revision = "0101_group_post_card"
down_revision = "0100_course"
branch_labels = None
depends_on = None


def upgrade():
    # A like made before this is a plain like.
    op.add_column("group_post_likes", sa.Column("reaction", sa.String(20), nullable=False, server_default="like"))

    op.add_column("group_posts", sa.Column("share_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("group_posts", sa.Column("shared_from_id", sa.Uuid(), nullable=True))
    op.add_column("group_posts", sa.Column("shared_author_name", sa.String(200), nullable=True))
    op.add_column("group_posts", sa.Column("shared_author_avatar_url", sa.String(500), nullable=True))
    op.add_column("group_posts", sa.Column("shared_content", sa.Text(), nullable=True))
    op.add_column("group_posts", sa.Column("shared_created_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_group_posts_shared_from_id", "group_posts", ["shared_from_id"])

    op.create_table(
        "group_post_bookmarks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("group_post_id", sa.Uuid(), sa.ForeignKey("group_posts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.UniqueConstraint("group_post_id", "user_id", name="group_post_bookmark_unique"),
    )
    op.create_index("ix_group_post_bookmarks_group_post_id", "group_post_bookmarks", ["group_post_id"])
    op.create_index("ix_group_post_bookmarks_user_id", "group_post_bookmarks", ["user_id"])


def downgrade():
    op.drop_table("group_post_bookmarks")
    op.drop_index("ix_group_posts_shared_from_id", table_name="group_posts")
    for column in ("shared_created_at", "shared_content", "shared_author_avatar_url", "shared_author_name", "shared_from_id", "share_count"):
        op.drop_column("group_posts", column)
    op.drop_column("group_post_likes", "reaction")
