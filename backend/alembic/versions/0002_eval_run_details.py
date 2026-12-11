"""Add details_json column to model_evaluation_runs for calibration curves and gate telemetry.

Revision ID: 0002_eval_run_details
Revises: 0001_initial_schema_rls
Create Date: 2026-12-11
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_eval_run_details"
down_revision = "0001_initial_schema_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "model_evaluation_runs",
        sa.Column(
            "details_json",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("model_evaluation_runs", "details_json")
