"""SQLAlchemy 2.0 ORM models for the 11 MVP tables."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for all FinPath OLTP tables."""


class User(Base):
    """Registered FinPath user."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    email: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (CheckConstraint("base_currency = 'INR'", name="ck_users_base_currency_inr"),)


class DataSource(Base):
    """Catalog entry for a data source and the datasets it can provide.

    Sources are reference data: bank/broker statement templates, API providers,
    historical datasets, and the synthetic demo generator. Secrets never live
    here; API keys remain in environment variables or a secrets manager.
    """

    __tablename__ = "data_sources"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    code: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    transport: Mapped[str] = mapped_column(Text, nullable=False)
    dataset_types: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    provider_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    config: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    schema_version: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'1'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "category IN ('bank_statement','credit_card','brokerage','mutual_fund',"
            "'market_data','economic','manual','synthetic')",
            name="ck_data_sources_category",
        ),
        CheckConstraint(
            "transport IN ('csv','excel','api','json','synthetic')",
            name="ck_data_sources_transport",
        ),
        UniqueConstraint("code", name="uq_data_sources_code"),
        Index("ix_data_sources_category", "category"),
        Index("ix_data_sources_provider_name", "provider_name"),
    )


class FinancialAccount(Base):
    """User bank, credit card, cash, or wallet account (balance is derived, never stored)."""

    __tablename__ = "financial_accounts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    account_type: Mapped[str] = mapped_column(Text, nullable=False)
    institution_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    masked_account_number: Mapped[str | None] = mapped_column(Text, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    opening_balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, server_default=text("0")
    )
    opening_balance_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "account_type IN ('checking','savings','credit_card','cash','wallet')",
            name="ck_financial_accounts_type",
        ),
        CheckConstraint("currency = 'INR'", name="ck_financial_accounts_currency_inr"),
        Index(
            "uq_accounts_active_name",
            "user_id",
            text("lower(name)"),
            text("COALESCE(lower(institution_name), '')"),
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
        Index("ix_financial_accounts_user_type", "user_id", "account_type"),
    )


class TransactionCategory(Base):
    """System or user-defined transaction category."""

    __tablename__ = "transaction_categories"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transaction_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "kind IN ('income','expense','transfer')",
            name="ck_transaction_categories_kind",
        ),
        Index(
            "uq_categories_scope_name_kind",
            text("COALESCE(user_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            text("lower(name)"),
            "kind",
            unique=True,
        ),
    )


class CategorisationRule(Base):
    """Deterministic keyword rule for transaction categorisation."""

    __tablename__ = "categorisation_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("100"))
    keyword: Mapped[str] = mapped_column(Text, nullable=False)
    match_type: Mapped[str] = mapped_column(Text, nullable=False, server_default="contains")
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transaction_categories.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("match_type IN ('contains','exact')", name="ck_categorisation_rules_match"),
        Index("ix_rules_user_active_prio", "user_id", "is_active", "priority"),
    )


class ImportBatch(Base):
    """Metadata and object-storage lineage for each uploaded statement import."""

    __tablename__ = "import_batches"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("financial_accounts.id", ondelete="CASCADE"), nullable=True
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True
    )
    dataset_type: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'transactions'")
    )
    source_kind: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'file_upload'")
    )
    idempotency_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    schema_version: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'1'")
    )
    is_demo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    parser_name: Mapped[str] = mapped_column(Text, nullable=False)
    file_name: Mapped[str] = mapped_column(Text, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_object_key: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_parquet_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    staging_object_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    inserted_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    finalized_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    skipped_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error_summary: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    source_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint("file_size_bytes > 0", name="ck_import_batches_file_size"),
        CheckConstraint(
            "status IN ('pending','processing','staged','validated','completed',"
            "'partial_failed','failed','cancelled')",
            name="ck_import_batches_status",
        ),
        CheckConstraint(
            "dataset_type IN ('transactions','holdings','assets','liabilities',"
            "'balances','market_prices','exchange_rates','economic_indicators')",
            name="ck_import_batches_dataset_type",
        ),
        CheckConstraint(
            "source_kind IN ('file_upload','api','historical_file','synthetic','manual')",
            name="ck_import_batches_source_kind",
        ),
        CheckConstraint(
            "idempotency_key IS NULL OR source_id IS NOT NULL",
            name="ck_import_batches_idempotency_source",
        ),
        Index("ix_import_batches_user_sha", "user_id", "file_sha256"),
        Index("ix_import_batches_user_created", "user_id", text("created_at DESC")),
        Index("ix_import_batches_account_created", "account_id", text("created_at DESC")),
        Index(
            "ix_import_batches_user_dataset_created",
            "user_id",
            "dataset_type",
            text("created_at DESC"),
        ),
        Index(
            "uq_import_batches_idempotency",
            "user_id",
            "source_id",
            "dataset_type",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )


class IngestionStagingRow(Base):
    """One normalized row held in the staging layer before finalization.

    Staging rows preserve the raw source payload and the canonical normalized
    payload together. They make preview, validation, replay, and audit possible
    without re-reading the original file or calling a provider again.
    """

    __tablename__ = "ingestion_staging_rows"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    dataset_type: Mapped[str] = mapped_column(Text, nullable=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    normalized_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'valid'"))
    errors: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    target_table: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('valid','invalid','duplicate','committed','skipped')",
            name="ck_ingestion_staging_rows_status",
        ),
        CheckConstraint(
            "dataset_type IN ('transactions','holdings','assets','liabilities',"
            "'balances','market_prices','exchange_rates','economic_indicators')",
            name="ck_ingestion_staging_rows_dataset_type",
        ),
        UniqueConstraint("batch_id", "row_number", name="uq_ingestion_staging_batch_row"),
        Index(
            "ix_ingestion_staging_user_batch_status",
            "user_id",
            "batch_id",
            "status",
        ),
        Index("ix_ingestion_staging_fingerprint", "user_id", "fingerprint"),
    )


class ImportRowError(Base):
    """Row-level import validation failures awaiting resolution."""

    __tablename__ = "import_row_errors"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    import_batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False
    )
    staging_row_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingestion_staging_rows.id", ondelete="SET NULL"),
        nullable=True,
    )
    dataset_type: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'transactions'")
    )
    severity: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'error'"))
    rule_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    error_code: Mapped[str] = mapped_column(Text, nullable=False)
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    raw_row: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    resolution_status: Mapped[str] = mapped_column(Text, nullable=False, server_default="open")
    corrected_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "resolution_status IN ('open','corrected','ignored')",
            name="ck_import_row_errors_status",
        ),
        CheckConstraint(
            "severity IN ('error','warning','info')",
            name="ck_import_row_errors_severity",
        ),
        Index(
            "ix_import_row_errors_batch_status",
            "user_id",
            "import_batch_id",
            "resolution_status",
        ),
        Index("ix_import_row_errors_staging_row", "staging_row_id"),
        Index(
            "ix_import_row_errors_batch_row",
            "user_id",
            "import_batch_id",
            "row_number",
        ),
    )


class IngestionMappingProfile(Base):
    """Reusable column-mapping template for one source and dataset.

    A null ``user_id`` marks a system template visible to every user. User
    profiles are private and row-level-security scoped.
    """

    __tablename__ = "ingestion_mapping_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=True
    )
    dataset_type: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    mapping: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "dataset_type IN ('transactions','holdings','assets','liabilities',"
            "'balances','market_prices','exchange_rates','economic_indicators')",
            name="ck_ingestion_mapping_profiles_dataset_type",
        ),
        Index(
            "uq_ingestion_mapping_profiles_user",
            "user_id",
            "source_id",
            "dataset_type",
            "name",
            "version",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
        ),
        Index(
            "uq_ingestion_mapping_profiles_system",
            "source_id",
            "dataset_type",
            "name",
            "version",
            unique=True,
            postgresql_where=text("user_id IS NULL"),
        ),
        Index(
            "ix_ingestion_mapping_profiles_lookup",
            "source_id",
            "dataset_type",
        ),
    )


class FinancialTransaction(Base):
    """Canonical transaction ledger row with deterministic deduplication fingerprint."""

    __tablename__ = "financial_transactions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("financial_accounts.id", ondelete="CASCADE"), nullable=False
    )
    import_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("import_batches.id", ondelete="SET NULL"), nullable=True
    )
    transaction_date: Mapped[date] = mapped_column(Date, nullable=False)
    direction: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    description_raw: Mapped[str] = mapped_column(Text, nullable=False)
    description_clean: Mapped[str] = mapped_column(Text, nullable=False)
    reference_number: Mapped[str | None] = mapped_column(Text, nullable=True)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transaction_categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    categorisation_source: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="uncategorised"
    )
    is_transfer: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    transfer_group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("direction IN ('debit','credit')", name="ck_financial_tx_direction"),
        CheckConstraint("amount > 0", name="ck_financial_tx_amount_pos"),
        CheckConstraint("currency = 'INR'", name="ck_financial_tx_currency_inr"),
        CheckConstraint(
            "categorisation_source IN ('uncategorised','rule','manual')",
            name="ck_financial_tx_cat_source",
        ),
        UniqueConstraint("user_id", "fingerprint", name="uq_financial_tx_user_fingerprint"),
        Index("ix_financial_tx_user_date", "user_id", text("transaction_date DESC")),
        Index(
            "ix_financial_tx_user_account_date",
            "user_id",
            "account_id",
            text("transaction_date DESC"),
        ),
        Index(
            "ix_financial_tx_user_cat_date",
            "user_id",
            "category_id",
            text("transaction_date DESC"),
        ),
        Index("ix_financial_tx_user_transfer_group", "user_id", "transfer_group_id"),
        Index("ix_financial_tx_user_batch", "user_id", "import_batch_id"),
    )


class Budget(Base):
    """Monthly spending budget per user and category."""

    __tablename__ = "budgets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transaction_categories.id", ondelete="CASCADE"),
        nullable=False,
    )
    period_month: Mapped[date] = mapped_column(Date, nullable=False)
    limit_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("EXTRACT(DAY FROM period_month) = 1", name="ck_budgets_first_of_month"),
        CheckConstraint("limit_amount >= 0", name="ck_budgets_limit_nonneg"),
        CheckConstraint("currency = 'INR'", name="ck_budgets_currency_inr"),
        UniqueConstraint(
            "user_id",
            "category_id",
            "period_month",
            name="uq_budgets_user_cat_month",
        ),
    )


class Asset(Base):
    """Non-market assets (excludes equity, mutual_fund, crypto in MVP).

    Optional asset_symbol / asset_type / isin fields allow linking an asset
    to live market data without changing the core MVP asset_class contract.
    """

    __tablename__ = "assets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    asset_class: Mapped[str] = mapped_column(Text, nullable=False)
    current_value: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    valuation_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    asset_symbol: Mapped[str | None] = mapped_column(Text, nullable=True)
    asset_type: Mapped[str | None] = mapped_column(Text, nullable=True)
    isin: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "asset_class IN ('cash','fixed_deposit','epf_ppf','real_estate','gold','other')",
            name="ck_assets_class_mvp",
        ),
        CheckConstraint("current_value >= 0", name="ck_assets_value_nonneg"),
        CheckConstraint("currency = 'INR'", name="ck_assets_currency_inr"),
        Index("ix_assets_user_class", "user_id", "asset_class"),
        Index("ix_assets_user_symbol", "user_id", "asset_symbol"),
    )


class Liability(Base):
    """Term and non-card liabilities (credit cards live only in financial_accounts)."""

    __tablename__ = "liabilities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    secured_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assets.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    liability_type: Mapped[str] = mapped_column(Text, nullable=False)
    principal_outstanding: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    interest_rate_annual: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)
    emi_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "liability_type IN ('home_loan','auto_loan','personal_loan','education_loan','other')",
            name="ck_liabilities_type_no_cc",
        ),
        CheckConstraint("principal_outstanding >= 0", name="ck_liabilities_principal_nonneg"),
        CheckConstraint(
            "interest_rate_annual IS NULL OR interest_rate_annual >= 0",
            name="ck_liabilities_rate_nonneg",
        ),
        CheckConstraint("emi_amount IS NULL OR emi_amount >= 0", name="ck_liabilities_emi_nonneg"),
        CheckConstraint("currency = 'INR'", name="ck_liabilities_currency_inr"),
        Index("ix_liabilities_user_type", "user_id", "liability_type"),
    )


class FinancialGoal(Base):
    """User-defined savings or debt-repayment goal with a monthly contribution plan."""

    __tablename__ = "financial_goals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    goal_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    current_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, server_default=text("0")
    )
    monthly_contribution: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, server_default=text("0")
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "goal_type IN ('emergency_fund','savings','retirement','education',"
            "'home_purchase','debt_repayment','other')",
            name="ck_financial_goals_type",
        ),
        CheckConstraint("target_amount > 0", name="ck_financial_goals_target_pos"),
        CheckConstraint("current_amount >= 0", name="ck_financial_goals_current_nonneg"),
        CheckConstraint(
            "monthly_contribution >= 0", name="ck_financial_goals_contribution_nonneg"
        ),
        CheckConstraint("currency = 'INR'", name="ck_financial_goals_currency_inr"),
        Index("ix_financial_goals_user_created", "user_id", text("created_at DESC")),
    )


class NetWorthSnapshot(Base):
    """Monthly incremental net worth snapshot."""

    __tablename__ = "net_worth_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    snapshot_month: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    accounts_cash_total: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    accounts_debt_total: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    assets_total: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    liabilities_total: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    total_assets: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    total_liabilities: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    net_worth: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_estimated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    is_incremental: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "EXTRACT(DAY FROM snapshot_month) = 1", name="ck_net_worth_snapshots_first_of_month"
        ),
        CheckConstraint("currency = 'INR'", name="ck_net_worth_snapshots_currency_inr"),
        UniqueConstraint("user_id", "snapshot_month", name="uq_net_worth_user_month"),
    )


class MarketPrice(Base):
    """Latest market price for an asset symbol from a specific provider."""

    __tablename__ = "market_prices"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    asset_symbol: Mapped[str] = mapped_column(Text, nullable=False)
    asset_type: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    provider_asset_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    market_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    data_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'live'")
    )
    # Optional session OHLCV as reported by the provider (migration 0012);
    # NULL means the provider did not report it — never estimated.
    open_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    high_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    low_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    volume: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("price > 0", name="ck_market_prices_price_pos"),
        CheckConstraint(
            "data_status IN ('live','stale','unavailable','error')",
            name="ck_market_prices_data_status",
        ),
        UniqueConstraint(
            "asset_symbol", "asset_type", "provider", name="uq_market_prices_symbol_type_provider"
        ),
        Index("ix_market_prices_symbol_type", "asset_symbol", "asset_type"),
        Index("ix_market_prices_retrieved_at", "retrieved_at"),
    )


class HistoricalMarketPrice(Base):
    """Historical market price observation for an asset symbol."""

    __tablename__ = "historical_market_prices"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    asset_symbol: Mapped[str] = mapped_column(Text, nullable=False)
    asset_type: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    observation_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    data_frequency: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'daily'")
    )
    open_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    high_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    low_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    volume: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("price > 0", name="ck_historical_market_prices_price_pos"),
        UniqueConstraint(
            "asset_symbol",
            "asset_type",
            "provider",
            "observation_timestamp",
            name="uq_historical_market_prices_observation",
        ),
        Index(
            "ix_historical_market_prices_symbol_type_ts",
            "asset_symbol",
            "asset_type",
            "observation_timestamp",
        ),
    )


class ExchangeRate(Base):
    """Currency conversion rate from a provider at a specific timestamp."""

    __tablename__ = "exchange_rates"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    exchange_rate: Mapped[Decimal] = mapped_column(
        Numeric(18, 6), nullable=False
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    rate_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("exchange_rate > 0", name="ck_exchange_rates_rate_pos"),
        CheckConstraint(
            "base_currency != quote_currency",
            name="ck_exchange_rates_base_not_quote",
        ),
        UniqueConstraint(
            "base_currency",
            "quote_currency",
            "rate_timestamp",
            name="uq_exchange_rates_base_quote_ts",
        ),
        Index(
            "ix_exchange_rates_base_quote_ts",
            "base_currency",
            "quote_currency",
            "rate_timestamp",
        ),
    )


class AssetProviderMapping(Base):
    """Maps a user's investment asset to a provider-specific identifier."""

    __tablename__ = "asset_provider_mappings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    internal_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("assets.id", ondelete="SET NULL"),
        nullable=True,
    )
    asset_symbol: Mapped[str] = mapped_column(Text, nullable=False)
    asset_type: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    provider_asset_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_symbol: Mapped[str | None] = mapped_column(Text, nullable=True)
    mapping_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'active'")
    )
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "mapping_status IN ('active','inactive','unverified','error')",
            name="ck_asset_provider_mappings_status",
        ),
        UniqueConstraint(
            "user_id",
            "asset_symbol",
            "asset_type",
            "provider",
            name="uq_asset_provider_mappings_user_symbol_type_provider",
        ),
        Index("ix_asset_provider_mappings_user_symbol", "user_id", "asset_symbol", "asset_type"),
        Index("ix_asset_provider_mappings_provider_id", "provider", "provider_asset_id"),
    )


class InvestmentInstrument(Base):
    """Provider-agnostic description of a tradable investment instrument.

    Instruments are global reference data (the same listed security can be held
    by many users). A user's quantity and cost basis live in
    :class:`InvestmentHolding`, so instrument metadata is never duplicated per
    user. ``provider_asset_id`` is the vendor's canonical identifier and is
    mandatory for crypto, where bare tickers are ambiguous (e.g. several coins
    use ``SOL``).
    """

    __tablename__ = "investment_instruments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    symbol: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    asset_type: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    provider_asset_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    quote_currency: Mapped[str] = mapped_column(
        String(3), nullable=False, server_default="INR"
    )
    isin: Mapped[str | None] = mapped_column(Text, nullable=True)
    exchange: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'active'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "asset_type IN ('equity','etf','mutual_fund','crypto','forex')",
            name="ck_investment_instruments_asset_type",
        ),
        CheckConstraint(
            "asset_type <> 'crypto' OR provider_asset_id IS NOT NULL",
            name="ck_investment_instruments_crypto_provider_id",
        ),
        CheckConstraint(
            "provider_status IN ('active','unverified','unavailable')",
            name="ck_investment_instruments_provider_status",
        ),
        UniqueConstraint(
            "symbol", "asset_type", "provider",
            name="uq_investment_instruments_symbol_type_provider",
        ),
        Index("ix_investment_instruments_asset_type", "asset_type"),
        Index(
            "ix_investment_instruments_provider_asset",
            "provider",
            "provider_asset_id",
        ),
    )


class InvestmentHolding(Base):
    """A user's position in one investment instrument.

    ``quantity`` is kept at 8 decimal places so fractional crypto and fund
    units are not rounded away. Cost basis is the weighted average cost per
    unit in ``cost_currency``; the service never overwrites it with market
    prices.
    """

    __tablename__ = "investment_holdings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investment_instruments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    average_cost_per_unit: Mapped[Decimal] = mapped_column(
        Numeric(20, 6), nullable=False
    )
    cost_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    purchased_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_investment_holdings_quantity_pos"),
        CheckConstraint(
            "average_cost_per_unit >= 0",
            name="ck_investment_holdings_cost_nonneg",
        ),
        UniqueConstraint(
            "user_id", "instrument_id", name="uq_investment_holdings_user_instrument"
        ),
        Index("ix_investment_holdings_user", "user_id"),
        Index("ix_investment_holdings_instrument", "instrument_id"),
    )


class PortfolioTarget(Base):
    """A user's target portfolio weight for one asset type (rebalancing input)."""

    __tablename__ = "portfolio_targets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    asset_type: Mapped[str] = mapped_column(Text, nullable=False)
    target_weight: Mapped[Decimal] = mapped_column(Numeric(7, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "asset_type IN ('equity','etf','mutual_fund','crypto','forex')",
            name="ck_portfolio_targets_asset_type",
        ),
        CheckConstraint(
            "target_weight >= 0 AND target_weight <= 100",
            name="ck_portfolio_targets_weight_range",
        ),
        UniqueConstraint(
            "user_id", "asset_type", name="uq_portfolio_targets_user_asset_type"
        ),
    )


class MarketDataRefreshRun(Base):
    """Audit record for one user-scoped manual or scheduled price refresh."""

    __tablename__ = "market_data_refresh_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    scope: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    success_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    failure_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    detail: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "scope IN ('manual','scheduled')",
            name="ck_market_data_refresh_runs_scope",
        ),
        CheckConstraint(
            "status IN ('running','success','partial','failed','skipped')",
            name="ck_market_data_refresh_runs_status",
        ),
        Index(
            "ix_market_data_refresh_runs_user_started",
            "user_id",
            text("started_at DESC"),
        ),
        Index(
            "uq_market_data_refresh_runs_running",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'running'"),
        ),
    )


class EconomicIndicator(Base):
    """Historical observation from a public dataset such as RBI DBIE.

    RBI is an economic-statistics source, not a real-time security price feed.
    Dataset ID, unit, frequency and observation timestamp are stored with every
    row so a value can never be mistaken for a live market quote.
    """

    __tablename__ = "economic_indicators"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    dataset_id: Mapped[str] = mapped_column(Text, nullable=False)
    indicator_code: Mapped[str] = mapped_column(Text, nullable=False)
    indicator_name: Mapped[str] = mapped_column(Text, nullable=False)
    unit: Mapped[str] = mapped_column(Text, nullable=False)
    frequency: Mapped[str] = mapped_column(Text, nullable=False)
    observation_date: Mapped[date] = mapped_column(Date, nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(24, 6), nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint(
            "dataset_id",
            "indicator_code",
            "observation_date",
            name="uq_economic_indicators_dataset_code_date",
        ),
        Index(
            "ix_economic_indicators_code_date",
            "indicator_code",
            text("observation_date DESC"),
        ),
    )


class ProviderConfig(Base):
    """Provider enablement and rate-limit metadata.

    API keys are never stored here — they live in environment variables only.
    """

    __tablename__ = "provider_config"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    provider_name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    is_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    rate_limit_per_minute: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rate_limit_per_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_successful_fetch: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_failed_fetch: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failure_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
