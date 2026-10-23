# Exact latest six context recovery, including four winning controls

Fixed canonical snapshot14049457...988c and previous206 snapshot99f42039...31d9f.
Allsix newly closed identities remain; not just S/APT stops. Preserve source
evidence ID, plan hash, original clocks, causal receipts, context variants,
conflicts and missing windows. Current outcomes cannot define a new entry gate.

Reuse full-chain proof in pinned compact OHLC cachedd13f591...842a. Rehash only
selected prior-day prefix bytes needed for these cases; decode matching symbols.
Verify EVERY appended record/hash/previous-link through a new atomically captured
durable head, including nonselected symbols and midnight rollover. Global row
count must continue; current-day bytes must reset. Max2 rollover days/5GiB total,
same64segments/day and1MiB row bounds. Ignore only suffix beyond current committed
head, not arbitrary previous-day bytes. Gaps/torn rows/checksum/count failure abort;
never silently truncate the old day. Existing same-day behavior remains tested.

Only canonical derived artifacts and committed local journal. No exchange request,
Collector/subscription/runtime/service/config/order write. Stage-only research
reader extension; old immutable packets unchanged. Actual scanner hash recorded
separately from legacy extractor's nominal reader metadata. Receipt cutoff at
original source decision, never latest history/backfill from after entry.

This recovers the precise input definitions for comparison; no profitable source
replacement or causal-loss proof is implied. Economic root cure remains OPEN.
