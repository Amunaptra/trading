# Joint source/entry/exit cash contract — 2026-10-14

## Result and scope

The same frozen 43 closures from the preceding actual-exit review were joined,
not a new or independent forward cohort. All closed BEFORE the fee fix.
No source, order, config, service, sizing, exit tier or side enablement changed.

| Accounting component | USDT |
| --- | ---: |
| Actual closing-child trigger-price gross | -6.01312800 |
| Actual fill gross minus that trigger arithmetic | -1.56055600 |
| Recorded commissions | -3.78563862 |
| Actual net, excluding funding | -11.35932262 |

Conditional trigger prices are NOT guaranteed fills. The second line is not
proved latency or slippage: exact Mark/contract trigger basis is unavailable.
Even removing that difference algebraically gives -9.79876662 after recorded
fees. Trigger recommendations, placement, trigger and execution remain distinct.

## Entry displacement does not account for the stop cohort

Sum signed actual-entry minus source-entry cash is +0.6372996524 USDT, with
adverse and favorable differences retained. Holding ACTUAL exit, quantity and
recorded fees fixed and substituting source entry gives -10.7220229676 instead
of -11.35932262. This is an accounting sensitivity, NOT executable trading:
different entry may alter protection activation, exit, commission and fill.
It is not Public-Demo basis isolation or proof of why entry prices differ.

For the 24 original stops, actual net -33.40413956 becomes -32.9328786002 in
that accounting substitution; all 24 remain negative. Their actual exits were
aggregate +0.409322 favorable versus original stop-trigger arithmetic. Combined
with the prior incomplete observed Mark peaks (all below .877R), this argues
against calling entry submission delay or overly tight profit-lock the complete
cause of these stops. It does not prove absence of unseen early favorable ticks.

## The executed contract is not uniform 2R payoff

The actual initial bracket's trigger reward/risk spans 1.72727..2.69863 because
filled entry differs from the source reference and exchange prices are rounded.
That is geometry, not realized return. No gate was added around this range.

The actual outcomes were 24 original stops, 14 profit-lock exits and 5 TP exits:
net -33.40413956, +11.79240558 and +10.25241136 respectively. The sample therefore
does not support saying the profit-lock implementation created the 24 original
stops. It also does not establish that removing management would preserve or
improve the positive exits; prior hold-to-TP evidence remains adverse.

Long 25 net -.34887157, short 18 net -11.01045105. Those are dependent realized
groups, not sufficient evidence for a permanent side ban or a new risk budget.

## Verification and remaining work

New exact-accounting analyzer validates candidate uniqueness, signed source/fill
cash displacement, entry/stop/target geometry, full closing-child quantities,
owned-order evidence and canonical net identities. Four tests pass Windows and
NAS; the Windows combined regression suite is 32 PASS. A pre-existing unit test
that characterized the OLD ignored-default bug was updated: at $2 gross and
$.08 buffer, $1.92 net does not reach the $2 tier, and $.83/$4=.2075R lock applies.
That correction changes a research test expectation, not live management code.

No new Binance request or runtime write. Both platform outputs must match in
full parsed JSON before archive publication. Source selection still lacks
qualified continuation payoff. Next work must join causal entry-source evidence
to follow-through using actual management semantics; complete historical Demo
Mark/quote paths are unavailable, so a full exact historical manager replay
cannot honestly be claimed from these peaks or PUBLIC five-minute candles.
Root repair remains OPEN; no successful replacement or economic cure claimed.
