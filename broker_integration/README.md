# Broker Integration

Phase 1 provides a broker-independent interface boundary.

- `base_adapter/`: adapter contract (to be implemented as real broker-agnostic interface).
- `paper_broker/`: local simulation adapter (Phase 7 implementation target).
- `adapters/`: real broker adapters only after official API verification.

Rules:
- No invented broker endpoints.
- No real trading by default.
- Demo before live.
- Execution must pass through Risk Engine.
