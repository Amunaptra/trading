# Actual closures: protection works, narrow margin, common short reversal

Capture 2026-10-13 13:29:12 UTC, compared with 00:16:16 UTC. Canonical
JSON/DuckDB parity passes. All prior cash members and native c9 code unchanged.
No exchange requests, Collector/config/service/order changes.

## Actual current-minus-prior, not a hypothetical strategy test

56 new eligible natural closures: 27 initial stops,19 profit-lock,10 TP1.
Gross +5.33226110 USDT, commission4.62937403, net+0.70288707. All56 funding
records reconciled as-of (NOT final settlement): funding-0.18847135; combined
as-of+0.51441572. Long32net-0.43524359; short24net+1.13813066 before funding.
Do not say this latest cohort is all losing or that short is universally broken.
Do not mix it with legacy/dirty history: clean337net-40.98480428 consists of
the original204net-48.09773806 and subsequent133net+7.11293378 (canonical net,
not refreshed whole-cohort final funding). Historical loss remains real.

## Recorded financial chain

ALL56 original signal hashes, binding identities, entry quantities/cash,
original stop/TP client IDs and protective child exits match. Original bracket
creation precedes closure; every captured exit is FILLED/reduceOnly/opposite
side, quantity reconciles to flat. Signed entry/exit quote cash EXACTLY matches
canonical gross for all56, without tolerance. These are recorded historical
exchange facts, not a fresh open-position exchange-protection check.

Price quantization is distinct from execution deviation. Actual exchange stop
can be inward of the binding price: e.g. WUSDT bound0.019501 versus exchange
0.01951. Preserve both, do not call them equal or classify rounding as missing
protection. No rounding increases initial risk in this cohort. Targets can also
differ from the source's floating representation; original IDs, not approximate
price matching, prove ownership. No epsilon substituted for financial identity.

For27 stops: bound-price initial risk33.7492745, actual exchange-trigger risk
33.3776909; actual gross-33.19124050, stop commissions2.36107598. In aggregate
stop execution is0.1864504 MORE favourable than an exact-trigger close, not an
aggregate slippage loss. Long stops are0.6565276 worse, short stops0.842978
better. Individual adverse exceptions exist, but catastrophic missing protection
or aggregate stop slippage does not explain this latest cohort. Exact Demo MARK
trigger paths/latencies are NOT inferred from child MARKET fills or Public bars.

The small realised margin is clear: commission consumes about86.8% of the
positive gross cohort result, leaving little buffer. This does not establish a
profitable source or explain every original stop. No fee-dependent gate added.

## Seven simultaneous SHORT losses: bounded original-source evidence

JASMY/STX/ONE/ZEC/STRK/USELESS/NIL close11:22:20-11:23:42 UTC, net-8.34153012.
Seven original source records recovered and checked against exact signal
identity/versions/geometry, compressed original inputs and pre-fill clocks.
Five are first closed-hour-range breakouts (zero age within that native hour),
two are ten-minute retest-reclaims. Six last5m aggressor observations align
with SHORT, ONE's does not. Thus neither blanket old-native-cross lateness nor
blanket opposed last-bar flow explains allseven. A first hourly cross still is
not proof of a genuinely new economic price impulse.

Existing receipts: stable observed522 symbols across9 closed5m clocks (4698
receipts); this is not an independently reconstructed historical universe.
At11:19:59,498 fell/20 rose/4 unchanged, median-40.42bp. The following bar
closes11:24:59 with518 rising/4 falling, median+131.12bp, BTC+59.01bp. This
large common rebound overlaps allseven private stops. It supports a common
market-move explanation for the loss cluster, NOT seven independent failures.

CRITICAL: the rebound bar completes AFTER allseven exits. It cannot be used as
entry-time information or an oracle. Original source-asof visible current-close
receipt counts range3..291; some have no current-close BTC receipt. Full522
retrospective breadth is not what each entry could already know. Public bars
are NOT Demo MARK ticks and do not prove exact trigger cause or foreseeability.
This posthoc stop-only cluster cannot qualify a BTC/flow/age rejection rule.

## Evidence scope, next action and rollback

29 tests pass on Windows/NAS. Full56 parsed outputs equal (raw bytes differ
only by Windows newline convention); cluster output byte-exact across hosts.
335,527,104 cold bytes read in5 scoped segments, NOT a whole-history reindex.
Locator uses endpoint timestamps plus neighbours; monotonicity NOT proved.
Allseven POSITIVE selected records have checksum/content identity verified;
no absence inferred, no fresh full chain/genesis claim. Seven direct pointer
reads then recover entire original events in85,464 bytes, no second rescan.

No native/V4/Collector/config/service/order changes. Current protection evidence
does not justify replacing MARKET stops with potentially unfilled limit exits.
No age/BTC/gross-mean gate added. Root correction remains OPEN. Next examine
outcome-independent same-source-clock opportunity/position controls (including
unclosed/unknown), and distinguish shared-market versus asset-specific movement
using only information actually available before entry. Do not tune on this
selected cluster or promote a predictor from its future rebound.

Cold packet plus timestamped ops-document backup; rollback discard research
artifacts or restore only the two ops documents. Do not restore/delete cash rows.
