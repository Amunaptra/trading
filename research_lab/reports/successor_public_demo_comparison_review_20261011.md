# Public Last versus Demo Mark: equal-clock return attribution

V2 supersedes preliminary V1 (older post-bar extraction). V2 uses the frozen
phase windows' full post bars, rejects conflicting signal prices and excludes
conflicting post clocks. Neither old extraction has newly verified chain proof.

100 original actual trades retained; 97 have matched full 5m closes, three
stop cases have none. 1228 matching closes: stop715, profit-lock333, TP180.
Each market's return starts at its OWN signal close; the shared denominator is
the original Public signal-stop price distance. This cancels initial price
level basis rather than mistaking it for movement divergence. Not quote basis.

Median per-trade absolute return difference: stop0.06667R, PL0.06040R,
TP0.07758R. Opposite directional signs: stop56/715, PL8/333, TP3/180.
Many closes belong to the same trade: not independent observations. Separate
per-trade and pooled-close medians prevent silently equating these populations.
Largest observed single-close difference in preliminary V1 was FIL0.84056R:
small typical difference does not establish a harmless worst-case bound.

This does not support blaming the whole losing series on a directionally dead
Demo market. It also does NOT prove Public/Demo equivalence: Last vs Mark,
wick paths, trigger timing, liquidity and fills are different. No Public
counterfactual PnL is estimated. Closing partial candle excluded; first included
bar can contain pre-fill seconds. No new exchange request, no financial edit.

Direct current source review: entry_window_v2 builds a max-high/min-low from
the 12 bars ending at the hourly decision, then admits a first closed 5m cross
subject to extension, legacy-barrier room and market-execution evidence.
It does not require a confirmed continuation parent/child or establish economic
edge. That matches its entry contract; descriptive geometry success cannot be
reported as profitable continuation qualification. Existing cold hierarchy and
phase tests do not justify simply replacing this with a pivot gate either.

10local/same10Linux tests pass; complete analysis payload recomputed identical.
V1 preserved, V2 immutable. Root economic remedy still OPEN. Next source work
must discriminate continuation/reversal/failed-breakout hypotheses BEFORE
entry with retained counterexamples, not add an outcome-fitted direction gate.
