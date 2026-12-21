"""System state and model versions

Revision ID: 0006_system_state_models
Revises: 0005_paper_cost_model
Create Date: 2026-12-20
"""
from alembic import op
import sqlalchemy as sa

revision = '0006_system_state_models'
down_revision = '0005_paper_cost_model'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'system_state',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('key', sa.String(length=80), nullable=False),
        sa.Column('value', sa.String(length=255), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
    )
    op.create_index('ix_system_state_key', 'system_state', ['key'], unique=True)

    op.create_table(
        'model_versions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('version', sa.String(length=50), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('algorithm', sa.String(length=80), nullable=False),
        sa.Column('symbol', sa.String(length=30), nullable=False),
        sa.Column('timeframe', sa.String(length=10), nullable=False),
        sa.Column('metrics_json', sa.Text(), nullable=True),
        sa.Column('artifact_path', sa.Text(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
    )
    op.create_index('ix_model_versions_created_at', 'model_versions', ['created_at'])


def downgrade() -> None:
    op.drop_index('ix_model_versions_created_at', table_name='model_versions')
    op.drop_table('model_versions')
    op.drop_index('ix_system_state_key', table_name='system_state')
    op.drop_table('system_state')
