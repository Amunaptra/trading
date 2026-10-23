# Initial exit path review — 2026-10-10

Question: are failed entries explained by profit-lock, and would removing it
uniformly preserve target profits? No policy change was made.

Use existing Demo MARK OHLC and exact stored-owner emitted initial SL/TP.
No new Binance calls. Fixed horizons are 15, 60, 120 minutes FROM ENTRY,
not selected from eventual profitability. Touch order is a price-path fact,
not an executable counterfactual fill or net profit. Partial entry/horizon
bars and same-bar dual touches are explicitly ambiguous; gaps fail closed.

Source hashes and all individual rows are in
successor_initial_exit_path_20261010_v2.json. v1 is superseded only for
explicit unavailable-owner labeling/atomic per-owner measurement.
95 of 100 original owners join: 49 stop, 31 profit-lock, 15 TP; five initial
protection owners are unavailable. Their outcomes are not imputed.

| Actual outcome | n | First SL by 120m | First TP by 120m | Neither by 120m |
|---|---:|---:|---:|---:|
| Stop | 49 | 40 | 0 | 9 |
| Profit lock | 31 | 6 | 8 | 17 |
| TP | 15 | 0 | 13 | 2 |

For those eight profit-lock exits, target-first touches occur definitely
after actual closure. For the six profit-lock exits which subsequently hit
the original stop first, profit-lock retained an actual positive outcome.
The remaining seventeen cannot be labeled saved or truncated using this
two-hour observation. It is wrong to equate no touch with a permanent
failure or assume all profit-lock exits would have reached TP.

Within this observation horizon, none of the 49 joined actual stop losses
had initial TP first. Forty reached the original stop first; nine did not
reach either within the first two hours. Thus altering/removing profit-lock
does not explain away this stop-loss cohort. A blanket exit-policy change
would exchange some protected wins for stop-first paths while allowing
some other trades more continuation; no net superiority is established.

Six targeted unit tests passed locally and on TrueNAS .197 Linux. Full
local/Linux reports must compare as parsed JSON because host newline
encoding differs. No runtime deployment, restart, financial-ledger edit,
order mutation, Collector modification, threshold fitting or admission gate.

Next causal question remains the entry selection: which economic structure
was actually owned at entry, and did an hourly reseed reset its apparent
freshness? Do not relabel native wick retests as invalid merely because a
different staged definition excludes them. This review excludes a blanket
profit-lock removal as a justified root remedy; it does not prove a new
entry strategy profitable.
