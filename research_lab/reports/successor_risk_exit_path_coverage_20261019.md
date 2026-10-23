# Risk/exit evidence coverage — 19 October 2026 local

## Result

The exact original fills/brackets/management branches can be reconciled for the
two profit-lock closes and APR. Their owner evidence cannot replay alternative
exits. Do not optimize a lock/target schedule on their sampled extrema.
This is a specific evidence limit, not a claim that all historical datasets are
absent or that no trading strategy can work. Goal remains OPEN.

Authoritative input is the already-frozen21:27:20UTC capture SHA
3a4066fb8e1f1373ab6be77945a169d4b574c9345b4d35f260916ced9b757279.
No fresh closure/history sweep was needed. Existing peak summaries were read
from that capture; three indexed symbol/time-window queries against the existing
Public Mark store returned zero rows. No archive payload scan or Binance request.
Packet: data_lake/research/successor_risk_exit_math_20261019_v1/path_inventory.json.

| Trade | Observation count | First observation after entry | Last observation before exit | Mean spacing of observation times |
|---|---:|---:|---:|---:|
| STRK short | 359 | 28.204s | 1.003s | 26.421s |
| APR long | 26 | 20.751s | 31.286s | 31.363s |
| RSR short | 34 | 21.702s | 14.859s | 25.844s |

Mean spacing is (last_seen-first_seen)/(count-1), NOT maximum gap, clock precision,
continuous coverage, complete MFE or evidence that every intermediate observation
remains on disk. update_peak_tracking persists extrema/times/count, not an ordered
price path. It observes only mirrored open positions, not an alternative path
after actual closure. The saved management event contains before/after-submit
Marks and the exact verified stop, not a continuous trigger path.

The separate research MarkStream is explicitly Public
wss://fstream.binance.com/market/stream, not Demo. Existing
research_lab/runtime/cpc_successor_mark_capture.sqlite has no retained rows for
these three actual holding windows. Archived Public data was deliberately not
scanned: even complete Public marks would not prove a Demo child fill or Demo
Mark-versus-book relationship. This does NOT establish that Public archives lack
these symbols, nor that no external price record exists.

APR's FINISHED original TP response still proves MARKET child272470995 and13ms
trigger-to-child timestamp difference; lack of tick path does not erase the
observed-1.5876USDT fill difference. It prevents a unique microstructure diagnosis
or an assumption that TP-limit would have filled at the trigger. Existing
retention remains sound accounting evidence, not an alternate-execution replay.

## What can be concluded now

1. Variable source-stop distance and approximately equal notional necessarily
   generate variable dollar stop risk; verified in current code/owners.
2. Cost-aware cash-budget sizing can bound modeled loss CONDITIONAL on supplied
   entry/exit/cost bounds, without moving source stops. This is an arithmetic
   property, not empirical positive expectancy or a market-gap guarantee.
3. Current USD-primary/hard-R-fallback mix explains the exact two small realized
   wins, but does not establish that eliminating either branch improves results.
4. The12-close net accounting is valid, but is too small and incomplete (six
   current opens plus reset UNKNOWN preserved) to select a proven optimal policy.

## Next authority boundary: independent evidence, not another guessed threshold

The existing sealed18–25October entry cohort and26October reporting remain
unchanged. No extra Binance request, production writer, timer, feed subscription,
financial code/config/order change or entry disable is authorized by this work.

To compare exit schedules empirically, two honest paths remain:

- Observe independently approved future Demo execution under a frozen alternative
  policy, retaining all entries/costs/incidents/open outcomes. This changes the
  trading policy and requires explicit approval and a separate epoch AFTER the
  current fixed study; observational policy differences are not randomization.
- First approve narrow evidence-only retention of already-received Demo quotes
  and existing Mark observations for owned candidates, with monotone receipt
  clocks, original exchange event/update IDs, symbol/environment provenance,
  bounded asynchronous writes, gaps/overload counters, file rotation/retention,
  and no synchronization of disk writes on the entry/protection hot path.
  Preserve data beyond actual closure to the independently declared alternative
  evaluation horizon; do not stop retention at a favorable observed outcome.

The second path does not itself create missing Demo Mark ticks. If no existing
feed provides trigger-resolution Mark events, label that coverage incomplete;
either separately authorize a suitable feed or use real future fills rather than
pretend exact replay. Record retained quote depth: best bid/ask does not guarantee
full-size fills. A sampled stream supports conservative partial-identification
bounds only, not exact alternate fills or guaranteed stops.

No production instrumentation was installed. Permission is needed before either
production code or a new runtime recorder is changed. Existing pending goal work
must not be represented as a running daemon/job. User cash-budget selection also
remains a separate explicit decision before risk-consistent Demo activation;
the synthetic test budget1USDT is not a recommendation.

## Verification

Cold inventory reader: tools/inventory_risk_exit_paths_20261019.py.
SQLite opened mode=ro/query_only; max2million VM ops, three indexed time windows,
10,000-row maximum each; no rows and no callback budget consumed. Owner IDs and
capture SHA checked. Existing quote/Mark/peak source SHA pins retained in packet.
No production file modified, no backup/rollback required for this cold inventory.
The pure sizing/cash/ownership suite remains12PASS; no profitability claim follows.
