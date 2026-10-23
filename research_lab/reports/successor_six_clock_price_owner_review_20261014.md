# Whole price-owner replay — 2026-10-14

## Evidence and scope

All522 symbols at the six frozen original closes:3132 symbol-close pairs,
6264 long/short arms. Price-input source SHA:
`2140e09bd0671b0be877eebd21afd95481be2970ba6d848ac6a0b99a5498601c`.
Every original archive decoded with bounded read, declared length/hash checked,
24 receipt prices matched to their original source bars, closed/receipt/as-of
clocks checked.48,546 overlapping prices compared exactly as decimals: no
conflicts.26,622 unique price bars consumed,11,484 inter-snapshot bars recovered;
no intra-prefix or inter-snapshot gaps found. Context refresh did not recreate
price state; restart state equal after every sampled update.

Only the current original receipt at each sampled close is projected forward
in the historical replay. Intermediate archived bars update ownership without
being published as freshly timed opportunities. Unknown price history before
the first retained prefix remains explicitly unknown. These six clock choices
are retrospective, not a prospective independently selected market sample.

## Research runner defects found and repaired before interpreting results

V1 incorrectly required native `decision_time` even when old evaluation was
WAIT_CONTEXT. It then poisoned later prices for the same symbol as if missing
context meant corrupted price. V2 uses a closed-hour CARRIER TIMESTAMP for the
price owner while preserving original-hour-context availability separately.
No missing regime/confidence/context inventory is fabricated.108 original
symbol-close pairs lack hour context. Valid5m prices still advance ownership.

Financial geometry was checked before establishing a price trigger. A flat or
adverse3-bar envelope could therefore be reported as undefined data even with
no trigger. The COLD planner now checks trigger presence first; a triggered
nonpositive stop distance is a geometry wait, not a missing-data claim. Positive
stop distance is an existing necessary condition, not a new selection cutoff.
V1 outputs retained but NOT treated as validated source statistics or live defects.

## V2 results BEFORE full original context/reference join

| State | Long arms | Short arms |
| --- | ---: | ---: |
| No active price structure | 1136 | 2241 |
| Wait price trigger | 1311 | 692 |
| Wait known geometry | 645 | 197 |
| Geometry proposal, not market admitted | 40 | 2 |

Zero source-integrity failures.42 geometry proposals:15 coincide with original
ENTRY_WINDOW_OBSERVED,27 with old WAIT_BREAKOUT. This shows source-trigger
differences, NOT27 extra fillable/profitable trades. Full original context pivot
inventory, book/fees and market admission are NOT joined here. Directional
counts in a six-clock sample do not establish either side's long-run expectancy.

## Full twelve-trade control join reveals remaining failures

Original sources matched by symbol/side/source close; no historical PnL assigned
to a new proposal. Winning NIL,USELESS,STX propose; winning ADA and SOL have
WAIT_ACTIVE_PRICE_STRUCTURE. Of seven old stops, DODOX waits active structure,
BLUR waits geometry, RVN/SAND/LSK/two MOVR still propose in THIS incomplete join.

Important difference from the five-trace diagnostic: RVN and second MOVR no
longer retain the relevant prior12h/14h frozen reference in the six sampled
price snapshots alone. Thus a proposal in this replay cannot refute or confirm
the previous old-boundary diagnostic. This is a documented history/reference
coverage limitation, not proof the candidate became good. Also, requiring a
two-turn active owner excludes successful ADA/SOL; do not hide that counterexample
or blindly add symbol exceptions. Current policy is NOT a qualified replacement.

## Original reference capture for the next join

The feed already writes CONTEXT_FROZEN records with compressed full barrier
inventories. A pinned cold scan indexed1548 original13h/14h/15h context records,
zero duplicate variants,18 missing pairs in those three hours. Not a genesis or
global absence proof. All event pointers/hashes retained, never a hot log input.

Initial context-capture scope omitted preceding12h references; a follow-up
capture retains ALL visible context/reference pointers in the pinned spans,
including the preceding hour, so later reads can use the index instead of
repeating whole scans. These contexts and prior reference rows are recovered
but NOT yet joined to the V2 price replay. Do not call that join completed.

## Verification and operating boundary

55 tests PASS on Windows and NAS stage:49 previous planner/store/owner/contract/
comparison tests plus6 replay archive/clock/source/population checks. Whole V2
replay JSON parsed objects equal across hosts. Offline/temp SQLite only, NAS
analysis runs with lower CPU priority. No Binance calls, financial writes,
live source/V4/config/Collector/service changes.

Next join the original full context inventories and prior actually-used frozen
references at their causal visibility clocks. Then audit the active-owner
dependency against ALL original winners/losers and new opportunities, not just
the attractive five controls. Economic root cause and live remedy remain OPEN.
