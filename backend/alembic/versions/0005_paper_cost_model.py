"""Paper trading cost model

Revision ID: 0005_paper_cost_model
Revises: 0004_paper_trading
Create Date: 2026-12-20
"""
from alembic import op
import sqlalchemy as sa

revision = '0005_paper_cost_model'
down_revision = '0004_paper_trading'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('orders', sa.Column('reference_price', sa.Float(), nullable=True))
    op.add_column('orders', sa.Column('spread_bps', sa.Float(), nullable=True))
    op.add_column('orders', sa.Column('slippage_bps', sa.Float(), nullable=True))
    op.add_column('orders', sa.Column('commission_bps', sa.Float(), nullable=True))
    op.add_column('orders', sa.Column('fees', sa.Float(), nullable=False, server_default=sa.text('0')))

    op.add_column('positions', sa.Column('reference_entry_price', sa.Float(), nullable=True))
    op.add_column('positions', sa.Column('gross_pnl', sa.Float(), nullable=False, server_default=sa.text('0')))
    op.add_column('positions', sa.Column('entry_fee', sa.Float(), nullable=False, server_default=sa.text('0')))
    op.add_column('positions', sa.Column('exit_fee', sa.Float(), nullable=False, server_default=sa.text('0')))
    op.add_column('positions', sa.Column('fees', sa.Float(), nullable=False, server_default=sa.text('0')))
    op.add_column('positions', sa.Column('spread_bps', sa.Float(), nullable=True))
    op.add_column('positions', sa.Column('slippage_bps', sa.Float(), nullable=True))
    op.add_column('positions', sa.Column('commission_bps', sa.Float(), nullable=True))

    op.add_column('trades', sa.Column('reference_entry_price', sa.Float(), nullable=True))
    op.add_column('trades', sa.Column('reference_exit_price', sa.Float(), nullable=True))
    op.add_column('trades', sa.Column('gross_pnl', sa.Float(), nullable=False, server_default=sa.text('0')))
    op.add_column('trades', sa.Column('entry_fee', sa.Float(), nullable=False, server_default=sa.text('0')))
    op.add_column('trades', sa.Column('exit_fee', sa.Float(), nullable=False, server_default=sa.text('0')))
    op.add_column('trades', sa.Column('fees', sa.Float(), nullable=False, server_default=sa.text('0')))
    op.add_column('trades', sa.Column('spread_bps', sa.Float(), nullable=True))
    op.add_column('trades', sa.Column('slippage_bps', sa.Float(), nullable=True))
    op.add_column('trades', sa.Column('commission_bps', sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column('trades', 'commission_bps')
    op.drop_column('trades', 'slippage_bps')
    op.drop_column('trades', 'spread_bps')
    op.drop_column('trades', 'fees')
    op.drop_column('trades', 'exit_fee')
    op.drop_column('trades', 'entry_fee')
    op.drop_column('trades', 'gross_pnl')
    op.drop_column('trades', 'reference_exit_price')
    op.drop_column('trades', 'reference_entry_price')

    op.drop_column('positions', 'commission_bps')
    op.drop_column('positions', 'slippage_bps')
    op.drop_column('positions', 'spread_bps')
    op.drop_column('positions', 'fees')
    op.drop_column('positions', 'exit_fee')
    op.drop_column('positions', 'entry_fee')
    op.drop_column('positions', 'gross_pnl')
    op.drop_column('positions', 'reference_entry_price')

    op.drop_column('orders', 'fees')
    op.drop_column('orders', 'commission_bps')
    op.drop_column('orders', 'slippage_bps')
    op.drop_column('orders', 'spread_bps')
    op.drop_column('orders', 'reference_price')
