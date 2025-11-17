"""add communications models

Revision ID: add_comms_20250117
Revises: 20250117_initial_migration
Create Date: 2025-01-17

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'add_comms_20250117'
down_revision = '20250117_initial_migration'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create comm_scenarios table
    op.create_table(
        'comm_scenarios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('domain_modes', postgresql.JSON(astext_type=sa.Text()), nullable=False),
        sa.Column('environment_config_id', sa.Integer(), nullable=True),
        sa.Column('traffic_profile', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('latency_budget_ms', sa.Integer(), nullable=True),
        sa.Column('throughput_target_bps', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('created_by', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_comm_scenarios_id'), 'comm_scenarios', ['id'], unique=False)

    # Create link_configs table
    op.create_table(
        'link_configs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('comm_scenario_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('link_type', sa.Enum('acoustic', 'optical', 'rf', name='linktype'), nullable=False),
        sa.Column('center_frequency_hz', sa.Float(), nullable=True),
        sa.Column('bandwidth_hz', sa.Float(), nullable=True),
        sa.Column('tx_power_db', sa.Float(), nullable=True),
        sa.Column('noise_figure_db', sa.Float(), nullable=True),
        sa.Column('range_m', sa.Float(), nullable=True),
        sa.Column('depth_m', sa.Float(), nullable=True),
        sa.Column('modulation_scheme', sa.Enum('bpsk', 'qpsk', '8psk', '16qam', '64qam', '256qam', name='modulationscheme'), nullable=False),
        sa.Column('fec_scheme', sa.Enum('none', 'rs', 'conv', 'ldpc', name='fecscheme'), nullable=False),
        sa.Column('code_rate', sa.Float(), nullable=True),
        sa.Column('mac_protocol', sa.Enum('aloha', 'csma_ca', 'tdma', 'hybrid', name='macprotocol'), nullable=False),
        sa.Column('additional_params', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['comm_scenario_id'], ['comm_scenarios.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_link_configs_id'), 'link_configs', ['id'], unique=False)

    # Create comms_simulation_runs table
    op.create_table(
        'comms_simulation_runs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('comm_scenario_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.Enum('pending', 'running', 'completed', 'failed', name='simulationstatus'), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('parameters', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('results_location', sa.String(length=512), nullable=True),
        sa.Column('summary_metrics', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('created_by', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['comm_scenario_id'], ['comm_scenarios.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_comms_simulation_runs_id'), 'comms_simulation_runs', ['id'], unique=False)


def downgrade() -> None:
    # Drop tables
    op.drop_index(op.f('ix_comms_simulation_runs_id'), table_name='comms_simulation_runs')
    op.drop_table('comms_simulation_runs')

    op.drop_index(op.f('ix_link_configs_id'), table_name='link_configs')
    op.drop_table('link_configs')

    op.drop_index(op.f('ix_comm_scenarios_id'), table_name='comm_scenarios')
    op.drop_table('comm_scenarios')

    # Drop enums
    op.execute('DROP TYPE IF EXISTS linktype')
    op.execute('DROP TYPE IF EXISTS modulationscheme')
    op.execute('DROP TYPE IF EXISTS fecscheme')
    op.execute('DROP TYPE IF EXISTS macprotocol')
