# Source-time market breadth over all111native entries — 2026-10-14

## Reuse prior hypothesis, don't fit a new regime gate

Read the Oct11entry-breadth review and Oct13seven-short-cluster review first.
They already show market-aligned losers, counter-market winners and asynchronous
source-clock receipt coverage. This applies the SAME median/directional-count
recipe to the newer full111native-entry cohort, not a renamed new predictor.
No side flip, age/RSI/breadth threshold, source promotion or live change.

Using the existing COLD SQLite index, captured43,326Public receipt observations
for83clocks (522per clock). NO raw audit rescan or Binance request. For each
candidate, remove its OWN symbol from market breadth: denominator521. Both
receipt time AND original audit-record time must precede the original source
as_of_ms. Duplicate same-price observations retain earliest visibility; conflict
is an error, never last-writer-wins. Missing market observations remain unknown.

All111 prior-bar breadth rows contain521peers known at entry. Only6of111 current
source-bar rows are complete; current visible peer count ranges6..521 because
receipts arrive asynchronously. Do not label a partial subset whole-market.
The previous closed5m bar is deliberately5minutes older, not a contemporaneous
market index or 1h/4h regime. Equal coin weights are not market-cap weights.

The NEXT closed5m bar is always labeled POSTHOC, never used in source-time
features. All111next-bar rows have521observed peers in the retained archive;
their later availability does not make them knowable at original entry.

## The short problem is not only trading against prior broad direction

| Short source arms versus PRIOR market bar | Count | Public target first | Public stop first | Censored |
| --- | ---: | ---: | ---: | ---: |
| Aligned | 20 | 1 | 17 | 2 |
| Flat median | 12 | 4 | 8 | 0 |
| Opposed | 23 | 4 | 17 | 2 |

These are the original source-close geometry's Public price contacts, NOT
actual fills, profit-lock, cost/funding-aware returns or independent trades.
All three short groups remain weak under this diagnostic. Simply requiring
prior market direction to match cannot be called a cure; it retains the
17stop-first aligned examples. This doesn't establish global invariance or
the uselessness of market context; the selected33clocks are retrospective.

POSTHOC next-bar alignment separates some behavior: short next-opposed37arms
have30stop-first/5target-first/2censored, versus next-aligned16arms with11/4/1.
Even the latter is not a qualified positive source. Waiting for that next bar
would alter entry price/geometry/available opportunities and requires its own
predeclared economic model, not a look-ahead filter at the old entry price.

## Long context association must not be confused with a causal remedy

Prior-aligned long27arms:12target/13stop/2censored. Prior-opposed18arms:
7target/9stop/2censored. Source-path differences are not a clean separation.

Actual executed long subsets differ more: prior-aligned13closures net+2.19938054,
prior-flat5net+4.32408272, prior-opposed8net-8.39599233. But these are selected
execution subsets, not randomized treatment groups; market/fee rejections and
the now-repaired signing defect excluded other source arms. Do not convert an
attractive hindsight subset into a validated rule or a capital-sizing policy.
All44actual closures remain net-12.88298012 from the preceding frozen cohort;
these are not new outcomes after the commission fix.

## Verification and next root work

Six causal/leave-one-out tests PASS Windows and NAS. Perturbing future prices
cannot change prior/current causal features; late-recorded observations cannot
be backdated; the traded coin cannot determine its own market label. Missing
coverage stays unknown; duplicate/conflict semantics tested. Full parsed output
equal across platforms, including raw input and implementation hashes.

The existing source's crossing/continuation distinction and financial invalidation
remain the economic questions. Do not retry previously negative minute-delay,
same-color, opposite-entry, or simple breadth filters to rescue this result.
Price-owner architecture V3.2 remains COLD/unqualified. Root remedy remains OPEN;
this narrows the explanation, it does not claim a profitable replacement.
