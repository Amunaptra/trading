# Original22retests: causal phase and stop-anchor ownership, not a new strategy

All170source files retain original hashes; take ALL22native retest actuals,
including every winner. Native label correctness is not relitigated: this packet
describes what information that correct label actually contains.

Use only original causal_pre_bars whose received_at_ms<=original pattern.as_of_ms.
Every5mclose from first_breakout_close_time to signal_close_time and original
last3stop candles must exist and be conflict-free. Keep explicit UNKNOWN; never
fill original gaps from later REST data. Reconcile original stop with min/max of
the original3bar window; preserve whole candle owners of tied extrema.

Describe: minutes since first cross; number of complete candles; separate adverse
close steps BEFORE signal candle; which stop-anchor candle predates/equals/follows
first cross; original risk/reference and regime context as recorded. No ATR/RSI/
momentum threshold or minimum pullback amount is fitted. An absence of separate
closed-bar pullback does NOT disprove an intrabar wick retest; OHLC cannot recover
intrabar ordering. No 'fake label' claim or automatic reject follows from this.

Report all22cash outcomes alongside causal observations. These tiny conditional
groups are diagnostic, not strategy expectancy or proof of a new entry rule.
No source/stop/target/risk/V4/Collector/HTTP mutations. Economic cure OPEN.
