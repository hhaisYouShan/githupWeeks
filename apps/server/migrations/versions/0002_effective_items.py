"""历史快照有效身份视图；不修改原始记录。"""

from alembic import op

revision = "0002_effective_items"
down_revision = "0001_weekly"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE VIEW effective_snapshot_items AS
        SELECT ranked.* FROM (
            SELECT i.*,
                COALESCE(r.target_repository_id, i.repository_id) AS effective_repository_id,
                   ROW_NUMBER() OVER (
                       PARTITION BY i.snapshot_id, COALESCE(r.target_repository_id, i.repository_id)
                       ORDER BY i.original_rank, i.id
                   ) AS identity_rank
            FROM weekly_snapshot_items i
            LEFT JOIN repository_redirects r ON r.source_repository_id = i.repository_id
        ) ranked WHERE identity_rank = 1
    """)


def downgrade() -> None:
    op.execute("DROP VIEW effective_snapshot_items")
