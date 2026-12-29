from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import (
    MetricSnapshotModel,
    QuarantineRecordModel,
    TraceEventModel,
    ValidationRunModel,
    ValidatorOutcomeModel,
)


class SqlAlchemyGatewayRepository:
    """Relational repository persisting runs, outcomes, redacted quarantine records, traces, and metrics."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save_run(self, run_data: dict[str, Any]) -> None:
        with self._session_factory() as db:
            run_row = ValidationRunModel(
                run_id=run_data["run_id"],
                correlation_id=run_data["correlation_id"],
                status=run_data["status"],
                source_mode=run_data["source_mode"],
                egress_allowed=bool(run_data["egress_allowed"]),
                failing_rule_id=run_data.get("failing_rule_id"),
                safe_reason=run_data.get("safe_reason", ""),
                error_category=run_data.get("error_category"),
                quarantine_id=run_data.get("quarantine_id"),
                validated_output_json=(
                    json.dumps(run_data["validated_output"])
                    if run_data.get("validated_output") is not None
                    else None
                ),
                egress_receipt_json=(
                    json.dumps(run_data["egress_receipt"])
                    if run_data.get("egress_receipt") is not None
                    else None
                ),
                total_duration_ms=float(run_data.get("total_duration_ms", 0.0)),
            )
            for out in run_data.get("outcomes", []):
                run_row.outcomes.append(
                    ValidatorOutcomeModel(
                        rule_id=out["rule_id"],
                        stage=out["stage"],
                        status=out["status"],
                        ok=bool(out["ok"]),
                        safe_reason=out.get("safe_reason", ""),
                        duration_ms=float(out.get("duration_ms", 0.0)),
                    )
                )
            db.add(run_row)
            db.commit()

    def save_quarantine(self, record: dict[str, Any]) -> None:
        with self._session_factory() as db:
            expires_at = None
            if record.get("expires_at"):
                expires_at = datetime.fromisoformat(record["expires_at"])
            else:
                days = int(record.get("retention_days", 14))
                expires_at = datetime.now(timezone.utc) + timedelta(days=days)

            row = QuarantineRecordModel(
                quarantine_id=record["quarantine_id"],
                run_id=record["run_id"],
                correlation_id=record["correlation_id"],
                failing_rule_id=record["failing_rule_id"],
                safe_reason=record["safe_reason"],
                redacted_payload_json=json.dumps(record["redacted_payload"], default=str),
                quarantine_file=record.get("quarantine_file"),
                expires_at=expires_at,
            )
            db.add(row)
            db.commit()

    def save_traces(self, traces: list[dict[str, Any]]) -> None:
        with self._session_factory() as db:
            for tr in traces:
                db.add(
                    TraceEventModel(
                        correlation_id=tr["correlation_id"],
                        run_id=tr.get("run_id"),
                        stage=tr["stage"],
                        provider_label=tr.get("provider_label"),
                        attempt=tr.get("attempt"),
                        duration_ms=float(tr.get("duration_ms", 0.0)),
                        outcome=tr["outcome"],
                        error_category=tr.get("error_category"),
                        details_json=json.dumps(tr.get("details", {}), default=str),
                    )
                )
            db.commit()

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._session_factory() as db:
            row = db.get(ValidationRunModel, run_id)
            if row is None:
                return None
            traces = db.scalars(
                select(TraceEventModel)
                .where(TraceEventModel.run_id == run_id)
                .order_by(TraceEventModel.id.asc())
            ).all()
            return self._serialize_run(row, list(traces))

    def list_quarantine(
        self,
        limit: int = 50,
        offset: int = 0,
        failing_rule_id: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._session_factory() as db:
            stmt = select(QuarantineRecordModel).order_by(desc(QuarantineRecordModel.created_at))
            if failing_rule_id:
                stmt = stmt.where(QuarantineRecordModel.failing_rule_id == failing_rule_id)
            rows = db.scalars(stmt.offset(offset).limit(limit)).all()
            return [self._serialize_quarantine(r) for r in rows]

    def get_quarantine(self, quarantine_id: str) -> dict[str, Any] | None:
        with self._session_factory() as db:
            row = db.get(QuarantineRecordModel, quarantine_id)
            return self._serialize_quarantine(row) if row else None

    def purge_expired_quarantine(self) -> int:
        with self._session_factory() as db:
            now = datetime.now(timezone.utc)
            res = db.execute(
                delete(QuarantineRecordModel).where(
                    QuarantineRecordModel.expires_at.is_not(None),
                    QuarantineRecordModel.expires_at <= now,
                )
            )
            db.commit()
            return int(res.rowcount or 0)

    def save_metric_snapshot(self, snapshot: dict[str, Any]) -> None:
        with self._session_factory() as db:
            db.add(
                MetricSnapshotModel(
                    dataset_label=snapshot.get("dataset_label", "benchmark"),
                    snapshot_json=json.dumps(snapshot, default=str),
                )
            )
            db.commit()

    def get_latest_metric_snapshot(self) -> dict[str, Any] | None:
        with self._session_factory() as db:
            row = db.scalars(
                select(MetricSnapshotModel).order_by(desc(MetricSnapshotModel.id)).limit(1)
            ).first()
            return json.loads(row.snapshot_json) if row else None

    def list_all_runs(self) -> list[dict[str, Any]]:
        with self._session_factory() as db:
            rows = db.scalars(
                select(ValidationRunModel).order_by(desc(ValidationRunModel.created_at))
            ).all()
            return [self._serialize_run(r, []) for r in rows]

    @staticmethod
    def _serialize_run(row: ValidationRunModel, traces: list[TraceEventModel]) -> dict[str, Any]:
        return {
            "run_id": row.run_id,
            "correlation_id": row.correlation_id,
            "status": row.status,
            "source_mode": row.source_mode,
            "timestamp": row.created_at.isoformat() if row.created_at else "",
            "egress_allowed": row.egress_allowed,
            "validated_output": (
                json.loads(row.validated_output_json)
                if row.status == "accepted" and row.validated_output_json
                else None
            ),
            "egress_receipt": (
                json.loads(row.egress_receipt_json)
                if row.status == "accepted" and row.egress_receipt_json
                else None
            ),
            "failing_rule_id": row.failing_rule_id,
            "safe_reason": row.safe_reason,
            "error_category": row.error_category,
            "quarantine_id": row.quarantine_id,
            "outcomes": [
                {
                    "rule_id": o.rule_id,
                    "stage": o.stage,
                    "status": o.status,
                    "ok": o.ok,
                    "safe_reason": o.safe_reason,
                    "duration_ms": o.duration_ms,
                }
                for o in row.outcomes
            ],
            "traces": [
                {
                    "timestamp": t.created_at.isoformat() if t.created_at else "",
                    "correlation_id": t.correlation_id,
                    "run_id": t.run_id,
                    "stage": t.stage,
                    "provider_label": t.provider_label,
                    "attempt": t.attempt,
                    "duration_ms": t.duration_ms,
                    "outcome": t.outcome,
                    "error_category": t.error_category,
                    "details": json.loads(t.details_json),
                }
                for t in traces
            ],
            "total_duration_ms": row.total_duration_ms,
        }

    @staticmethod
    def _serialize_quarantine(row: QuarantineRecordModel) -> dict[str, Any]:
        return {
            "quarantine_id": row.quarantine_id,
            "run_id": row.run_id,
            "correlation_id": row.correlation_id,
            "timestamp": row.created_at.isoformat() if row.created_at else "",
            "expires_at": row.expires_at.isoformat() if row.expires_at else None,
            "failing_rule_id": row.failing_rule_id,
            "safe_reason": row.safe_reason,
            "redacted_payload": json.loads(row.redacted_payload_json),
            "quarantine_file": row.quarantine_file,
        }
