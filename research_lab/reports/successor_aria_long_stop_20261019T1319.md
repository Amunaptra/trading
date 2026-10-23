# New owned stop review — capture 2026-10-19 13:19:35 UTC

Boundary: previous verified capture12:09, SHA677b2e585775139b7e0779fca3f211af634245b58096d49790215ed597db4605.
Only ONE new CLOSED owner payload read; previous81closed retained by reference.
New capture `/tmp/successor_post_clock_epoch_20261017/heartbeat_20261019T1319_v1.json`,
SHA7a4ff509d91f3586ef30ad0c91f5817d96b261d67916ac951ace88b1a88f1827.
Local immutable capture/review in data_lake/research/successor_risk_exit_math_20261019_v1/.

## ARIAUSDT long — natural original stop, not demonstrated execution defect

Candidate e7a812fb1ee5f3cf5e910073f92114205d9c08b2ac6796535c9cf8fc8f88da67.
Original source plan ee2283e6bd801b7d411910acc48b243009211725f8b1851129e517580e92af21:
closed5m structure at12:04:59.999UTC, public entry reference.04574503208951508,
frozen breakout.04489, stop.04408 and target.04897; plan prepared12:05:03.042UTC.
Source-plan identity, binding, verified fill intent and canonical record agree.

- Entry370973261: BUY2166 at.04572, full fill12:05:08.764UTC, notional99.02952.
  Frozen quote timestamp12:05:07.836, deadline12:05:09.836; fill age928ms,
  1072ms before quote expiry. Candle-close to fill8765ms. Price not worse than
  original long public reference. Quote admission is not proof of strategy edge.
- Original STOP_MARKET1000000246658824, clientv4stop_ARIAUSDT_ee2283e6bd80,
  trigger.04408, created12:05:10.144UTC; original TAKE_PROFIT_MARKET1000000246658828,
  clientv4tp1_ARIAUSDT_ee2283e6bd80, target.04897, created12:05:10.443UTC.
  Both reduceOnly/MARK_PRICE, quantity2166. No replacement/profit-lock stop
  appears in retained ownership history for this close.
- Original stop triggered12:40:23.069UTC -> exact owned child370989757,
  SELL2166 MARKET full fill.04412 at the same exchange millisecond. Original
  TP later CANCELED. Authenticated closure evidence conserves2166 exited/0left,
  no pending child; canonical evaluation remains NATURAL_PROTECTED/eligible.
- Stop-reference gross-3.55224, actual exit gross-3.46560 (difference+0.08664,
  favorable), commission.09729672, net **-3.56289672USDT** excluding funding.
  Funding reconciled0 as-of, not final-settlement proof.
- Sampled Mark peak+0.250195R/+0.88875312USDT at12:11:38.129997UTC,
  95samples. Not full tick MFE; no claim that price never moved in favor.

Interpretation: this retained chain does not demonstrate a missed stop, late
protection, expired-price entry or adverse stop slippage. It does NOT establish
why this source setup lacked economic advantage, nor prove the strategy healthy.
No rule/economic threshold change justified by this single losing observation.

## Operational state and retained unknowns

Actual consumer PID1375297 verified in manager /proc, unchanged epoch1792386988798,
ACTIVE_DEMO/ordersON/status1790ms. Canonical parity958/958 all checks true.
82closed/1filled/8expired-unsent/1zero-fill/1account-resetUNKNOWN preserved,
including all winners and excluded incidents. BOME remains FILLED in owner ledger.
Recorder queue0/errorNULL/active_gapNULL; one additional known SQLite-busy event
12:47:57.907–12:48:02.118UTC recovered (4writer errors total). It occurred after
this stop; record coverage remains incomplete. Existing recorder-only proposal
is still not installed; no new writer identity or economic cause is inferred.

No Binance requests, production code/config/order changes, restarts, entry pauses,
daemon/timer, historical re-scan or threshold optimization. TP candidate remains
isolated/not live. Sealed period18–25OctUTC/report26OctUTC unchanged; goalunfinished.
