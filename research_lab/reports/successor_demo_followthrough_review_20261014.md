# Demo post-entry follow-through, all43 frozen closures — 2026-10-14

## Evidence and price-domain boundaries

Read only existing Collector 5m.jsonl tails for28symbols:54,995,165bytes total,
984closed rows, all tagged `demo_rest_poll`. No request to Binance, Collector
configuration/code/write, new telemetry service or live order-policy change.
Source plans used PUBLIC closed5m receipts; the captured future candles are
DEMO TRADE prices, not Mark prices. Do not mix these into a purported exact
public thesis replay or a Demo protective-trigger backtest. No Public-Demo
basis effect was isolated, nor was source-to-fill displacement redefined.

Original43 event identities come from the preceding source pack. All43closures
remain included, including unknown data.39have all expected5m candle clocks;
fourhave gaps. There is no interpolation or silent exclusion. Three first-next
closes are missing; one stop closes before the first subsequent5m close. A
candle's full high/low is not credited as owned MFE: entry can fall after its
open, and the final candle can finish after actual flatness. Only close timestamps
inside ownership are used for close-path facts. Seven tests enforce this.

## Observed failure/recovery after entry

| First next5m close relative to original frozen reference | Count | Stop | PL / TP | Actual net USDT |
| --- | ---: | ---: | ---: | ---: |
| Back inside | 16 | 11 | 4 / 1 | -11.72846491 |
| Still beyond | 23 | 9 | 10 / 4 | +4.53453758 |
| Missing close | 3 | 3 | 0 / 0 | -2.82184959 |
| Actual flatness precedes next close | 1 | 1 | 0 / 0 | -1.34354570 |

These are POST-ENTRY states, never features knowable at the original entry.
The firstclose separation is not a deployable gate using the original entry
price. Waiting for it changes the entry, stop/target geometry, costs and universe
of available opportunities; economic qualification would have to reflect that.

Across the whole owned interval20of24stops have an observed closed return inside
the frozen reference. BUT8profit-lock winners and2TP winners also return inside.
All30 first observed returns were received by the Collector before actual
flatness. Missing candles can hide earlier returns; "first observed" is deliberate.
Two initial Demo closes are not beyond the PUBLIC frozen reference, both eventual
winners, not stops. That fact is not support for a new venue-basis veto.

## Do not turn reentry into an untested exit patch

Price-only sensitivity: compare the first observed return's Demo close quote
with the actual closing fill gross, at actual entry/quantity. It is NOT an
executable fill, a simulated net result, or a funding/fee replacement. Collector
receipt occurs after candle close, and no bid/ask/depth/Mark-tick path is present.
After-flat observations receive no hypothetical exit credit.

| Existing outcome | Quotes available before actual flat | Quote-gross minus actual gross USDT |
| --- | ---: | ---: |
| Original stop | 20 | +14.11088200 |
| Profit-lock | 8 | -9.48306000 |
| TP | 2 | -3.26574000 |
| Combined | 30 | +1.36208200 |

Looking ONLY at stops would make this exit look compelling, but nearly all the
apparent savings disappear when the known winners are included. Actual net of
the frozen43was-11.35932262; this sensitivity is NOT evidence of a profitable
replacement. No automatic flatten-on-reentry rule was installed.

The source's `closed_back_inside_frozen_base` currently invalidates an ENTRY
window. It is not an explicit open-position exit rule in the signal contract.
Treating that as a missing executable exit and wiring it straight into V4 would
be a strategy change, not simply repairing an already-specified protection.
Also, that source condition uses Public closes, not these Demo trade candles.

## Verification and next root step

Seven new tests PASS Windows and NAS; Windows combined source/cash suite15PASS.
Checks cover full population/unknowns, immutable input, duplicate-price conflict,
environment/grid mismatches, future-close leakage, early closure and after-flat
receipts. Full parsed output equality must precede publication. V1/V2 research
outputs retained; V3 renames incomplete-path facts explicitly and adds only the
bounded quote sensitivity, without fitting a new parameter.

Remaining work: source-lineage continuation/failed-break identification with
public future receipts and the full candidate/censored denominator, plus actual
management economics. Already rejected early-only/body-only/entry-price-only
explanations and this naive reentry-exit alternative must not be recycled as
fixes. Full root remedy remains OPEN. No live change in this phase.
