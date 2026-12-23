"""Enforce tenant ownership of optional draft references without cascading work."""

from alembic import op

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for column, parent in (("scan_session_id", "scan_sessions"), ("proposal_id", "scan_proposals")):
        # PostgreSQL's column list preserves the non-null tenant on draft cleanup.
        op.execute(f"""
            ALTER TABLE planning.sync_operation_items
            ADD CONSTRAINT fk_sync_item_{column}
            FOREIGN KEY (user_id, {column}) REFERENCES planning.{parent}(user_id, id)
            ON DELETE SET NULL ({column})
        """)


def downgrade() -> None:
    for column in ("proposal_id", "scan_session_id"):
        op.drop_constraint(f"fk_sync_item_{column}", "sync_operation_items", schema="planning")
