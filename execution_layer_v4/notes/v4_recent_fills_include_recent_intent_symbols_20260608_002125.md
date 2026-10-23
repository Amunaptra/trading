# v4_recent_fills_include_recent_intent_symbols_20260608_002125

Date UTC: 2026-06-08T00:21:25+00:00

Purpose:
- Fix missing exit fills for symbols that just closed.
- sync_recent_fills_once.py returned only active/open symbols when active_symbols existed.
- SIRENUSDT closed and disappeared from current positions, so recent fills no longer queried SIREN.
- Binance trade history shows SIREN exit fill, but recent_fills/closed_trades missed it.

Behavior:
- recent fills symbols = active/open symbols + recent order_intents symbols.
- Active symbols use recent_fills_lookback_ms.
- Recent intent symbols use their created_at as start time.
- Does not write exchange orders.
- Does not change lifecycle/protection/submit behavior.

Scope:
- Read/sync coverage only.
- No order submit behavior change.
- No stop/TP/profit-lock behavior change.
- No signal decision change.
- Improves JSONL truth for DB mirror/read-model.

Rollback:
cp -a backups/recent_fills_include_recent_intent_symbols/sync_recent_fills_once.py.bak_v4_recent_fills_include_recent_intent_symbols_20260608_002125 sync_recent_fills_once.py
python3 -m py_compile sync_recent_fills_once.py
