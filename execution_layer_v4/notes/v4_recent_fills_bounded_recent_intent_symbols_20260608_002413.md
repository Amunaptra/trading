# v4_recent_fills_bounded_recent_intent_symbols_20260608_002413

Date UTC: 2026-06-08T00:24:13+00:00

Purpose:
- Bound recent intent symbol expansion in sync_recent_fills_once.py.
- Previous patch included too many historical intent symbols, causing long Binance userTrades loop.
- Need to recover just-closed symbols like SIRENUSDT without scanning old universe.

Behavior:
- Include active/open symbols.
- Include only recent order_intents within recent_fills_intent_symbol_lookback_ms, default 6h.
- Limit recent intent symbols to recent_fills_intent_symbol_limit, default 30.
- Read-only sync only.

Scope:
- No exchange write.
- No order submit change.
- No stop/TP/profit-lock change.
- No signal decision change.

Rollback:
cp -a backups/recent_fills_bounded_recent_intent_symbols/sync_recent_fills_once.py.bak_v4_recent_fills_bounded_recent_intent_symbols_20260608_002413 sync_recent_fills_once.py
python3 -m py_compile sync_recent_fills_once.py
