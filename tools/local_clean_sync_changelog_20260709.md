
## 2026-07-09 - Local clean sync workspace prepared

### Context
- After live server project-root cleanup, local `D:\gravity\trading` was also found cluttered with remote scratch folders, temporary scripts, old skill clones, and generated reports.
- Goal: align local working structure with the cleaned live server without overwriting the active local workspace.

### Actions
- Created a selective code/docs/config archive on live server:
  - `/tmp/trading_clean_code_sync_20260709T121940Z_nosymlink.tgz`
- Excluded heavy or runtime-only paths from the archive:
  - `.venv`
  - runtime/log/report directories
  - `data_lake`
  - `crypto`
  - `backups`
  - `signal_layer/data`
  - `ws_collector/data`
  - `research_lab/features`
- Excluded Linux runtime symlinks that do not extract cleanly on Windows:
  - `signal_layer/dashboard/*summary.json`
- Extracted clean local workspace candidate:
  - `D:\gravity\trading_clean_sync_20260709T121940Z`
- Clean sync verification:
  - `1246` files
  - about `32.4 MB`
  - no excluded heavy/runtime directories detected.

### Local Cleanup
- Generated local cleanup manifest:
  - `D:\gravity\local_cleanup_archive\local_cleanup_manifest_20260709T124246Z.json`
- Moved only `archive_candidate` local clutter to archive:
  - archive root: `D:\gravity\local_cleanup_archive\local_root_archive_20260709T132201Z`
  - apply report: `D:\gravity\local_cleanup_archive\local_cleanup_apply_phase1_20260709T132201Z.json`
  - moved count: `93`
  - moved size: `2020.967 MB`
  - verification: `all_verified=true`

### Safety Notes
- Existing `D:\gravity\trading` was not replaced.
- `keep` and `review` classes were left untouched.
- Local `.codex`, `.claude`, `.agents`, and current active module directories were not moved.
- Existing local `.git` appears present but not healthy; `git status` still reports not a git repository. Git repair is left as a separate task.

### Next Step
- Keep both workspaces for now:
  - active old workspace: `D:\gravity\trading`
  - clean candidate: `D:\gravity\trading_clean_sync_20260709T121940Z`
- If promoted later, archive old `D:\gravity\trading`, rename clean candidate, then copy back local-only agent folders if needed.
