from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class ValidationRunModel(Base):
    __tablename__ = "validation_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    source_mode: Mapped[str] = mapped_column(String(48))
    egress_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    failing_rule_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    safe_reason: Mapped[str] = mapped_column(Text, default="")
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    quarantine_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    validated_output_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    egress_receipt_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    outcomes: Mapped[list["ValidatorOutcomeModel"]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class ValidatorOutcomeModel(Base):
    __tablename__ = "validator_outcomes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("validation_runs.run_id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[str] = mapped_column(String(64), index=True)
    stage: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16))
    ok: Mapped[bool] = mapped_column(Boolean)
    safe_reason: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)

    run: Mapped["ValidationRunModel"] = relationship(back_populates="outcomes")


class QuarantineRecordModel(Base):
    __tablename__ = "quarantine_records"

    quarantine_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True)
    failing_rule_id: Mapped[str] = mapped_column(String(64), index=True)
    safe_reason: Mapped[str] = mapped_column(Text)
    redacted_payload_json: Mapped[str] = mapped_column(Text)
    quarantine_file: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TraceEventModel(Base):
    __tablename__ = "trace_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True)
    run_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    stage: Mapped[str] = mapped_column(String(64))
    provider_label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    attempt: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    outcome: Mapped[str] = mapped_column(String(32))
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class MetricSnapshotModel(Base):
    __tablename__ = "metric_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_label: Mapped[str] = mapped_column(String(128))
    snapshot_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
