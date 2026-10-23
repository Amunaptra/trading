# Two-turn price-owned origin diagnostic contract

Written before evaluating this new convention's unselected payoff.
Not a promoted strategy, uniquely true impulse or mandatory entry requirement.

- Clock: closed 5m OHLC, with two-left/two-right strict confirmed turns. Equal
  extrema are not turns; a dual high/low pivot has unknown order and cannot birth
  a leg on that bar. Confirmation does not retroactively authorize an entry.
- Long: confirmed high followed by confirmed low, then a new closed cross above
  that high. Short: mirror. One pair is sufficient; four-turn waiting is not required.
- Freeze origin and boundary/first-cross identity; later hours, stops, targets,
  contexts and outcomes cannot reset it. An origin-close failure remains failed;
  replacement requires two new turn pivots after the failed clock. This convention
  deliberately describes origin survival, not every possible tradable pullback.
- No pre-prefix history is inferred. This bounded replay does not prove globally
  first-ever impulses or continuous production receipt ordering.
- Actual closures: retain all old100/later15/new43, all sides/outcomes and explicit
  conflicts/gaps. No selection on losses; no missing origin becomes zero age.
- Unselected diagnostic: all 522 archived symbols / every observable birth. Use
  last-three-closed-bars stop (including birth bar), fixed 2R target and 120-minute
  follow-up. Do not transplant original hourly barriers from later native signals.
- Report targets/stops/no-touch/censor/gap/dual/first-partial-bar ambiguity separately.
  No-touch is not a win, censored paths are not losses, a price touch is not a fill.
  The reused follower's 10bp two-way stress is an assumption, not observed fees.
- Resolved-only R is conditional and not complete expectancy. No overlapping
  portfolio, partial profit-lock, mark/contract basis, book or slippage simulation.
- No threshold search, exchange requests, execution/config/service/Collector writes.
  Keep the live native/V4 path untouched. Economic cure requires further evidence.
