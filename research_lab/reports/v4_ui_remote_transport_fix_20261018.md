# V4 remote UI transport correction — LIVE

Installed 2026-10-18 15:20:12 UTC / 18:20 local time on TrueNAS
192.168.100.197, `/mnt/SlotEng/Project/trading`. Human approval: "düzelt".

## Cause and change

Office-local API assembled a valid ~3.93 MB snapshot in 0.37 seconds. Remote
responses ended around ten seconds with only 2.41 MB received despite declared
Content-Length 3.93 MB. UI Gunicorn logged socket sendall TimeoutError: existing
read-only socket write budget is 8 seconds, as is browser snapshot timeout.
The same closed history was repeated in four response branches. This is direct
transport evidence, not proof of a unique physical-network/MTU fault.

Only three production files changed:

- `execution_layer_v4/ui/app.py`: additive `?view=live` omits duplicate history
  while preserving full accounting aggregates, open positions and orders. Separate
  GET `/api/closed-trades` filters before pagination (max50 rows) over the existing
  bounded window (600 clean/archive,128 excluded). Window limit is explicit, not
  advertised as the whole historical database. Legacy snapshot remains compatible.
  Negotiated gzip applies only to successful snapshot/history GETs, never admin
  writes. Index is no-store to pick up versioned JS. Socket budget unchanged.
- `execution_layer_v4/ui/static/app.js`: independent live2s/history10s refresh,
  server-side search/filters and previous/next controls, cancellation tokens to
  prevent old scope responses replacing newer ones. Offline/error/old-success
  banner survives independent authority rendering; stale close buttons disabled.
  Connection recovery retries on the next normal cycle and online event.
- `execution_layer_v4/ui/templates/index.html`: pager, alert banner, JS cache bust.

Closed canonical DB, ledgers, eligibility, funding interpretation and source/cash
accounting were not edited or reset. No new Binance request, order, gate, strategy,
Collector or engine change. New research verification/deploy scripts and tests are
not daemons. Only existing UI workers received HUP, no container/App/server restart.

## Verification

Cold standalone runner `tools/verify_ui_transport_20261018.py`:

- 30 local tests,0failed/0skipped;30 staged actual UI-image tests,0failed/0skipped.
- 30 installed actual UI-image tests,0failed/0skipped. Installed tests read the
  actual UI directory through an isolated temporary symlink, no test deployment
  into production. First installed runner attempt lacked a production test file;
  corrected test-root setup, not production code. A permissions error creating
  that scratch directory was resolved only inside container temporary storage.
- Network disabled in all cold runs. JS `node --check` passes. Cash totals, open
  state, incidents, funding unknown/as-of data and compatibility asserted.
- One older unrelated operator-surface assertion expects "Eleme nedenleri" absent
  from the unchanged original template too; it was not altered to manufacture a
  passing result. Focused verification above excludes that preexisting failure.

Live remote HTTP measurements from this workstation, gzip requested:

| Host | Live wire / JSON bytes | Live time | History50 wire / JSON bytes | History time |
| --- | ---: | ---: | ---: | ---: |
| 192.168.100.197 | 6,546 / 23,595 | 0.685s | 8,951 / 58,238 | 0.713s |
| 100.92.45.106 (new NAS Tailscale) | 6,537 / 23,594 | 0.632s | 8,953 / 58,239 | 0.770s |

All four responses complete, valid JSON, expected schemas. No longer reproduces
the truncated large response on these tested routes. Old 100.125.248.73 is not
the verified new NAS address; do not present it as current authority.

Playwright skill used for actual browser QA (read-only UI interactions):

- LAN URL and direct Tailscale URL both render fresh live state and50 history rows.
- Next page shows51–100/600; archive scope change works.
- Simulated browser offline shows stale alert, unknown current-protection headline
  and disabled close buttons. Back online automatically recovers live/history and
  reenables controls. No position close clicked. Expected offline network errors
  only; final fresh Tailscale page has0console errors/warnings.
- Visually inspected screenshot `output/playwright/v4-ui-transport-20261018/online.png`;
  offline screenshot also retained. Paging remains beneath closed table.

15:23 UTC read-only manager verification: actualPID1264621 alive, unchanged
epoch1792325588578,ACTIVE_DEMO/ordersON,statusage1680ms; settingsSHA unchanged
`a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690`.

## Backup and rollback

Backup `/mnt/SlotEng/Project/trading/backups/v4_ui_transport_20261018T152012Z`,
includes verified original three files, deployment receipt with original/installed
SHA256s, and scoped rollback script. No rollback executed.

```text
sudo -n python3 /mnt/SlotEng/Project/trading/backups/v4_ui_transport_20261018T152012Z/deploy_ui_transport_20261018.py --rollback /mnt/SlotEng/Project/trading/backups/v4_ui_transport_20261018T152012Z
```

Rollback refuses drift, restores only those UI files, HUPs only UI workers.
User should reload the existing page once (Ctrl+F5). Their own home browser's
post-fix response is not independently confirmed until they check; do not claim
every outside network has been tested. Trading economic goal remains OPEN;
sealed observation/report dates and deferred backed-up clean start unchanged.
