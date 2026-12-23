"""Configure least-privilege runtime role grants (no superuser required).

Revision ID: 003
Revises: 002
Create Date: 2026-12-22
"""

from __future__ import annotations

from alembic import op

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # mixi_planning_role: core read + column-scoped timezone/updated_at update, planning R/W, zero economy access.
    op.execute("GRANT USAGE ON SCHEMA core TO mixi_planning_role")
    op.execute("GRANT SELECT ON TABLE core.users TO mixi_planning_role")
    op.execute("GRANT UPDATE (timezone, updated_at) ON TABLE core.users TO mixi_planning_role")
    op.execute("GRANT USAGE ON SCHEMA planning TO mixi_planning_role")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA planning TO mixi_planning_role"
    )

    # mixi_economy_role: core read only (timezone for FR-18), economy R/W, zero planning access.
    op.execute("GRANT USAGE ON SCHEMA core TO mixi_economy_role")
    op.execute("GRANT SELECT ON TABLE core.users TO mixi_economy_role")
    op.execute("GRANT USAGE ON SCHEMA economy TO mixi_economy_role")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA economy TO mixi_economy_role"
    )

    # mixi_outbox_relay_role: strictly planning.reward_outbox_events only.
    op.execute("GRANT USAGE ON SCHEMA planning TO mixi_outbox_relay_role")
    op.execute(
        "GRANT SELECT, UPDATE ON TABLE planning.reward_outbox_events TO mixi_outbox_relay_role"
    )


def downgrade() -> None:
    op.execute(
        "REVOKE SELECT, UPDATE ON TABLE planning.reward_outbox_events FROM mixi_outbox_relay_role"
    )
    op.execute("REVOKE USAGE ON SCHEMA planning FROM mixi_outbox_relay_role")

    op.execute(
        "REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA economy FROM mixi_economy_role"
    )
    op.execute("REVOKE USAGE ON SCHEMA economy FROM mixi_economy_role")
    op.execute("REVOKE SELECT ON TABLE core.users FROM mixi_economy_role")
    op.execute("REVOKE USAGE ON SCHEMA core FROM mixi_economy_role")

    op.execute(
        "REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA planning FROM mixi_planning_role"
    )
    op.execute("REVOKE USAGE ON SCHEMA planning FROM mixi_planning_role")
    op.execute("REVOKE UPDATE (timezone, updated_at) ON TABLE core.users FROM mixi_planning_role")
    op.execute("REVOKE SELECT ON TABLE core.users FROM mixi_planning_role")
    op.execute("REVOKE USAGE ON SCHEMA core FROM mixi_planning_role")
