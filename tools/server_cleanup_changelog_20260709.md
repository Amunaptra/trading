
## 2026-07-09 - Server project-root cleanup phase1

### Context
- Live root: `/srv/ai-server/trading`
- Goal: reduce project-root clutter without deleting active runtime/config/history inputs.
- Method: inventory first, classify candidates, move only old rollback/archive files to mounted USB.

### Reports
- Inventory before cleanup: `/srv/ai-server/trading/maintenance/reports/server_cleanup_inventory_20260709T001513Z.txt`
- Cleanup plan before cleanup: `/srv/ai-server/trading/maintenance/reports/server_cleanup_plan_20260709T024216Z.md`
- Apply manifest: `/srv/ai-server/trading/maintenance/reports/server_cleanup_apply_phase1_20260709T063337Z.json`
- Inventory after cleanup: `/srv/ai-server/trading/maintenance/reports/server_cleanup_inventory_20260709T064220Z.txt`
- Cleanup plan after cleanup: `/srv/ai-server/trading/maintenance/reports/server_cleanup_plan_20260709T064229Z.md`

### Changes
- Moved old cleanup candidates to USB archive:
  - USB archive root: `/mnt/usbbackup/gravity_trading_cleanup_archive/20260709T063337Z`
  - Moved count: `8`
  - Moved size: `44.473 GB`
  - Verification: `all_verified=true`
- Moved the historical pre-compact archive off hot project root:
  - from `/srv/ai-server/trading/signal_layer/data/archive/decisions.pre_compact_20260605_123706.jsonl`
  - to USB archive preserving relative path.
  - left marker: `/srv/ai-server/trading/signal_layer/data/archive/decisions.pre_compact_20260605_123706.jsonl.MOVED_TO_USB.txt`
- Moved old runtime compaction backups `20260702_003500` through `20260708_003500` to USB.
- Kept current rollback backup in hot root:
  - `/srv/ai-server/trading/backups/runtime_jsonl_compaction/20260709_003500`

### Verification
- Live project root size changed from about `178G` to `133G`.
- USB archive size after move: about `45G`.
- Active service check after cleanup showed V4 UI, LLM UI, V4 timers, JSONL partition timer, runtime compaction timer, and health audit timer active/waiting as expected.
- Post-cleanup plan reduced first-pass candidates from `46.815 GB` to `2.342 GB`.

### Safety Notes
- No active runtime/config file was moved.
- No permanent delete was performed.
- Remaining candidates are mostly review/manual archive areas: `archive`, `archives`, `old_doc`, `.codex_tmp`, root `.bak` docs, and current runtime compaction backup.
