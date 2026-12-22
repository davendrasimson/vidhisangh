"""New Criminal Laws in 30 Days: enrolments, answers, reminders (global tables, no RLS)."""

import sqlalchemy as sa

from alembic import op

revision = "0100_course"
down_revision = "0099_daily_item_reactions"
branch_labels = None
depends_on = None


def _base():
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    ]


def upgrade():
    op.create_table(
        "course_enrolments", *_base(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("course", sa.String(20), nullable=False),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("score", sa.Integer()),
        sa.Column("certificate_code", sa.String(20), unique=True),
        sa.Column("certificate_name", sa.String(200)),
        sa.Column("certificate_issued_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("user_id", "course", name="uq_course_enrolment_user_course"),
    )
    op.create_index("ix_course_enrolments_user_id", "course_enrolments", ["user_id"])
    op.create_table(
        "course_answers", *_base(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("course", sa.String(20), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("day", sa.Integer(), nullable=False),
        sa.Column("question", sa.Integer(), nullable=False),
        sa.Column("chosen", sa.Integer(), nullable=False),
        sa.Column("correct", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("user_id", "course", "attempt", "day", "question", name="uq_course_answer"),
    )
    op.create_index("ix_course_answers_user_id", "course_answers", ["user_id"])
    op.create_table(
        "course_reminder_sends", *_base(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("for_date", sa.Date(), nullable=False),
        sa.Column("day", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("detail", sa.String(200)),
        sa.UniqueConstraint("user_id", "for_date", name="uq_course_reminder_user_day"),
    )
    op.create_index("ix_course_reminder_sends_user_id", "course_reminder_sends", ["user_id"])
    op.create_index("ix_course_reminder_sends_for_date", "course_reminder_sends", ["for_date"])


def downgrade():
    op.drop_table("course_reminder_sends")
    op.drop_table("course_answers")
    op.drop_table("course_enrolments")
