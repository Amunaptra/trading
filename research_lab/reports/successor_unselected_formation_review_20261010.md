# All-symbol formation evidence: no outcome-selected parameter fitting

Status: IN PROGRESS. Source capture and research measurements only; no live
signal, admission, execution, capital or exit policy changes.

## Source and ownership

Frozen TrueNAS `.197` feed history checkpoint at 2026-10-10T01:10:27.292Z;
SHA256 `44312d7d48bd96a4eef3cf2dd1b832e00e8cc51f69ceccab6eead5eb06e1d37b`.
Validated native checkpoint checksum/schema/receipt clocks against the actual
live membership, feed and entry-policy contracts, not the checkpoint's own
asserted hashes. This does NOT settle earlier deployment-generation ancestry
debt or prove market correctness. Source snapshot is a warm-history cache;
archived frozen copy is audit evidence, not a new live decision input.

522 symbols, 24 bars each, 12,528 live closed-WS receipts. All price prefixes
pass native Public source identity/grid/receipt/freshness checks at their actual
observed timestamps. Volume exists on 5,742 rows; older 6,786 rows lack it.
No REST bootstrap row used as fresh trigger; no Binance requests were made.
Native feed ~389 MiB / 2 GiB, cold sync ~43 MiB / 31 GiB at pre-run inspection.
No feed/manager restart, NAS reboot or Collector change.

## What is measured, without a new gate

`formation_economics_v3.py` measures event-owned formation interval, preformation
TR median, formation/prior TR ratio, signal/formation TR ratio, displacement
in frozen range-width units, directional efficiency, wick/close location and
base-asset volume ratios. No original stop, hourly decision, outcome label or
optimized threshold participates. Hacim burada base-asset toplamıdır; yönlü
alıcı/satıcı akışı veya quote likiditesi olduğu iddia edilmez.

Missing, invalid or later-observed volume produces an unavailable ratio, never
zero/imputed history. True zero-volume is separately valid with no finite ratio
to a zero denominator. Future prices/volume cannot revise entry features.
Post-entry Public OHLC is stored separately as range-width MFE/MAE and first
closed return inside, with unequal/right-censored follow-up. Those are NOT R
returns, hypothetical fills, target success, net PnL or profitability evidence.
Historical executable quote/depth/fees and original V4 sizing are not supplied.

## Result and limitations

333 source first-cross events across this unselected bounded window. 308 have
some follow-up; 252 have at least three later closed bars. Only 49 have complete
formation volume (16 Long, 33 Short), and only 9 of those have at least three
follow-up bars. Do NOT claim sufficient volume-conditioned performance sample.

Descriptive medians: formation/prior TR ~1.207, signal/formation TR ~1.421,
signal extension/range-width ~0.167, favorable-close location .875. Complete-
volume available ratios have median signal/formation volume ~1.431. These
medians do not establish compression, continuation probability or thresholds.
In particular two-sided pivot range is not automatically a compressed base.

All 522 symbols were examined, not only accepted/loss/winning candidates; no
symbol errors in this frozen snapshot. This still covers only a two-hour cache
window, not a representative long-term market sample. Bounded warm-start cannot
authenticate older price structures; repeated overlapping captures must not be
counted as independent events or as new setups. Economic acceptance remains
unimplemented and production behavior remains unchanged.

## Verification and next work

6 pure feature / 3 unselected integration tests pass locally and same 9 on
Linux. Frozen 522-symbol report is equal to Linux for every event, quality and
follow-up field. Combined prior geometry/discovery/feature suite: 27 local
methods pass (overlap, not 27 independent economic trials).

Next retain event identity and original feature seal across successive observed
snapshots, append only genuine new source bars, and extend post-entry paths
without recomputing pre-entry features. Then compare predeclared formation/
continuation hypotheses on independent prospective cohorts, with executable
cost and attainable target evidence. No gate/threshold is promoted from this
snapshot. Goal remains ACTIVE; technical measurement is not the root remedy.

Artifacts: `successor_unselected_formation_20261010T0111Z_v1.json`, immutable
source under `data_lake/cpc_successor/research/unselected_formation/2026-10-10/`.
Code runs ONLY in sync-container `/tmp/successor_geometry_chain`; live source,
settings, financial history and order authority untouched. Rollback: no runtime
adoption; retain cold artifacts for evidence.
