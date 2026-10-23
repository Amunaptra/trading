# Signal-to-fill Public path diagnostic V1 — 17 October 2026

Research only. No runtime, order, admission or risk authority. This is NOT a
new strategy test, profitability test or a proposed intrabar invalidation rule.

Frozen whole population: all14 rows in successor_fresh14_source_review_20261017_v1.json,
SHA256 bf1b1a7bd690fbf473caf3459ab820a26afe54d525cdfe67835a74cce47979c6.
Their outcomes and source facts have already been inspected: exploratory only.

Question: does the provider's Public Last-trade stream contain a trade on or
inside the original frozen level in (signal close, recorded Demo fill time]?
For long inside means price<=level; short price>=level. Preserve both any such
observation and whether the last returned trade is inside; a recovery does not
erase an earlier observation. This is not a closed5m invalidation rule.

Exactly one bounded unsigned Binance CLI aggTrades invocation per candidate,
14 maximum; startTime=signal_close_ms+1, endTime=entry_fill_ms, limit1000.
Window <=15000ms. One worker,1.5s between invocations,25s subprocess bound,
2MiB response bound. No outer retry/pagination, credentials, service/feed change.
CLI internal HTTP attempts may exceed invocation count and are not claimed known.
Transport/rate-limit failure halts acquisition; resume only after process audit.

Validate timestamp range, positive finite price/quantity, strictly increasing
aggregate IDs and nondecreasing timestamps. Empty is UNKNOWN, limit saturation
UNKNOWN. No nearest-tick substitution, interpolation or zero-fill.

For nonempty nonsaturated responses report count, first/last provider timestamp,
first inside-level observation, latest observed side and tail gap to Demo fill.
No observed inside-level trade means NOT_OBSERVED_IN_RETURNED_TRADES, not proof
that no Public quote, Mark price or other trade crossed at an unobserved time.

Public Last and book/Mark are different measurements. Public and Demo timestamps
are different clocks; historical synchronization is not proved. Results describe
recorded-time overlap only, not a causal latency effect, executable Public fills,
or proof a stop would have been avoided. Preserve unknowns and all outcomes.
Do not select a new cutoff, filter or side from this diagnostic.

## Transport amendment, before fallback result inspection

The CLI run terminated STOPPED_UNAVAILABLE on first NXPC request (25s timeout),
with no trade response and no remaining CLI collection running. Preserve this
failure checkpoint. An existing Binance market-data connector is an alternative
anonymous Public transport, not a price-source substitution. Probe the identical
NXPC window once. Only if it returns a valid response may the remaining13 exact
windows be read serially through that connector. No pagination or retry on a
failed connector invocation. At most1 failed CLI invocation plus14 connector
invocations; provider internal HTTP attempts remain unknown. All original query
bounds, quality rules and inference limits remain unchanged. Retain complete
connector envelopes separately; transport fallback does not repair the CLI.
