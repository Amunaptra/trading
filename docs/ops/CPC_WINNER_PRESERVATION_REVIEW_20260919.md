# CPC winner-preservation review — 2026-09-19

Status: `NO_RUNTIME_CHANGE / OBSERVE_ONLY`

This review was triggered by three consecutive natural Binance Futures Demo
long stops: `LDOUSDT`, `VANAUSDT`, and `THEUSDT`.  Its purpose is not to fit a
rule to those three losses.  A change is acceptable only if it also preserves
the already observed CPC winners.

## Evidence scope

- Current natural CPC sample: 25 ordinary completed trades after excluding the
  historical `BULLAUSDT` recovery defect.  The sample contains 15 net winners
  and 10 net losers.
- Sealed historical CPC Validation sample: 336 costed episodes.  Decision-bar
  features were reconstructed causally from official Binance USD-M closed 1h
  bars for 324 episodes; six symbols had transient HTTP retrieval failures and
  were not imputed.
- Runtime truth for the three new losses came from the immutable CPC artifacts,
  canonical V4 closed ledger, and official Binance public 1m/mark-price bars.
- No Collector, runtime policy, exchange order, protection setting, or capital
  setting was changed by this review.

## Three-stop finding

| Trade | Net USDT | Best observed MFE | Finding |
|---|---:|---:|---|
| LDOUSDT long | -1.4831 | +0.16R | continuation never developed |
| VANAUSDT long | -1.5488 | +0.83R | initially worked, then fully reversed |
| THEUSDT long | -1.3567 | +0.93R | entered after a roughly +4.6% decision hour, then reversed |

All three entry IOC orders, fills, stops, targets, and protection verification
were healthy.  Entry evidence latency was about 1.8–3.7 seconds.  This is a
selection/exposure/exit-policy question, not an execution-chain failure.

## Candidate changes rejected because they damage winners

### Universal RSI, EMA/ATR-extension, or impulse cap

Rejected.  Natural winners such as `CELOUSDT`, `BREVUSDT`, and `FHEUSDT`
entered with equal or greater decision-bar RSI/ATR extension than one or more
of the three losses.  A simple exhaustion ceiling would remove known 2R
winners and therefore does not satisfy winner preservation.

### Earlier generic profit lock

Rejected.  A 0.8R-trigger replay can improve `VANAUSDT`, `THEUSDT`, and
`GALAUSDT`, but it also cuts `XTZUSDT` and several existing profit-lock winners.
Under the conservative same-bar ordering it reduced aggregate R; even the
next-bar approximation harmed four to five winners depending on the lock
level.  This agrees with the earlier project finding that naive tighter locks
can cut runners prematurely.

### Lower same-direction position cap

Rejected.  A two-position cap would have blocked multiple natural winners.
A three-position cap would have blocked the winning `PENDLEUSDT` trade.  The
current loss cluster does not justify replacing correlation and directional
risk with a blunt count cap.

### Block the third same-side position when the existing basket is losing

Not promoted.  In the current natural sample, a `sum open R <= -1` condition
would block `THEUSDT` and preserve the observed winners.  In the 336-episode
sealed replay it blocked five entries: four losers and one real winner.  The
normalized net delta was positive but the rule fails the explicit zero-winner-
damage requirement.

### Tailored decision-bar rejection rules

Rejected as overfit.  A wide-bar/weak-close rule intended for `VANAUSDT`
removed 26 historical winners.  An explosive-bar/low-confirmation rule intended
for `THEUSDT` removed seven historical winners.  Their union removed 32
historical winners and reduced normalized net performance.

## Observation candidate, not a gate

The only tested pattern with zero winner removals was:

```text
selector_score <= 0.50
AND directional EMA20 extension >= 2.5 ATR
```

It identifies `LDOUSDT` plus one loss in the 324-feature historical sample and
no winner.  Support is only two observations, so this is insufficient for a
live rejection rule.  It may be emitted as telemetry and reviewed after more
natural outcomes; it must not silently alter candidate eligibility.

## Decision

1. Keep CPC execution, stop/TP, profit-lock, correlation, and direction-risk
   policies unchanged.
2. Do not fit a new rule to the three consecutive losses.
3. Track the weak-floor/extended observation separately from entry authority.
4. Reopen a runtime gate only when a causal replay shows improvement without
   deleting known winners and the observation has materially more support.

This is evidence that the losing cluster was investigated.  It is not proof of
future profitability and it does not change the historical
`FALSIFIED_VALIDATION` decision for the sealed CPC validation run.
