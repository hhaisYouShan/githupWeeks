"""Persist the latest complete Chinese README per repository."""

import sqlalchemy as sa
from alembic import op

revision = "0004_readme_translations"
down_revision = "0003_repository_notes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "readme_translations",
        sa.Column("repository_id", sa.Text(), sa.ForeignKey("repositories.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("segments_json", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("readme_translations")
