# Native causal candle volume attribution

158 frozen actual cases retained; 33 measured, 125 UNKNOWN (121 incomplete
volume windows and four previously identified price-prefix conflicts/gaps).
Missing is not zero. Observation timestamps must precede the original decision.
Base-asset volume does not identify aggressor pressure, quote liquidity or spread.

Retention was already deployed on October 10. All 120 incomplete-key cases
before cutover are historical; the four later incomplete-key cases contain
pre-cutover bars. No repeat retention deployment is warranted.

Read-only NAS inspection at 1791670504494: source connected/acknowledged,
age 1755ms, 522 symbols, 12528 checkpoint receipts OK. Bounded committed tail
contained 484 live receipts, all volume OK. This is current collection evidence,
not proof of historical completeness or profitability.

Complete fresh breakout windows, signal/base-volume median ratio:

| Side | Stop | TP | Profit-lock |
|---|---|---|---|
| Long | 2.030 (7) | 3.342 (4) | 2.519 (5) |
| Short | 1.659 (7) | 0.882 (4) | 1.839 (4) |

The short TP cases have lower volume expansion than short stops. A universal
"high volume confirms a good entry" gate is not supported. Long figures are
small, selected and overlapping, not a validated cutoff. TP/PL labels are exit
categories, not guaranteed positive net PnL. Retest has only two measured cases.

Three continuous fields recorded: signal/base median, signal/base mean, and
last-three/first-three base mean. No threshold optimization, exchange requests,
hot-code/config/service edits or economic promotion.

18 local tests pass. Linux verification initially failed because the new test's
frozen fixture was absent from its temporary package directory; copying the
unchanged fixture into that directory resolves test packaging, not live logic.
Final Linux run passed the same 18 tests; full analysis payload matched.
Native entry source SHA remained c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224.

Next: refresh actual post-retention closures and retain entry-owner/source
evidence, then examine failure paths and context jointly. Do not re-run rejected
generic compression/volume or earlier-entry hypotheses as new fixes.
