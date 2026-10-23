# Same-clock controls: short-only opportunity set, all recorded fills stopped

Source-time cohort is fixed independently of outcomes: all observed522 symbols,
LONG and SHORT, four original source closes11:04:59/11:09:59/11:14:59/11:19:59
UTC. It is a retrospectively chosen time window around the prior loss cluster,
NOT a randomly selected or unseen test period. No success/failure selection
within that window. Expected2088 symbol/close pairs, all2088 recovered;4176
side arms. The observed receipt set is not a reconstructed as-of global universe.

## Full source funnel

There are32 ENTRY_WINDOW_OBSERVED observations, allSHORT, and noLONG entry
observations. LONG:1346UNAVAILABLE,639WAIT_BREAKOUT,103WAIT_CONTEXT.
SHORT:1346UNAVAILABLE,55INVALIDATED,159WAIT_BREAKOUT,103WAIT_CONTEXT,
161WAIT_GEOMETRY,232WAIT_RETEST,32ENTRY_WINDOW_OBSERVED.

All1346 UNAVAILABLE reasons PER SIDE are quote_volume_below_floor, not a recorded
feed outage. This report verifies the original reason, not a fresh independent
reconstruction of24h volume. WAIT_CONTEXT103 indicates closed1h context not
ready. No liquidity threshold reduced to manufacture more candidates.

## Current journal/ownership/cash evidence (15:24:11UTC capture)

All4176 possible candidate identities queried by indexed primary-key lookups
in read-only SQLite transactions; no historical journal completeness guarantee.
25matched attempt records,7owner records,7eligible exact cash closures. All
seven recorded fills are CLOSED/stop, net-8.34153012. There are zero recorded
owners without an eligible closure in this particular snapshot. Thus the earlier
stop-only selection did NOT hide a recorded winner among this same-clock cohort.
This is not proof of a universally losing engine or that a missing historical
owner never existed. Never infer why seven other native observations have no
matched attempt record. Current canonical full-payload parity passes.

Among25 attempts:7PROTECTED_OPEN (now closed);2account/symbol/capacity blocks
(no subreason),1Demo-cost-policy block,2symbol-config-read failures,
7initial-read deadline exhaustion,1initial-read failure/invalid,
1lost original breakout,4existing spread-cap rejections. Ten reading/config/
deadline failures are an operational reliability issue separate from whether
the seven submitted SHORT hypotheses were profitable. Fixing those read failures
alone is NOT shown to cure loss; unfilled alternatives' profitability is unknown.

Every recorded owner matches original source candidate/clock/policy/membership
and fixed stop/target/breakout geometry; entry/cash/initial bracket/protective
child exit/flatness checks reused. The same seven-stop market-bounce evidence
remains valid, but its future518/522UP bar cannot be an entry-time filter.

## Verification, boundary and next action

36combined tests pass on each host. Full local replay of this frozen capture
matches the entire NAS result (byte-exact) if listed in the sealed pack proof.
Capture reuses five335.53MB checksum-pinned spans, not a whole-history reindex;
selected source records checked, no full-chain/genesis claim. No requests or
live/native/V4/Collector/config/service/order changes. Rollback discard cold
pack or restore two ops documents from timestamped backup; never erase cash.

Original source-loss cure remainsOPEN. Evidence now separates short-only
economic exposure to a common rebound from10operational read failures.
Next inspect those actual read-failure stages/latency evidence and the source's
common-market versus asset-specific hypothesis. Do not lower liquidity/spread
caps, relax original deadlines, or add a hindsight BTC/age rejection rule.
