# Frozen-level entry diagnosis — 2026-10-11

## Outcome

Moving entry to the frozen breakout level reduces conditional price-path losses,
but does not establish a positive strategy. Do not promote a limit-order switch.
The source economic cure remains OPEN; live implementation remains unchanged.

## Reproducible evidence

All 2,286 frozen native patterns retained, including all 394 structurally selected
patterns and the original 170 owner-linked decisions. Existing baseline paths
were replayed exactly. Local and NAS: 15 tests PASS, full result SHA256:
`900badc53e761925c4f77a398f33719d2d8e5d83080c2f4e5440c587db689496`.
NAS live entry-window source SHA256 remained
`c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224`.

| Population | Full count | Common resolved paths | Original price R | Level-entry price R |
| --- | ---: | ---: | ---: | ---: |
| All native patterns | 2286 | 290 | -149 | -53.564605 |
| Structural selections | 394 | 40 | -22 | -9.092065 |
| Original owner-linked subset | 170 | 22 | -16 | -8.772869 |

These are common resolved PRICE paths, not population expectancy or actual
profit. Original risk denominator, original SL and TP prices are preserved.
Actual-owner subset has 91 pre-visible contact ambiguities, 36 no contacts,
5 expired windows, 4 same-bar uncertainties, 10 contacted-but-unresolved paths,
1 expiry ordering ambiguity, 1 source uncertainty, and 22 resolved paths.
Nothing unfilled or unknown was assigned zero profit.

Across all patterns 588 had no level contact before expiry. Their original
baseline includes 228 target-first paths, 157 stop-first paths, 193 no-touch,
9 pre-visible ambiguities and 1 censored/source-unknown path. Thus cheaper entry
also forgoes favourable paths; resolved-touch performance alone is selective.

## Contract and limitations

Single predeclared price hypothesis, not a parameter search. Pending entry expiry
is context decision + 12 closed 5m bars; horizon is original signal + 120 minutes.
This is an explicit lifetime change, NOT compatible with the live 15-second TTL
without a separately qualified execution policy. OHLC contact is not a maker fill.
Queue, bid/ask, Public-Demo basis, actual quantity fills, fees and capacity were
not modelled. First-bar pre-decision contact and same-bar chronology remain unknown.
Most of the cohort cannot establish post-decision contact chronology.

## Root-cause implication and next work

Late price entry alone is not a demonstrated sufficient explanation or cure.
Current source predicates establish a crossing and stop/target geometry; they
have not established favourable continuation after costs. Do not claim that a
cheaper execution price creates missing directional advantage, nor that all
passive-entry strategies are disproven by this limited diagnostic.

Next policy work must specify a distinct, causal continuation mechanism before
evaluating outcomes, with complete no-entry/unknown populations, actual costs,
position sizing and exposure. Do not rescue this same inspected cohort with
another fitted gate or publish a measurement-only change as a working replacement.

## Operational boundary

Host: TrueNAS 192.168.100.197; cold-stage replay only. No Collector, V4, service,
configuration, source deployment, exchange request or order writes. Rollback of
this work is unnecessary for trading runtime: no executable authority changed.
Cold evidence and documentation are preserved separately from live inputs.
