# Lagged funding scheduled-price prebuild screen V1 — 2026-10-17

Freeze before inspecting any selected price return. Retain all1406 original
provisional capacity-selected candidates and all rate-persistence UNKNOWNs.
This is a CONDITIONAL OLD-CACHE EXPLORATORY SCREEN, not official-data validation,
executable strategy, Public/Demo replication or a profitable source claim.

Read ONLY existing5m Parquet files required by original entry/exit/payment
clocks. No new API/download, full historical JSONL scan, Collector/hot write.
One DuckDB thread/192MB; total selected file bytes<=512MiB and<=2000files.
Pin each file's contents before/after. No selected price, rate or candidate
replacement. Duplicate/missing/invalid required price keys remain UNKNOWN.

Hypothetical fills: entry and exit at their scheduled5m OPEN, not previous
close, minute extrema, next available price or actual exchange fill. Both clocks
are prescribed by the original forecast, not actual next payment. No new stop,
target or PL model. Hence a negative result is a reason not to build this exact
unprotected variant, not proof that every protected policy fails. A positive
result only permits considering provenance/financial-risk qualification.

Funding-only price proxy: for each ONE_OBSERVED_TARGET payment, take the
5m candle OPEN at floor(actual observed payment timestamp/300000)*300000.
Use this trade-price proxy divided by entry OPEN to express rate cash per
initial notional. It is NOT settlement Mark cash; do not label it exact income.
Boundary/missing/multiple payment cases remain UNKNOWN, not zero settlement.

Fixed quantity returns per ENTRY NOTIONAL, not account/margin ROI:
price = sign*(exit_open-entry_open)/entry_open (long sign+1, short sign-1).
funding proxy = -sign*actual_rate*payment_open/entry_open.
friction = per_side_bps/10000*(1+exit_open/entry_open).
Report base5bp/side and frozen10/20bp-side stress on IDENTICAL eligible rows.
No maker fills, leverage, account capital, funding accrual outside window,
liquidity guarantee or initial-notional exit-fee shortcut.

Expose complete/missing counts, totals, median and mean per observed proposal,
concentration by symbol and entry day; capacity remains provisional, returns
must not be compounded as an account track record. Unknown candidates are not
dropped/renormalized into a claim for the full1406. March/April remain an
already-used development period, not independent/unseen validation. No change
to retired hypothesis criteria or access to locked holdouts is permitted.
