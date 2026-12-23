"""Create isolated economy schema (9 tables, composite tenant FKs, ledger caps).

Revision ID: 002
Revises: 001
Create Date: 2026-12-22
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA economy")
    op.execute("REVOKE ALL ON SCHEMA economy FROM PUBLIC")

    # 1. economy.credit_wallets
    op.create_table(
        "credit_wallets",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            primary_key=True,
        ),
        sa.Column("available_balance", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("available_balance >= 0", name="ck_credit_wallets_non_negative"),
        schema="economy",
    )

    # 2. economy.credit_ledger
    op.create_table(
        "credit_ledger",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("idempotency_key", sa.Text(), nullable=False, unique=True),
        sa.Column("entry_type", sa.Text(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("local_calendar_date", sa.Date(), nullable=True),
        sa.Column("reference_id", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "id", name="uq_credit_ledger_user_id"),
        sa.CheckConstraint(
            "entry_type IN ('reward_scan', 'reward_written_down', 'reward_ad', 'purchase', 'unlock_debit')",
            name="ck_credit_ledger_entry_type",
        ),
        sa.CheckConstraint(
            "(entry_type IN ('reward_scan', 'reward_written_down') AND amount = 5) OR "
            "(entry_type IN ('reward_ad', 'purchase') AND amount > 0) OR "
            "(entry_type = 'unlock_debit' AND amount < 0)",
            name="ck_credit_ledger_amount_sign",
        ),
        sa.CheckConstraint(
            "entry_type NOT IN ('reward_scan', 'reward_written_down') OR local_calendar_date IS NOT NULL",
            name="ck_credit_ledger_planning_date_required",
        ),
        schema="economy",
    )
    op.create_index(
        "uq_credit_ledger_daily_planning_reward",
        "credit_ledger",
        ["user_id", "entry_type", "local_calendar_date"],
        unique=True,
        postgresql_where=sa.text("entry_type IN ('reward_scan', 'reward_written_down')"),
        schema="economy",
    )
    op.execute(
        "CREATE INDEX ix_credit_ledger_user_type_date "
        "ON economy.credit_ledger (user_id, entry_type, local_calendar_date DESC)"
    )

    # 3. economy.idempotency_records
    op.create_table(
        "idempotency_records",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("operation_type", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("request_fingerprint", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("response_status_code", sa.Integer(), nullable=True),
        sa.Column("response_snapshot_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "operation_type", "idempotency_key"),
        sa.CheckConstraint(
            "operation_type IN ('accessory_unlock')",
            name="ck_economy_idempotency_op_type",
        ),
        sa.CheckConstraint(
            "status IN ('in_progress', 'completed')",
            name="ck_economy_idempotency_status",
        ),
        schema="economy",
    )

    # 4. economy.processed_reward_events
    op.create_table(
        "processed_reward_events",
        sa.Column("event_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("ledger_entry_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "ledger_entry_id"],
            ["economy.credit_ledger.user_id", "economy.credit_ledger.id"],
            name="fk_processed_reward_events_user_ledger",
        ),
        sa.CheckConstraint(
            "outcome IN ('credited', 'cap_reached', 'timezone_guard_skipped', 'duplicate_ignored')",
            name="ck_processed_reward_events_outcome",
        ),
        schema="economy",
    )

    # 5. economy.ad_reward_sessions
    op.create_table(
        "ad_reward_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("offered_credits", sa.Integer(), nullable=False),
        sa.Column("offer_version", sa.Text(), nullable=False),
        sa.Column("offer_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_credits", sa.Integer(), nullable=True),
        sa.Column("accepted_offer_version", sa.Text(), nullable=True),
        sa.Column("opted_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("playback_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("provider_completion_id", sa.Text(), nullable=True),
        sa.Column("ledger_entry_id", postgresql.UUID(as_uuid=True), nullable=True, unique=True),
        sa.UniqueConstraint("user_id", "id", name="uq_ad_reward_sessions_user_id"),
        sa.ForeignKeyConstraint(
            ["user_id", "ledger_entry_id"],
            ["economy.credit_ledger.user_id", "economy.credit_ledger.id"],
            name="fk_ad_reward_sessions_user_ledger",
        ),
        sa.CheckConstraint("offered_credits > 0", name="ck_ad_reward_sessions_offered_pos"),
        sa.CheckConstraint(
            "accepted_credits IS NULL OR accepted_credits > 0",
            name="ck_ad_reward_sessions_accepted_pos",
        ),
        sa.CheckConstraint(
            "status IN ('offered', 'opted_in', 'playing', 'completed_pending_verify', "
            "'confirmed', 'cancelled', 'failed', 'expired')",
            name="ck_ad_reward_sessions_status",
        ),
        schema="economy",
    )
    op.create_index(
        "uq_ad_reward_sessions_provider_completion",
        "ad_reward_sessions",
        ["provider_completion_id"],
        unique=True,
        postgresql_where=sa.text("provider_completion_id IS NOT NULL"),
        schema="economy",
    )

    # 6. economy.credit_purchases
    op.create_table(
        "credit_purchases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("store_platform", sa.Text(), nullable=False),
        sa.Column("store_environment", sa.Text(), nullable=False),
        sa.Column("store_product_id", sa.Text(), nullable=False),
        sa.Column("store_transaction_id", sa.Text(), nullable=True),
        sa.Column("package_id", sa.Text(), nullable=False),
        sa.Column("credit_quantity", sa.Integer(), nullable=False),
        sa.Column("price_amount_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.Text(), nullable=False),
        sa.Column("terms_version", sa.Text(), nullable=False),
        sa.Column("intent_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("ledger_entry_id", postgresql.UUID(as_uuid=True), nullable=True, unique=True),
        sa.UniqueConstraint("user_id", "id", name="uq_credit_purchases_user_id"),
        sa.ForeignKeyConstraint(
            ["user_id", "ledger_entry_id"],
            ["economy.credit_ledger.user_id", "economy.credit_ledger.id"],
            name="fk_credit_purchases_user_ledger",
        ),
        sa.CheckConstraint(
            "store_platform IN ('apple_app_store', 'google_play')",
            name="ck_credit_purchases_platform",
        ),
        sa.CheckConstraint(
            "store_environment IN ('production', 'sandbox')",
            name="ck_credit_purchases_environment",
        ),
        sa.CheckConstraint("credit_quantity > 0", name="ck_credit_purchases_qty_pos"),
        sa.CheckConstraint("price_amount_minor >= 0", name="ck_credit_purchases_price_non_neg"),
        sa.CheckConstraint(
            "status IN ('previewed', 'authorized_pending_verify', 'confirmed', 'declined', 'cancelled')",
            name="ck_credit_purchases_status",
        ),
        schema="economy",
    )
    op.create_index(
        "uq_credit_purchases_store_txn",
        "credit_purchases",
        ["store_platform", "store_environment", "store_transaction_id"],
        unique=True,
        postgresql_where=sa.text("store_transaction_id IS NOT NULL"),
        schema="economy",
    )

    # 7. economy.accessories
    op.create_table(
        "accessories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.Text(), nullable=False, unique=True),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("slot", sa.Text(), nullable=False),
        sa.Column("credit_price", sa.Integer(), nullable=False),
        sa.Column("price_version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("asset_key", sa.Text(), nullable=False),
        sa.Column("asset_url", sa.Text(), nullable=False),
        sa.Column("is_purchasable", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.UniqueConstraint("id", "slot", name="uq_accessories_id_slot"),
        sa.CheckConstraint("btrim(slot) <> ''", name="ck_accessories_slot_nonblank"),
        sa.CheckConstraint("credit_price >= 0", name="ck_accessories_price_non_neg"),
        schema="economy",
    )

    # 8. economy.user_accessories
    op.create_table(
        "user_accessories",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("accessory_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("slot", sa.Text(), nullable=False),
        sa.Column("ledger_entry_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("unlocked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "accessory_id"),
        sa.UniqueConstraint("user_id", "accessory_id", "slot", name="uq_user_accessories_user_acc_slot"),
        sa.ForeignKeyConstraint(
            ["accessory_id", "slot"],
            ["economy.accessories.id", "economy.accessories.slot"],
            name="fk_user_accessories_accessory_slot",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "ledger_entry_id"],
            ["economy.credit_ledger.user_id", "economy.credit_ledger.id"],
            name="fk_user_accessories_user_ledger",
        ),
        schema="economy",
    )
    op.create_index(
        "uq_user_accessories_ledger_entry",
        "user_accessories",
        ["ledger_entry_id"],
        unique=True,
        postgresql_where=sa.text("ledger_entry_id IS NOT NULL"),
        schema="economy",
    )

    # 9. economy.mascot_outfits
    op.create_table(
        "mascot_outfits",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("core.users.id"),
            nullable=False,
        ),
        sa.Column("slot", sa.Text(), nullable=False),
        sa.Column("accessory_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "slot"),
        sa.ForeignKeyConstraint(
            ["user_id", "accessory_id", "slot"],
            [
                "economy.user_accessories.user_id",
                "economy.user_accessories.accessory_id",
                "economy.user_accessories.slot",
            ],
            name="fk_mascot_outfits_user_accessory_slot",
        ),
        schema="economy",
    )


def downgrade() -> None:
    op.drop_table("mascot_outfits", schema="economy")
    op.drop_table("user_accessories", schema="economy")
    op.drop_table("accessories", schema="economy")
    op.drop_table("credit_purchases", schema="economy")
    op.drop_table("ad_reward_sessions", schema="economy")
    op.drop_table("processed_reward_events", schema="economy")
    op.drop_table("idempotency_records", schema="economy")
    op.drop_table("credit_ledger", schema="economy")
    op.drop_table("credit_wallets", schema="economy")
    op.execute("DROP SCHEMA IF EXISTS economy")
