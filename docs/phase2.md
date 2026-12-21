# Phase 2 - Status (current)

## Done
- Data source registry + metadata (config/auth/rate-limit/licensing/docs) and check endpoint.
- Instrument registry + stored historical candles (validated OHLC, dedupe, no simulated rows).
- CSV historical import endpoint and instrument data summary/freshness endpoint.
- Audit log model/service for data import/ingest events.
- Frontend Markets shows stored historical view + freshness; Settings shows source metadata.
- No fake live prices/news/events; external providers remain not connected.

## Not done yet (blocking next phases)
- Real provider adapters with actual connectivity/auth for market/economic/news/calendar.
- Scheduled ingestion jobs and freshness monitor.
- TradingView Lightweight Charts integration.
- Economic/news normalization/storage from verified sources.
- Broker adapter selection/verification (required before demo/live).
