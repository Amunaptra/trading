# v4_partial_exit_telemetry_from_recent_fills_20260607_231231

Date UTC: 2026-06-07T23:12:31+00:00

Purpose:
- Add telemetry for partial exits / TP1 fills.
- sync_closed_trades_once.py intentionally does not write closed_trades.jsonl when exit_qty < entry_qty.
- PORTALUSDT showed partial exit: entry SELL 1804.1, exit BUY 902, remaining short open.
- closed_trades.jsonl should remain full-close truth, but partial exits need telemetry.

Behavior:
- In sync_recent_fills_once.py, if realizedPnl != 0:
  - record execution_quality_events.jsonl event partial_exit
  - append runtime/partial_exits.jsonl
- Existing entry_fill event remains unchanged.
- No change to order submit, stop, TP, profit-lock, or closed_trades full-close behavior.

Scope:
- Telemetry only.
- No exchange write.
- No signal decision change.
- No lifecycle state mutation.
- No DB migration script change; JSONL event truth becomes cleaner for mirror/read-model.

Rollback:
cp -a backups/partial_exit_telemetry_from_recent_fills/sync_recent_fills_once.py.bak_v4_partial_exit_telemetry_from_recent_fills_20260607_231231 sync_recent_fills_once.py
python3 -m py_compile sync_recent_fills_once.py
