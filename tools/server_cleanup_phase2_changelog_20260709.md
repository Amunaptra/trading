
## 2026-07-09 - Server project-root cleanup phase2

### Context
- Continued cleanup after phase1 without deleting files.
- Goal: remove non-hot root clutter while preserving active runtime/config/project-memory sources.

### Phase2 Changes
- USB archive root: `/mnt/usbbackup/gravity_trading_cleanup_archive/20260709T100901Z`
- Apply manifest: `/srv/ai-server/trading/maintenance/reports/server_cleanup_apply_phase2_20260709T100901Z.json`
- Moved count: `24`
- Moved size: `0.676 GB`
- Verification: `all_verified=true`
- Moved only non-hot root archive/cache/bak clutter:
  - `archive/`
  - `archives/`
  - `old_doc/`
  - `tmp_llm_extended_pullback_upload/`
  - `.codex_tmp/`
  - root `*.bak*` files
  - `tmp_shadow_v4_probe_done.txt`

### Phase2b Changes
- USB archive root: `/mnt/usbbackup/gravity_trading_cleanup_archive/20260709T102223Z`
- Apply manifest: `/srv/ai-server/trading/maintenance/reports/server_cleanup_apply_phase2b_20260709T102223Z.json`
- Moved count: `3`
- Verification: `all_verified=true`
- Moved only malformed/empty root artifacts:
  - `180s`
  - `ssh`
  - malformed directory named like a failed tar command.

### Verification
- Post-cleanup inventory: `/srv/ai-server/trading/maintenance/reports/server_cleanup_inventory_20260709T102247Z.txt`
- Post-cleanup plan: `/srv/ai-server/trading/maintenance/reports/server_cleanup_plan_20260709T102256Z.md`
- Remaining cleanup candidate: only current runtime compaction rollback backup, intentionally kept:
  - `/srv/ai-server/trading/backups/runtime_jsonl_compaction/20260709_003500`
- Active project memory and canonical docs were not moved:
  - `/srv/ai-server/trading/data_lake/project_memory`
  - `/srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md`
  - `/srv/ai-server/trading/OPERATIONS_RULES.md`
- Live services checked after cleanup: V4 UI, LLM UI, V4 timers, JSONL partition mirror, runtime compaction, and health audit remained active/running/waiting as expected.

### Safety Notes
- No permanent delete was performed.
- No active runtime/config file was moved.
- Current rollback backup remains in hot root for operational recovery.
