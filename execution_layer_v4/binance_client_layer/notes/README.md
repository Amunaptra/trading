# V4 Binance Client Layer

Purpose:
- Isolated Binance connectivity and endpoint health layer.
- Read-only in phase 1.
- Does not submit orders.
- Does not change leverage/margin.
- Does not place/cancel stop or TP.
- Does not write V4 core state.

Phase 1 outputs:
- runtime/binance_client_health.json
- runtime/binance_client_events.jsonl

Supported env keys:
- BINANCE_FUTURES_API_KEY
- BINANCE_FUTURES_API_SECRET
- BINANCE_FUTURES_BASE_URL
- BINANCE_FUTURES_RECV_WINDOW
- BINANCE_FUTURES_ENV_ROLE
