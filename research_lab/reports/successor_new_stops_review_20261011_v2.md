# Three additional natural stops — exact causal owners, distinct price bases

Frozen live canonical read model: updated 2026-10-10T23:20:29.543564Z,
full-payload DuckDB/JSONL parity true. 168 eligible native closes; 165 previously
examined IDs excluded without using outcomes. All three unseen rows retained,
all three immutable CLOSED owners match canonical candidate and plan hash.
This snapshot is authoritative for that time, not a permanent live count.

| Trade | UTC entry | UTC exit | Net USDT | Original fill risk USDT | Net / risk |
| --- | --- | --- | ---: | ---: | ---: |
| ERA short | 20:30:06.681 | 22:28:02.107 | -2.38993020 | 2.59692 | -0.920294 |
| ERA long | 22:30:06.997 | 22:55:03.049 | -0.99123570 | 0.90454 | -1.095845 |
| RLC short | 22:20:08.791 | 23:09:27.059 | -0.93864978 | 0.91080 | -1.030577 |

Total net -4.31981568 USDT. Quantity/notional-based risk varies; this is approved
variable risk, not evidence of an unauthorized fixed-risk sizing bug.

## Source versus execution

Exact entry references, first closed breakout clocks and original stop/target
were joined with causal frozen contexts and six-hour pre-entry receipts.
No missing pre-window, conflicting context, conflicting source price or missing
owner in this three-case cohort. The 948,438,028-byte frozen durable head has
307,849 verified records. Post-entry extraction uses that SAME captured head;
all three closed Public paths have complete grids and zero conflicts/missing bars.

The source-to-fill latencies are 6.682s / 6.998s / 8.792s. Adverse actual-fill
displacement from source close in original source-risk units is 0.1333R /
0.0923R / 0.0476R. These are measured Public-reference/Demo-fill differences,
not proof that latency alone caused the losses. All exit order records are
FILLED, reduceOnly MARKET, with the corresponding owned v4stop client identity.

ERA short used the 19:59:59.999 frozen base and a 20:29:59.999 closed downside
breakout. RLC short used the 21:59:59.999 base and 22:19:59.999 downside breakout.
Both had upward 1h/4h DMI context, intentionally context-only. ERA long then used
a different 21:59:59.999 base, first upside crossing 22:24:59.999 and a closed
retest reclaim at 22:29:59.999. It is a new signal 124.890 seconds after the ERA
short exit, not an unowned reversal order or the same candidate being duplicated.
Both directions lost. This illustrates whipsaw across successive frozen bases;
it does not by itself validate a trend gate, cooldown, or claim that all retests
are wrong. Prior broader trend-alignment analysis remains negative, so that
already-rejected rule is not resurrected from these two shorts.

Public first returns inside the frozen level:

- ERA short: 21:09:59.999; Public maximum favorable upper bound 0.3088R.
- ERA long: 22:54:59.999; Public favorable upper bound 0.5352R.
- RLC short: 22:34:59.999; Public favorable upper bound 1.4545R.

Closed-bar bounds can include seconds before actual fill; exit partial bars are
excluded. These are not precise intrabar fills or Demo MARK excursions.

## RLC profit-lock falsification

RLC retained initial stop 0.966 and TP 0.9408, both MARK_PRICE protection legs.
No stored replacement stop in the closed reservation owner. This alone cannot
prove that profit lock should have fired: its price basis is Demo MARK.

A single anonymous TrueNAS Demo GET retrieved 55 complete one-minute MARK bars;
48 lie wholly inside the actual RLC entry/exit interval. The lowest interior
MARK was 0.95309315 at 22:27 UTC. Actual entry 0.9572, quantity 103.5: observed
peak gross profit 0.425058975 USDT / 0.4666875R. Even the unbuffered gross figure
is below the current 1.20 USDT first cash tier and 1.20R fallback R tier.
Thus this RLC path does NOT establish a missed qualifying profit lock.
Public Last and Demo MARK differ; this is not proof that the transport basis
check failed at entry, nor a causal attribution to Demo venue defects.

The local Binance CLI request failed after its own internal retries; no data or
successful HTTP count was returned. The bounded TrueNAS fallback succeeded once,
with no retry, signed request, authenticated read, or order write. Mock calls
are separate from this single successful network request.

## Engineering scope and remaining work

Fixed the COLD cohort reader to accept both documented normalized `candidate`
and canonical `successor_candidate_id` identities, reject conflicting aliases
and retain duplicate checks. The prior mixed-baseline failure was an analysis
reader schema issue, NOT a live entry bug or economic loss cause.

Generalized only the cold MARK collector to explicitly declare one or two
unique symbols while preserving its old AERO/KAIA default. Output immutability,
bounded lifecycle, request count and rate-limit no-retry behavior remain.
19 local and same 19 Linux tests verify these readers/collectors/post paths.

No native/V4/config/service/Collector/financial rule change. Current open-position
runtime snapshot had six PROTECTED_OPEN positions and twelve protection orders,
but this is stored reconciliation evidence, not an independent exchange query.

The economic root remedy is OPEN. These cases strengthen the distinction between
source continuation failure, variable loss weighting, and Public/Demo price
basis; neither a universal early-exit patch nor a trend gate is justified.

## Immutable artifacts

- Cohort: successor_new_closures_20261011_v2.json
  SHA e4e3b897b370510c9cd3a45bb0e2aa512afc54226a2810c73f66b1059971cfe5
- Source: successor_new_entry_sources_20261011_v2.json
  SHA f83fcbdcacc3cb69a592fe9ec753617c99068bc19fac402ef87541f7bff6f946
- Post paths: successor_new_post_paths_20261011_v2.json
  SHA 2e4ab1217a348f1d61ed6a6d1f3c602f36dd19680c1c657cb58ee0020428485e
- Demo MARK: successor_rlc_demo_mark_20261011_v2.json
  SHA fe0f73392f1b30d5822b34a1f8ad5c428f3be71c81e4a90da126afd4b31cfc11

Rollback: no live financial deployment; immutable research outputs are retained.
