"""SQLAlchemy ORM models for the isolated economy.* schema (9 tables)."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from mixi.shared.models import Base


class CreditWallet(Base):
    __tablename__ = "credit_wallets"
    __table_args__ = (
        CheckConstraint("available_balance >= 0", name="ck_credit_wallets_non_negative"),
        {"schema": "economy"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), primary_key=True
    )
    available_balance: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CreditLedger(Base):
    __tablename__ = "credit_ledger"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_credit_ledger_user_id"),
        CheckConstraint(
            "entry_type IN ('reward_scan', 'reward_written_down', 'reward_ad', 'purchase', 'unlock_debit')",
            name="ck_credit_ledger_entry_type",
        ),
        CheckConstraint(
            "(entry_type IN ('reward_scan', 'reward_written_down') AND amount = 5) OR "
            "(entry_type IN ('reward_ad', 'purchase') AND amount > 0) OR "
            "(entry_type = 'unlock_debit' AND amount < 0)",
            name="ck_credit_ledger_amount_sign",
        ),
        CheckConstraint(
            "entry_type NOT IN ('reward_scan', 'reward_written_down') OR local_calendar_date IS NOT NULL",
            name="ck_credit_ledger_planning_date_required",
        ),
        Index(
            "uq_credit_ledger_daily_planning_reward",
            "user_id",
            "entry_type",
            "local_calendar_date",
            unique=True,
            postgresql_where=text("entry_type IN ('reward_scan', 'reward_written_down')"),
        ),
        Index(
            "ix_credit_ledger_user_type_date",
            "user_id",
            "entry_type",
            text("local_calendar_date DESC"),
        ),
        {"schema": "economy"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    entry_type: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    local_calendar_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reference_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class EconomyIdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "operation_type", "idempotency_key"),
        CheckConstraint(
            "operation_type IN ('accessory_unlock')",
            name="ck_economy_idempotency_op_type",
        ),
        CheckConstraint(
            "status IN ('in_progress', 'completed')",
            name="ck_economy_idempotency_status",
        ),
        {"schema": "economy"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    operation_type: Mapped[str] = mapped_column(Text, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    response_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_snapshot_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ProcessedRewardEvent(Base):
    __tablename__ = "processed_reward_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "ledger_entry_id"],
            ["economy.credit_ledger.user_id", "economy.credit_ledger.id"],
            name="fk_processed_reward_events_user_ledger",
        ),
        CheckConstraint(
            "outcome IN ('credited', 'cap_reached', 'timezone_guard_skipped', 'duplicate_ignored')",
            name="ck_processed_reward_events_outcome",
        ),
        {"schema": "economy"},
    )

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    outcome: Mapped[str] = mapped_column(Text, nullable=False)
    ledger_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AdRewardSession(Base):
    __tablename__ = "ad_reward_sessions"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_ad_reward_sessions_user_id"),
        ForeignKeyConstraint(
            ["user_id", "ledger_entry_id"],
            ["economy.credit_ledger.user_id", "economy.credit_ledger.id"],
            name="fk_ad_reward_sessions_user_ledger",
        ),
        CheckConstraint("offered_credits > 0", name="ck_ad_reward_sessions_offered_pos"),
        CheckConstraint(
            "accepted_credits IS NULL OR accepted_credits > 0",
            name="ck_ad_reward_sessions_accepted_pos",
        ),
        CheckConstraint(
            "status IN ('offered', 'opted_in', 'playing', 'completed_pending_verify', "
            "'confirmed', 'cancelled', 'failed', 'expired')",
            name="ck_ad_reward_sessions_status",
        ),
        Index(
            "uq_ad_reward_sessions_provider_completion",
            "provider_completion_id",
            unique=True,
            postgresql_where=text("provider_completion_id IS NOT NULL"),
        ),
        {"schema": "economy"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    offered_credits: Mapped[int] = mapped_column(Integer, nullable=False)
    offer_version: Mapped[str] = mapped_column(Text, nullable=False)
    offer_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_credits: Mapped[int | None] = mapped_column(Integer, nullable=True)
    accepted_offer_version: Mapped[str | None] = mapped_column(Text, nullable=True)
    opted_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    playback_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(Text, nullable=False)
    provider_completion_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    ledger_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, unique=True
    )


class CreditPurchase(Base):
    __tablename__ = "credit_purchases"
    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_credit_purchases_user_id"),
        ForeignKeyConstraint(
            ["user_id", "ledger_entry_id"],
            ["economy.credit_ledger.user_id", "economy.credit_ledger.id"],
            name="fk_credit_purchases_user_ledger",
        ),
        CheckConstraint(
            "store_platform IN ('apple_app_store', 'google_play')",
            name="ck_credit_purchases_platform",
        ),
        CheckConstraint(
            "store_environment IN ('production', 'sandbox')",
            name="ck_credit_purchases_environment",
        ),
        CheckConstraint("credit_quantity > 0", name="ck_credit_purchases_qty_pos"),
        CheckConstraint("price_amount_minor >= 0", name="ck_credit_purchases_price_non_neg"),
        CheckConstraint(
            "status IN ('previewed', 'authorized_pending_verify', 'confirmed', 'declined', 'cancelled')",
            name="ck_credit_purchases_status",
        ),
        Index(
            "uq_credit_purchases_store_txn",
            "store_platform",
            "store_environment",
            "store_transaction_id",
            unique=True,
            postgresql_where=text("store_transaction_id IS NOT NULL"),
        ),
        {"schema": "economy"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    store_platform: Mapped[str] = mapped_column(Text, nullable=False)
    store_environment: Mapped[str] = mapped_column(Text, nullable=False)
    store_product_id: Mapped[str] = mapped_column(Text, nullable=False)
    store_transaction_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    package_id: Mapped[str] = mapped_column(Text, nullable=False)
    credit_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    price_amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(Text, nullable=False)
    terms_version: Mapped[str] = mapped_column(Text, nullable=False)
    intent_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    ledger_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, unique=True
    )


class Accessory(Base):
    __tablename__ = "accessories"
    __table_args__ = (
        UniqueConstraint("id", "slot", name="uq_accessories_id_slot"),
        CheckConstraint("btrim(slot) <> ''", name="ck_accessories_slot_nonblank"),
        CheckConstraint("credit_price >= 0", name="ck_accessories_price_non_neg"),
        {"schema": "economy"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    slug: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    slot: Mapped[str] = mapped_column(Text, nullable=False)
    credit_price: Mapped[int] = mapped_column(Integer, nullable=False)
    price_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    asset_key: Mapped[str] = mapped_column(Text, nullable=False)
    asset_url: Mapped[str] = mapped_column(Text, nullable=False)
    is_purchasable: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )


class UserAccessory(Base):
    __tablename__ = "user_accessories"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "accessory_id"),
        UniqueConstraint("user_id", "accessory_id", "slot", name="uq_user_accessories_user_acc_slot"),
        ForeignKeyConstraint(
            ["accessory_id", "slot"],
            ["economy.accessories.id", "economy.accessories.slot"],
            name="fk_user_accessories_accessory_slot",
        ),
        ForeignKeyConstraint(
            ["user_id", "ledger_entry_id"],
            ["economy.credit_ledger.user_id", "economy.credit_ledger.id"],
            name="fk_user_accessories_user_ledger",
        ),
        Index(
            "uq_user_accessories_ledger_entry",
            "ledger_entry_id",
            unique=True,
            postgresql_where=text("ledger_entry_id IS NOT NULL"),
        ),
        {"schema": "economy"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    accessory_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    slot: Mapped[str] = mapped_column(Text, nullable=False)
    ledger_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    unlocked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class MascotOutfit(Base):
    __tablename__ = "mascot_outfits"
    __table_args__ = (
        PrimaryKeyConstraint("user_id", "slot"),
        ForeignKeyConstraint(
            ["user_id", "accessory_id", "slot"],
            [
                "economy.user_accessories.user_id",
                "economy.user_accessories.accessory_id",
                "economy.user_accessories.slot",
            ],
            name="fk_mascot_outfits_user_accessory_slot",
        ),
        {"schema": "economy"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("core.users.id"), nullable=False
    )
    slot: Mapped[str] = mapped_column(Text, nullable=False)
    accessory_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
