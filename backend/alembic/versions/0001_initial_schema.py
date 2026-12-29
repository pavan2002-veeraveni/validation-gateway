"""Initial validation gateway schema."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "validation_runs",
        sa.Column("run_id", sa.String(64), primary_key=True),
        sa.Column("correlation_id", sa.String(64), nullable=False, index=True),
        sa.Column("status", sa.String(32), nullable=False, index=True),
        sa.Column("source_mode", sa.String(48), nullable=False),
        sa.Column("egress_allowed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("failing_rule_id", sa.String(64), nullable=True),
        sa.Column("safe_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("error_category", sa.String(64), nullable=True),
        sa.Column("quarantine_id", sa.String(64), nullable=True),
        sa.Column("validated_output_json", sa.Text(), nullable=True),
        sa.Column("egress_receipt_json", sa.Text(), nullable=True),
        sa.Column("total_duration_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "validator_outcomes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("run_id", sa.String(64), sa.ForeignKey("validation_runs.run_id", ondelete="CASCADE"), index=True),
        sa.Column("rule_id", sa.String(64), nullable=False, index=True),
        sa.Column("stage", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("safe_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0"),
    )
    op.create_table(
        "quarantine_records",
        sa.Column("quarantine_id", sa.String(64), primary_key=True),
        sa.Column("run_id", sa.String(64), nullable=False, index=True),
        sa.Column("correlation_id", sa.String(64), nullable=False, index=True),
        sa.Column("failing_rule_id", sa.String(64), nullable=False, index=True),
        sa.Column("safe_reason", sa.Text(), nullable=False),
        sa.Column("redacted_payload_json", sa.Text(), nullable=False),
        sa.Column("quarantine_file", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "trace_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("correlation_id", sa.String(64), nullable=False, index=True),
        sa.Column("run_id", sa.String(64), nullable=True, index=True),
        sa.Column("stage", sa.String(64), nullable=False),
        sa.Column("provider_label", sa.String(128), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("error_category", sa.String(64), nullable=True),
        sa.Column("details_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "metric_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("dataset_label", sa.String(128), nullable=False),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("metric_snapshots")
    op.drop_table("trace_events")
    op.drop_table("quarantine_records")
    op.drop_table("validator_outcomes")
    op.drop_table("validation_runs")
