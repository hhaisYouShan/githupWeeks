"""Add private repository notes."""

import sqlalchemy as sa
from alembic import op

revision = "0003_repository_notes"
down_revision = "0002_effective_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "repository_notes",
        sa.Column(
            "id",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "repository_id",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "content",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "revision",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_at",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.Integer(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["repository_id"],
            ["repositories.id"],
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "length(trim(content)) > 0",
            name="c1",
        ),
        sa.CheckConstraint(
            "length(content) <= 10000",
            name="c2",
        ),
        sa.CheckConstraint(
            "revision >= 0",
            name="c3",
        ),
    )

    op.create_index(
        "ix_repository_notes_repository_created",
        "repository_notes",
        ["repository_id", "created_at", "id"],
    )


def downgrade() -> None:
    raise RuntimeError(
        "Downgrade would delete personal repository notes"
    )
