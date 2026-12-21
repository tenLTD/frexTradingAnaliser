"""Phase 2 data infrastructure

Revision ID: 0002_data_infrastructure
Revises: 0001_phase1_baseline
Create Date: 2026-03-13
"""
from alembic import op
import sqlalchemy as sa

revision = '0002_data_infrastructure'
down_revision = '0001_phase1_baseline'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'data_sources',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('category', sa.String(length=50), nullable=False),
        sa.Column('provider', sa.String(length=100), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('config_note', sa.Text(), nullable=True),
        sa.Column('last_checked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_data_sources_name', 'data_sources', ['name'], unique=True)

    op.create_table(
        'instruments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('symbol', sa.String(length=30), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('asset_class', sa.String(length=30), nullable=False),
        sa.Column('base_currency', sa.String(length=10), nullable=True),
        sa.Column('quote_currency', sa.String(length=10), nullable=True),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('data_status', sa.String(length=30), nullable=False),
    )
    op.create_index('ix_instruments_symbol', 'instruments', ['symbol'], unique=True)

    op.create_table(
        'market_candles',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('instrument_symbol', sa.String(length=30), nullable=False),
        sa.Column('timeframe', sa.String(length=10), nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('open', sa.Float(), nullable=False),
        sa.Column('high', sa.Float(), nullable=False),
        sa.Column('low', sa.Float(), nullable=False),
        sa.Column('close', sa.Float(), nullable=False),
        sa.Column('volume', sa.Float(), nullable=True),
        sa.Column('source', sa.String(length=100), nullable=False),
        sa.Column('is_simulated', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint('instrument_symbol', 'timeframe', 'timestamp', name='uq_candle'),
    )
    op.create_index('ix_market_candles_instrument_symbol', 'market_candles', ['instrument_symbol'])
    op.create_index('ix_market_candles_timestamp', 'market_candles', ['timestamp'])
    op.create_index('ix_candle_symbol_tf_ts', 'market_candles', ['instrument_symbol', 'timeframe', 'timestamp'])

    op.create_table(
        'economic_events',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('source', sa.String(length=100), nullable=False),
        sa.Column('country', sa.String(length=80), nullable=False),
        sa.Column('currency', sa.String(length=10), nullable=True),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('category', sa.String(length=80), nullable=False),
        sa.Column('impact', sa.String(length=20), nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
        sa.Column('actual', sa.String(length=50), nullable=True),
        sa.Column('forecast', sa.String(length=50), nullable=True),
        sa.Column('previous', sa.String(length=50), nullable=True),
    )
    op.create_index('ix_economic_events_timestamp', 'economic_events', ['timestamp'])

    op.create_table(
        'news_items',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('source', sa.String(length=100), nullable=False),
        sa.Column('headline', sa.String(length=500), nullable=False),
        sa.Column('url', sa.String(length=1000), nullable=True),
        sa.Column('country', sa.String(length=80), nullable=True),
        sa.Column('currency', sa.String(length=10), nullable=True),
        sa.Column('sentiment', sa.String(length=20), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('summary', sa.Text(), nullable=True),
    )
    op.create_index('ix_news_items_published_at', 'news_items', ['published_at'])


def downgrade() -> None:
    op.drop_index('ix_news_items_published_at', table_name='news_items')
    op.drop_table('news_items')
    op.drop_index('ix_economic_events_timestamp', table_name='economic_events')
    op.drop_table('economic_events')
    op.drop_index('ix_candle_symbol_tf_ts', table_name='market_candles')
    op.drop_index('ix_market_candles_timestamp', table_name='market_candles')
    op.drop_index('ix_market_candles_instrument_symbol', table_name='market_candles')
    op.drop_table('market_candles')
    op.drop_index('ix_instruments_symbol', table_name='instruments')
    op.drop_table('instruments')
    op.drop_index('ix_data_sources_name', table_name='data_sources')
    op.drop_table('data_sources')
