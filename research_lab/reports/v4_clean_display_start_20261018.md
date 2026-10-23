# User-requested clean evaluation display — LIVE

New start: **18 October 2026 18:32:05 local / 15:32:05.306 UTC**.
ID `clean_display_20261018T153205Z`, entry boundary `1792337525306` ms.

The user's renewed request is applied now to the active evaluation display.
Earlier deferred wording had kept the old results visible. That deferral is no
longer applicable to the display reset. This does not declare the stop-root-cause
goal complete or shorten/rewrite the sealed prospective research period.

## What changed

- Three UI files plus new display-only manifest
  `execution_layer_v4/config/ui_evaluation_epoch_v1.json`.
- Current clean/source-cash scopes include only positions **opened** at/after
  the boundary. Earlier open positions remain managed but their eventual closes
  stay outside this fresh sample. Unknown entry clocks cannot enter it.
- Old outcomes, cash, manual/technical incidents and canonical evaluation flags
  remain untouched. History is retained under Archive and in the durable backup;
  no canonical JSONL/DB/ownership/attempt/idempotency record was deleted.
- Original financial evaluation policy, source decisions, risk settings and
  sealed cold reader remain unchanged. UI epoch is not an execution gate.

## Backup and actual restoration

`/mnt/SlotEng/Project/trading/backups/v4_clean_display_20261018T153117Z`

The parity-matched canonical source contains **916** closed records, net
**-77.69221875 USDT** across all source history. Both winners and losers retained.
Source SHA256 `ad703cd068ed75fd842b92ce1c92791c71536356aff626bc7f06c99ccd78e9c1`.
Backed up exact JSONL/read model, evaluation settings/operator notes, original UI,
manager/positions/profit-lock evidence and materializer source. SQLite online
backup API preserved reservations841rows and attempts2256rows, both integrity OK.
These are individually consistent SQLite snapshots, not a claim of a global
cross-database transaction or a backup of unrelated research tables.

The actual production materializer rebuilt an isolated DuckDB from the backed-up
source under `isolated_restore/`: all916 rows restored; count, outcomes, latest20,
net and **full payload** parity true. Live DuckDB was never opened for writing.
Proofs: `backup_verification.json`, `display_activation.json`, `new_ui_epoch.json`
inside backup. Original/installed file hashes are in the activation receipt.

## Live acceptance

- Local33, staged actual-image33, installed actual-image33 tests pass,0skip;
  cold tests deny network. JS syntax passes. An initially missing staging-only
  source dependency was supplied before successful tests/activation.
- API: clean closed count0, clean net0, source-cash net0; current history page0.
  Archive still returns its existing bounded600-row window.
- Actual Playwright browser shows0USDT clean/source net, no current closed rows,
  explicit18:32:05entry boundary. Screenshot:
  `output/playwright/v4-ui-transport-20261018/clean-start.png`.
- Existing open position remains visible with2protection orders. The earlier
  position that closed naturally before this boundary is included in the backup,
  not erased or called a new result. No close/cancel/stop action was submitted.
- Actual manager PID1264621 alive, sameepoch1792325588578, ACTIVE_DEMO/ordersON;
  latest read statusage655ms. Original financial policySHA59fcad... and risk
  settingsSHAa5e4ec... unchanged. Only UI workers HUP; no engine/container restart.

First post-boundary natural closure is not yet observed; classification of that
future event remains to be verified. Current zero-result acceptance is verified,
not a profitability claim. Full economic goal remains open.

Rollback (prepared, not executed):

```text
sudo -n python3 /mnt/SlotEng/Project/trading/backups/v4_clean_display_20261018T153117Z/deploy_ui_clean_epoch_20261018.py --backup /mnt/SlotEng/Project/trading/backups/v4_clean_display_20261018T153117Z --rollback
```

It hash-checks/restores only the prior UI files, removes only its own exact backed
up display manifest, and reloads only UI workers. Financial history stays intact.
