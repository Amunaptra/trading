# Successor: actual outcomes, original decisions and first-minute bounds

## Finding

The five closed positions sourced after the commission-reader reload lost
3.99199307 USDT after recorded commissions, before separately reconciled funding.
Their initial SL/TP records exist. Their missing first Mark observations do NOT
hide an initial profit-lock threshold contact: the entire entry-minute Demo Mark
envelope is below both existing activation paths in all five cases.

This eliminates a concrete management explanation for these five losses. It does
not prove every later management tick was observed or that the entry model has
been repaired. No runtime, threshold, tier, risk-budget or source change was made.

## Frozen cash population and deployment epochs

Use actual capture clocks, not the approximate timestamp in a filename. The
current snapshot was captured on October 14 at 17:37:37.183166 UTC, canonical
projection updated 17:37:14 UTC. It contains 440 clean closures, net -74.15375619
USDT. Original 204 remain -48.09773806; later 236 are -26.05601813. Funding is
separate and provisional. All-history 724 rows are a DIFFERENT population.

The delta from the 06:23:23 UTC snapshot has 49 closures: 31 stop, 12 profit-lock,
6 TP. Gross -14.15757280, recorded commissions 4.12074221, net -18.27831501.
Long 26 net -19.49738680; short 23 net +1.21907179. Exact owned entry, original
bracket and closing-child cash identities match all 49. Local/NAS full parsed
cash and epoch analyses match, not just their summary counts.

| Source prepared / opened epoch | Closed count | Net USDT |
| --- | ---: | ---: |
| Before fee fix 06:21:12.040 UTC | 3 | +3.43101301 |
| Fee fixed, before feed reload 16:48:02.987 UTC | 41 | -17.71733495 |
| After feed reload | 5 | -3.99199307 |

The three inherited winners are all short. Excluding them, the middle epoch's
20 shorts are -2.21194122; do not credit the closing-window short profit to new
signal decisions. Ten trades CLOSED after the reload, but only five of those
were PREPARED/OPENED after it. A source-window reservation cohort contains seven
verified fills through the frozen capture cutoff: these five closures and AVAX
long / MAGIC short without a closure in that frozen snapshot. A later ledger
read still labels those FILLED, but that is not signed exchange inventory or an
unrealized-PnL result. ZAMA was sourced after the cutoff and is not in the seven.

## Original source records, not retrospective chart interpretation

All five exact original PATTERN_EVALUATION events and their 24-bar archives were
recovered and hash/price/geometry/as-of checked. Positive locator scanned three
committed segments, 201,313,402 bytes, at low priority. Exact byte pointers are
retained for reuse; this is not a full-chain or absence proof.

| Coin | Source close UTC | Native route / local cross age | Existing two-turn measurement | 1h context direction |
| --- | --- | --- | --- | --- |
| AAVE | 16:49:59.999 | Closed 5m breakout / 0 bars | Not observed in retained prefix | Down |
| GALA | 17:04:59.999 | Closed 5m breakout / 0 bars | Not observed in retained prefix | Down |
| BOME | 17:04:59.999 | Closed 5m breakout / 0 bars | Earlier leg cross, 4 bars / 20 min | Down |
| MOVR | 17:04:59.999 | Closed 5m breakout / 0 bars | Not observed in retained prefix | Down |
| ZEC | 17:04:59.999 | Closed 5m breakout / 0 bars | Earlier leg cross, 6 bars / 30 min | Down |

All five signal bodies are favorable to long, not already-red signal candles.
BOME's existing measured leg has already advanced about 2.96% from its origin;
ZEC about 2.14%. Native risk-geometry fractions are only .3333 and .0287.
These are DIFFERENT references: first crossing of an hourly-frozen local level
does not establish first birth of an impulse. It is not proof that the SAME
physical level was crossed late or that simply buying at the earlier clock was
available/profitable. The other three have unknown pre-prefix structure, not
proved absent structure. Four losses share one source clock, not four independent
market experiments. Broader earlier samples already contain profitable opposing
regime trades; no five-loss regime veto or age cutoff was fitted.

Source close to actual fill is 6.837–10.486 seconds. The five actual entry prices
are collectively about .11268268 USDT MORE favorable than source references at
the same quantities. Substituting those source references while retaining actual
exits/quantity/fees yields -4.10467575, versus actual -3.99199307. This is an
accounting sensitivity, NOT a feasible early-entry backtest or pure slippage/
Public-Demo basis attribution. Entry-price transmission alone does not fix them.

## Initial protection and missing management observations

| Coin | Initial SL created after entry | Initial TP created after entry | First peak observation | Whole entry-minute favorable cash upper bound |
| --- | ---: | ---: | ---: | ---: |
| AAVE | 3.579 s | 3.891 s | 25.031 s | .075430734 |
| GALA | 1.356 s | 1.685 s | 47.468 s | 0 |
| BOME | 1.422 s | 1.737 s | 46.879 s | .03521596 |
| MOVR | 1.461 s | 1.753 s | 45.394 s | 0 |
| ZEC | 1.510 s | 1.837 s | 43.819 s | .06168662415 |

Initial orders are owned, reduce-only, Mark-triggered protective orders. Created
after entry is not atomic bracket placement, and these timings do not imply
zero unprotected milliseconds. They DO distinguish initial protection from
much later first peak telemetry. No missing SL/TP failure explains these five.

Existing sampled peaks for all 31 delta stops remain below 1.20 USDT and 1.20R,
but samples alone cannot exclude an unobserved hit. To resolve the first gap,
five anonymous Demo Mark 1m GETs retrieved exactly the five entry minutes. The
entire gap in each case lies within its retrieved minute. The cash upper bound
uses that minute's high for long (low for short), actual fill/quantity and actual
exchange stop risk. It is below min(1.20 USDT, 1.20R cash), even BEFORE any fee
buffer, in all five. Thus even an over-inclusive minute envelope excludes both
existing initial activations in that gap. A larger envelope would be ambiguous,
NOT evidence of a missed lock; equality is not treated as exclusion.

These are historical Demo Mark OHLC, not ticks, contract fills, latency proof,
or a complete later lifecycle path. The initial CLI attempt failed after its
built-in retries; no data was accepted from it. The NAS collector used the
existing Demo DNS adapter, no credentials, no explicit retries, five successful
GETs, no runtime/exchange writes. No Collector changes or new service.

## Root-cause implications and remaining work

Evidence now contradicts protection absence, unfavorable entry-price-only,
signal-body color and missed-first-minute-profit-lock explanations for this
five-trade cohort. The source still labels a local-level crossing as a breakout
without identifying whether it is a new impulse or a continuation in an older
leg. The existing COLD price-owner work separates these identities; it has NOT
demonstrated a profitable replacement and remains unpromoted. Widening its stop
already worsened paired price arithmetic, so it is not the proposed cure.

Next compare source follow-through for the FULL opportunity population at these
two clocks, including unexecuted and unresolved sources, using original causal
records. Reuse retained locators. Do not fit a new age, regime or body veto to
five realized losses or call an unknown/open outcome a loss. Economic entry
qualification and durable repair remain OPEN.

## Evidence and checks

- Cash: `successor_current_loss_delta_20261014T1740_v1.json`,
  `successor_day_cash_execution_20261014_v1.json` and local replay.
- Epochs: `successor_change_epochs_20261014_v1.json` and local replay.
- Unresolved cohort: `successor_active_epoch_rows_20261014_v2.json`.
- Peaks: `successor_day_owned_excursions_20261014_v1.json`.
- Sources: `successor_post_reload_sources_20261014_v1.json` (SHA256
  cbe3e03dca342b1723bfb2b1f772e413a2e04a37fa8be49e95787989aff25433).
- Mark bounds: `successor_post_reload_mark_bounds_20261014_v1.json` (SHA256
  875f68856a6ea3bd33377ee53c40a87cacd68997ac6972ac46ee8aba419b7a8d).
- Analysis: `successor_post_reload_source_analysis_20261014_local_v1.json`,
  `successor_entry_minute_bound_analysis_20261014_local_v1.json`.
- Windows: 13 tests pass across source, epoch and conservative minute-bound
  suites. Native source c9 / PL fee fix 3f14 / reader bf48 remain unchanged.

No financial/source deployment occurred in this investigation. Report/date
denotes the October 14 frozen cohort, not a fresh October 15 exchange audit.
