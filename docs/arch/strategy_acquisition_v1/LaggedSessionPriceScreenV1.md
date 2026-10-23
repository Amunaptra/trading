# Fixed same-session price screen V1 — 2026-10-17

Freeze BEFORE reading price outcomes. Existing single-leg perpetual research,
not a correction of current live continuation decisions or exact paper replay.
Use only the two source-policy adapters in LaggedSessionSourcePrebuildV1.md;
do not rerank the source's25strategies, change cutoffs, invert side or add gates.

## Population

Every prescribed BTC08/20 and ETH05/17 UTC entry on March1–April30,2026 with
scheduled12h exit no later than May1,2026 00:00UTC. Later exits are explicit
OUTSIDE_DEVELOPMENT_WINDOW, not outcomes. This period is old directional TRAIN,
not a retired Range validation/holdout. Prior same-session history may use
February. It is a source-period extension beyond its2016–2025 data, NOT our
untouched research holdout. Do not claim independent strategy selection.

## Prices, exposure and cost

Use existing hourly Parquet for BTCUSDT/ETHUSDT only, February–April2026;
existing funding through May for boundary coverage. At most24files/16MiB,
one DuckDB thread/192MB, byte hashes before/after. No API/CDN/Collector call,
new service, global history scan or production file write.

Reversal directions require13contiguous CLOSED prior same-session hourly bars,
as defined by the adapter, with actual close clocks. Constant-long intervals
do not invent lag evidence. Hypothetical entry/exit are scheduled hourly OPENs.
Require all12heldhour bars plus exitopen; missing/duplicate/invalid keys are
UNKNOWN. No next available price, interpolation, dropped interval or zero fill.
Flat prior return produces a genuine flat/zero-exposure interval, not a missing
observation. Do not alter size/leverage, stops/targets or bind this schema to V4.

Compute fixed-quantity signed(exit-entry)/entry. Friction scenarios5/10/20bp
PER SIDE apply entry plus exit notional, with closing and reopening every12h
even if side is unchanged. This conservative standalone-leg adaptation is NOT
the source's turnover-reuse/spot wealth accounting or an executable fill model.

Funding proxy uses EVERY observed payment strictly inside entry/exit, with
trade-hour OPEN at its floor-hour as settlement Mark substitute. Exact entry/
exit timestamp payments have UNKNOWN ownership: report lower/upper including
or excluding each such payment, never assume the favorable choice. No observed
payment or absent bracketing observations before/after holding window is
UNKNOWN, not free funding. Observed/bracketed cache events do not independently
prove that no historical payment is missing. Payment price missing -> UNKNOWN.

Report each asset separately and all scheduled interval identities. Mean/median,
price/funding/friction decomposition and positive counts on observed intervals;
unknown counts always visible. No compounding, account ROI, CAGR, leverage,
actual Public/Demo PnL or significance from correlated session counts. No SL/TP,
PL, liquidation, adverse liquidity, entry delay or depth path is simulated.

Old cache market/row provenance remains unverified; result is CONDITIONAL
PREBUILD SCREEN. A positive result only warrants official-source reconciliation
and separately specified protective strategy; a negative result ends the exact
candidate without tuning. No source economic qualification from unit tests.
