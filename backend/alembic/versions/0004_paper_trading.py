"""Phase 7 paper trading tables

Revision ID: 0004_paper_trading
Revises: 0003_audit_log
Create Date: 2026-03-13
"""
from alembic import op
import sqlalchemy as sa

revision = '0004_paper_trading'
down_revision = '0003_audit_log'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'orders',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('symbol', sa.String(length=30), nullable=False),
        sa.Column('timeframe', sa.String(length=10), nullable=False),
        sa.Column('side', sa.String(length=10), nullable=False),
        sa.Column('order_type', sa.String(length=20), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('requested_price', sa.Float(), nullable=True),
        sa.Column('filled_price', sa.Float(), nullable=True),
        sa.Column('stop_loss', sa.Float(), nullable=True),
        sa.Column('take_profit', sa.Float(), nullable=True),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('mode', sa.String(length=20), nullable=False),
        sa.Column('broker', sa.String(length=50), nullable=False),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('idempotency_key', sa.String(length=100), nullable=True),
        sa.Column('is_simulated', sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index('ix_orders_created_at', 'orders', ['created_at'])
    op.create_index('ix_orders_symbol', 'orders', ['symbol'])
    op.create_index('ix_orders_idempotency_key', 'orders', ['idempotency_key'], unique=True)

    op.create_table(
        'positions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('symbol', sa.String(length=30), nullable=False),
        sa.Column('side', sa.String(length=10), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('entry_price', sa.Float(), nullable=False),
        sa.Column('stop_loss', sa.Float(), nullable=True),
        sa.Column('take_profit', sa.Float(), nullable=True),
        sa.Column('close_price', sa.Float(), nullable=True),
        sa.Column('pnl', sa.Float(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('mode', sa.String(length=20), nullable=False),
        sa.Column('broker', sa.String(length=50), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=True),
        sa.Column('is_simulated', sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index('ix_positions_opened_at', 'positions', ['opened_at'])
    op.create_index('ix_positions_symbol', 'positions', ['symbol'])

    op.create_table(
        'trades',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('symbol', sa.String(length=30), nullable=False),
        sa.Column('side', sa.String(length=10), nullable=False),
        sa.Column('quantity', sa.Float(), nullable=False),
        sa.Column('entry_price', sa.Float(), nullable=False),
        sa.Column('exit_price', sa.Float(), nullable=False),
        sa.Column('pnl', sa.Float(), nullable=False),
        sa.Column('mode', sa.String(length=20), nullable=False),
        sa.Column('position_id', sa.Integer(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
    )
    op.create_index('ix_trades_created_at', 'trades', ['created_at'])
    op.create_index('ix_trades_symbol', 'trades', ['symbol'])


def downgrade() -> None:
    op.drop_index('ix_trades_symbol', table_name='trades')
    op.drop_index('ix_trades_created_at', table_name='trades')
    op.drop_table('trades')
    op.drop_index('ix_positions_symbol', table_name='positions')
    op.drop_index('ix_positions_opened_at', table_name='positions')
    op.drop_table('positions')
    op.drop_index('ix_orders_idempotency_key', table_name='orders')
    op.drop_index('ix_orders_symbol', table_name='orders')
    op.drop_index('ix_orders_created_at', table_name='orders')
    op.drop_table('orders')
