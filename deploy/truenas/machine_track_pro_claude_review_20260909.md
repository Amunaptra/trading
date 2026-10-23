# Independent Claude CLI review — Machine Track Pro / Stream Hub

Date: 2026-09-09. The review was run locally with the Claude CLI in print
mode, authenticated through claude.ai. The CLI was restricted to the `Read`
tool and explicitly denied Edit/Write/Bash. No SSH, remote host, service
restart, or file mutation was performed by the review.

## Machine Track Pro — actual review response

### Confirmed

- **Bot-off ≠ read-only enforcement**: `BOT_AUTOSTART: "0"` stops the bot process from starting, but the API container itself has no read-only guard — `/api/*` write endpoints aren't disabled by this flag, and the container isn't run with `read_only: true` or a read-only volume mount. The doc's claim of "running read-only" describes observed behavior, not an enforced constraint.
- **SQLite consistency check is real but point-in-time**: matching DB SHA-256 and `PRAGMA integrity_check: ok` are recorded. No WAL-mode statement is recorded; if the source DB uses WAL, copying only `.db` without `-wal`/`-shm` risks an inconsistent snapshot unless checkpointed first.
- **Persisted mounts are bind mounts**: DB, uploads, and bot log are host-path binds, so persistence depends on the target host directory rather than named-volume guarantees.
- **API image evidence is pinned only in prose**: the compose file used `trackpro3-track-pro3-api:latest`; the recorded digest was not mechanically enforced. The UI used a timestamp tag, which is still mutable.

### Gaps

- No `image: ...@sha256:...` digest pins in the original compose file.
- No explicit `read_only: true`, filesystem lock, or endpoint-level write block; an external caller could still hit write routes.
- WAL/journal-mode handling was undocumented, including sidecar inclusion.
- ACL changes in the status document were broader than Machine Track Pro and lacked a scoped rollback step.
- Secret handling remained an open operational item even though secrets were not printed.

### Gates

- Treat this as staging, not cutover; UI verification, integrations/credentials decision, final SQLite backup, and rollback retention remain gates.
- Resolve the WAL checkpoint question before relying on the point-in-time hash.
- Move digest pinning into the compose file.
- Recognize raw `docker compose` lifecycle as distinct from TrueNAS Apps lifecycle before making it permanent.

## Stream Hub — actual review response

### Confirmed

- The old NAS TrueNAS app remains the sole production owner. The migration script's preparation phase only reads source config/DB/image and does not stop the old app.
- The script enforces image determinism by checking a full SHA-256 image ID before save and after load; the compose reference itself is still a local tag.
- The script verifies a complete file manifest (excluding documented image/migration paths) and a separate DB integrity/row-count summary.
- Target installation is TrueNAS Apps-managed through `app.create(custom_app=True, custom_compose_config=...)`, not raw `docker compose up`.

### Gaps

- Source write blocking is procedural: until the final phase stops the app, it can keep writing or restart. The one-time `STOPPED` assertion does not provide a persistent write lock.
- Effective target permissions for the stream-hub run-as UID/GID were not fully asserted in the script; parent ACL preservation is not equivalent to child ACL equivalence.
- The app config still uses a tag after the digest load check; a later retag could drift.
- Mount rewrite checks do not independently prove every backup/mDNS target path exists before `app.create`.
- Device SSH and Hub UI credentials remain external cutover blockers.

### Gates

- Verify device identities and credentials, effective UID/GID permissions, source write-block/restart behavior, and digest pinning.
- Complete the pending cryptographic parity scan before treating the copy as fully proven.
- No cutover has occurred.

## Local consequence

The staged Machine Track custom-app spec in this directory now uses the
verified API/UI digests, absolute `/mnt/SlotEng/Project/machine-track-pro`
mounts, a whole `backend/data` bind so SQLite sidecars persist, and an
`internal: true` Docker network. `BOT_AUTOSTART=0` remains enabled. The
internal network blocks staged API/bot external Telegram calls while retaining
host-published UI/API access; it does not make the API globally read-only.
