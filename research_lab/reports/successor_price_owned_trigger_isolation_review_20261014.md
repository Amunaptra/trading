# Setup ownership and financial invalidation separated — 2026-10-14

## What changed

Price-owned plannerV3.1 now selects financial invalidation by an explicit policy
component, independently of price-owner identity. The original owner-origin
research arm remains selectable. A separate component-isolation policy uses the
EXISTING current3closed5m low/high envelope, gross2R and numerical2.25R rule.
No symbol exception, optimized threshold, age veto or extra regime gate added.
No claim that the existing3-bar stop is optimal or that this is profitable.

The implementation records stop basis and causal source closes. Changing stop
policy changes proposal identity, not the price owner or original first-cross
clock. Warm history, original15second expiry, durable reference roles and
NONE execution authority remain unchanged. Live native/V4 are NOT switched.

## Diagnostic controls

All five original selected-source stops reproduced exactly as decimal prices.
Targets have the same mathematical2R geometry; original float representations
can differ at the final insignificant binary rounding digits.

| Actual original source | Actual result | Component-isolated geometry result |
| --- | --- | --- |
| NIL13:10 | Profit lock | Proposal |
| RVN13:10 | Stop | Wait: retained prior-hour reference.0625R ahead |
| MOVR13:25 | Stop | Proposal |
| STX15:10 | Profit lock | Proposal |
| MOVR15:25 | Stop | Wait: retained prior-hour reference.22105R ahead |

The NIL rejection in the prior research arm disappears without reducing2.25R:
same .07432 reference / original .00089 risk gives2.337R. This isolates the
previous stop-denominator change. It does NOT prove the new trigger is profitable.
MOVR13:25 still proposing remains an explicit counterexample to any claim the
stop series has been solved. No historical PnL is assigned to research proposals.
Frozen reference levels are known prices, not proved impenetrable resistance.

49 tests PASS Windows and NAS stage (previous47 +2 explicit-stop/identity tests).
Mirrored long/short stop arithmetic, no guessed stop basis, original clocks and
authority separation checked. Whole34-decision probes equal across platforms;
five comparison decision rows equal, with raw input-file hashes retained for
each platform rather than claiming byte equality across line endings.

## Whole source population recovered for the next analysis

`capture_successor_six_clock_price_inputs.py` reads the existing exact file
pointers from the sealed522x6 cohort.3132/3132 original symbol-close records
match their hashes, identities, original results and membership.3132 archives
are present, zero missing.33701043 bytes read; no full402MB log rescan, no
Binance request, no service/config/order/database modification.

This capture is deliberately NOT limited to entries, closed trades or winners.
The six clock choices were retrospectively selected earlier; within-clock all
symbols are included. Presence of archived source bytes is not yet proof of
usable continuous price history or complete original1h reference inventory.
New entry admission economics remain unproved. The original membership is
522, not a current-universe claim. Source snapshots/old pivots must not be
silently called full history, absence proof or an independent forward sample.

## Next required work

Verify the recovered archives and reconstruct causal per-symbol price ownership
across all six closes, keeping missing history/context/market evidence explicit.
Compare triggers separately from financial plans, rather than substitute an
origin stop, reuse old trade returns, or optimize on these five controls.
Then evaluate new opportunities with actual costs and management. No live
promotion or economic root-cause completion has been established. Goal OPEN.
