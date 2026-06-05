"""add performance indexes for common queries

Adds indexes that accelerate dashboard aggregation and run-history queries:
- simulation_runs.status (filtering by run state)
- simulation_runs.created_at (time-ordered history, dashboard windows)
- missions.updated_at (recently-updated listings)

Revision ID: perf_idx_20260605
Revises: add_audit_20250124
Create Date: 2026-06-05

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = 'perf_idx_20260605'
down_revision = 'add_audit_20250124'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        'ix_simulation_runs_status', 'simulation_runs', ['status'], unique=False
    )
    op.create_index(
        'ix_simulation_runs_created_at', 'simulation_runs', ['created_at'], unique=False
    )
    op.create_index(
        'ix_missions_updated_at', 'missions', ['updated_at'], unique=False
    )


def downgrade() -> None:
    op.drop_index('ix_missions_updated_at', table_name='missions')
    op.drop_index('ix_simulation_runs_created_at', table_name='simulation_runs')
    op.drop_index('ix_simulation_runs_status', table_name='simulation_runs')
