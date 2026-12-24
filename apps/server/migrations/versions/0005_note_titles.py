"""Add optional note titles and raise the Markdown limit to 50,000 characters."""

import sqlalchemy as sa
from alembic import op

revision = "0005_note_titles"
down_revision = "0004_readme_translations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.rename_table("repository_notes", "old_repository_notes")
    op.create_table(
        "repository_notes",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("repository_id", sa.Text(), sa.ForeignKey("repositories.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("length(trim(content)) > 0", name="c1"),
        sa.CheckConstraint("length(content) <= 50000", name="c2"),
        sa.CheckConstraint("revision >= 0", name="c3"),
        sa.CheckConstraint("length(title) <= 120", name="c4"),
    )
    columns = "id, repository_id, content, revision, created_at, updated_at"
    op.execute(f"INSERT INTO repository_notes ({columns}) SELECT {columns} FROM old_repository_notes")
    op.drop_table("old_repository_notes")
    op.create_index("ix_repository_notes_repository_created", "repository_notes",
                    ["repository_id", "created_at", "id"])


def downgrade() -> None:
    raise RuntimeError("Downgrade would discard note titles or long notes")
