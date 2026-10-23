# First natural post-clock-repair closure: AGT continuation failed

This is the first observed natural owner after the FINAL quote-lifetime repair,
not an outcome-selected search for a stopped symbol. It is ONE case, not a
before/after policy-effect estimate or evidence that every continuation fails.
Production authority TrueNAS197; no trading/source/policy/service modification.

## Reconstructed path

- Original signal close2026-10-17 11:19:59.999UTC, received339ms later.
- Source long: prior wallclock-hour frozen high0.077265, first closed cross
 0.077963, last-three-bar stop0.0736, original target0.086689. These exact source
 predicates reproduce; this is not a wrong-side or malformed-plan example.
- Original1h/4h context is UP/TRENDING, confidence0.9788995. Context alignment
 did not guarantee profitable follow-through in this particular example.
- Quote at claim607ms old; exchange entry timestamp888ms after quote timestamp,
 within the existing2000ms. Exchange timestamps are not a synchronized local
 POST trace or a general latency bound. Binding retains original lifetime.
- Demo BUY1266 filled0.077561 at11:20:04.853UTC, a more favorable long price
 than Public close/book references. Stop and TP were recorded verified NEW
 reduceOnly SELL quantities1266 with the same owner. No execution incident,
 external intervention, profit-lock replacement or emergency close is recorded.
- At11:24:59.999UTC Public closed0.075856, back below frozen0.077265; source
 status INVALIDATED. At11:29:59.999UTC Public closed0.074496, still INVALIDATED.
 Demo trade-price5m closes also declined0.076346 then0.074526. These are
 separate venues/prices, not interchangeable Mark or executable exit quotes.
- Owned original-stop child FILLED0.074296 at11:27:49.095UTC,464242ms after
 entry. Qty conserved1266, gross cash-4.133490, before commissions/funding.
 Actual stop fill is0.881136USDT BETTER than0.0736 trigger arithmetic, not
 adverse stop slippage in this recorded fill. Net canonical cash is not in
 this capture and is deliberately not guessed.

Existing Mark excursion evidence has20observations, sampled peak+0.06422R and
first observation22.657sec after entry. This is not complete tick-MFE; missed
ticks remain unknown. It does not support blaming an observed early PL exit:
the actual closing child is the original stop, and no PL replacement is present.

## Source meaning, and what NOT to patch

The retained24bar prefix starts0.064659 and closes0.077963, a20.5756% increase
between those exact endpoints. This prefix start is NOT a unique impulse origin;
its return is not a newly fitted overextension cutoff. The local level's first
cross cannot be described as proof that the larger move has just begun.

The new observation narrows the explanation: price did not follow through even
after a fresh quote, favorable entry comparison and recorded original protection.
Public also reversed: "only Demo is frozen" is not a sufficient description of
THIS path. This does not eliminate all venue/basis/latency effects globally.

Source INVALIDATED refers to the ENTRY WINDOW, not an owned position's exit
contract. Absence of automatic exit on that event is not, by itself, a violation
of the current fixed-stop/TP/PL contract. Do not silently add a source-invalidation
market exit: the prior all43 study found such reentries in20stops AND8PL+2TP
winners, and did not qualify that change. No new confidence/side/age/return gate,
stop widening or PL removal follows from this single stopped case.

The remaining root requirement is still to qualify an economically meaningful
continuation setup and its actual management, not relabel an hourly high cross
as fresh movement or promote a green unit test into economic success.

## Evidence / verification

Pack:data_lake/research/successor_first_post_clock_stop_20261017_v1.
owner_capture.json retains exact indexed owner+attempt and sampled Mark peaks;
original_source.json retains checksum-verified original PATTERN_EVALUATION,
24archived receipts and reusable byte pointer. followup.json retains both exact
Public follow-up events and4existing Demo collector closed candles.
Positive original locator read12,622,179bytes; follow-up locator16,767,652bytes;
Demo tail<=2MiB. No global history scan or absence/genesis proof. Record/payload
checksums and original plan identity checked before analysis; future bars used
only as outcomes, never introduced as decision-time features.

Five local tests cover cash identity, immutable inputs, tampered source, changed
quantity, manual exit and incomplete follow-up refusal. Tests verify attribution,
not a profitable replacement. All observations remain cold read-only; no API
request, Collector/runtime/config/order change. Rollback discards these artifacts.
Goal OPEN; no claim that one root defect explains all stopped trades.
