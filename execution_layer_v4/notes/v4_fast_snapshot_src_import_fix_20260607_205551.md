# v4_fast_snapshot_src_import_fix_20260607_205551

Date UTC: 2026-06-07T20:55:51+00:00

Purpose:
- Fix fast_exchange_snapshot_once.py import path.
- BinanceClient lives in src/binance_client.py.
- Previous script failed because it imported binance_client before adding src to sys.path.

Scope:
- Import path fix only.
- Read-only snapshot behavior unchanged.
- No signal decision change.
- No candidate selection change.
- No submit rule change.
- No cooldown/slippage/TP/stop/profit-lock change.

Rollback:
cp -a backups/fast_snapshot_src_import_fix/fast_exchange_snapshot_once.py.bak_v4_fast_snapshot_src_import_fix_20260607_205551 fast_exchange_snapshot_once.py
python3 -m py_compile fast_exchange_snapshot_once.py
