# Retest semantic audit: distinguish contract changes from proven defects

Status: VERIFIED methodological correction; economic entry remedy NOT complete.
This supersedes claims that failing the staged V3 phase definition, by itself,
proves native retest misclassification or an invalid trade. Old reports retained.

## Two different predicates, not one implementation failing its specification

Native ENTRY_WINDOW_V2_CONTRACT specifies current wick contact with frozen level
and directional close outside it, after an earlier closed cross. No intervening
closed failure is permitted. It does NOT require a separate closed red/green
retreat or a later close beyond the earlier impulse's favorable extreme.
Current canonical entry_window_v2.py SHA c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224,
verified equal local/TrueNAS. A declared strategy rule can be economically poor
without its implementation violating that declared rule.

Staged SetupLifecycle V3 separately requires a closed-price retreat, records the
pre-retreat favorable extreme, and requires a later close beyond that extreme.
That is a STRICTER RESEARCH DEFINITION. It was explicitly described as research
in SETUP_LIFECYCLE_V3_ROOT_REPAIR_20261010.md, not economically validated. Counts
under it remain reproducible descriptive facts; their interpretation as proven
native misclassification is withdrawn. Do not silently promote this extra peak
recross prerequisite as a correctness fix or automatically cancel native trades.

Closed 5m OHLC cannot prove the intrabar order of touch, retreat and recovery.
Single-bar level rejection may contain an intrabar V-shaped correction, or not;
the available evidence cannot decide it. Do not turn UNKNOWN into FALSE.

## Exact original and later candidate matching, no outcome-selected definition

Audit cuts each original Public prefix at the original signal close, reproduces
the original twelve-bar level and first-cross clock, checks uninterrupted outside
closes, and the original current same-bar touch/directional predicate. No future
bar, outcome, stop width, leverage or regime confidence selects the description.
Original candidate/symbol/side/outcome/net preserved; no alternative PnL simulated.

| Original 99 comparable records | N | Stop / PL / TP | Actual historical net |
|---|---:|---:|---:|
| First closed cross | 85 | 39 / 30 / 16 | -4.96912299 USDT |
| Level reclaim with prior closed retreat | 5 | 4 / 1 / 0 | -9.18939277 USDT |
| Same-bar rejection, no earlier closed retreat | 9 | 8 / 1 / 0 | -7.88163255 USDT |

One original record has a conflicting causal price and remains UNKNOWN.
Both retest descriptions satisfy native V2 predicates. Only one of five with a
closed retreat also satisfies strict V3 peak recross. Those four excluded by V3
were not shown to violate native V2. Neither were the nine same-bar rejections.

Later 15:12 first crosses (5SL/6PL/1TP),net-4.96449767;2 reclaims with preceding
closed retreat (2SL),net-2.75976226;1 same-bar rejection (1SL),net-.75375319.
One of the two closed-retreat reclaims satisfies strict V3; it too stopped.
Observed native structural-predicate disagreements: ZERO in both sources.
This audits structural predicates, not all economics, source receipts, account
ownership, contemporaneous exchange fills or current production worker recovery.

The negative retest outcome remains real within these historical records; its
cause/repair is NOT proved by giving losers a different research phase name.
Requiring strict V3 would remove an old winner too. No winning subgroup selected,
new threshold, native route change, geometry change or production promotion.

## What remains valid and what must be investigated

- Stop-independent setup identity and hourly context not reseeding a price
  event are separate source-ownership requirements. This audit does not establish
  their continuous production failure/persistence through every historical hour.
- Source volume retention defect and its verified source-only repair remain
  valid. Generic compression+volume promotion remains unsupported by the larger
  2,224-outcome price cohort. These are not equivalent to the 114 actual trades.
- Whole observed correction extrema can be tracked correctly, but using them as
  a different stop/target is another economic hypothesis, not a proven SL cure.
- Fix qualified economic setup/entry ownership and reachable payoff; compare
  actual fills and outcomes without fitting gates to this selected loss cohort.
  Preserve native winning behavior in comparisons, not by an outcome blacklist.

## Verification and artifacts

tools/audit_successor_retest_semantics.py loads ONLY pure staged owner/lifecycle,
not the planner/V4 test dependency graph.6local/same6Linux tests PASS: both sides,
same-bar native validity vs strict exclusion, earlier closed retreat without
old-peak recross, distinct strict recross, future invisibility/input immutability,
real native predicate violation counted, and price-conflict UNKNOWN.
Original99 and later15 full report JSONs equal local/Linux, including source and
strict implementation hashes. Independent source checks not historical fill
reauthentication. Initial Linux holdout invocation failed due to command-scoped
environment/test graph; no output from that failure used. Pure import removes
that irrelevant dependency and corrected holdout/test run passed.

Canonical unique reports:
successor_retest_contract_audit_20261010_v2.json
successor_retest_contract_audit_holdout_20261010_v1.json
Original audit v1 retained but superseded: it mislabeled the owner source hash
as lifecycle hash. v2 pins BOTH actual owner and lifecycle implementation hashes.

No production source/config, Collector, exchange order, financial ledger,
network settings or service changes. Documentation amendment requires backed-up
merge of only the new sections, retaining unrelated operator edits. Goal ACTIVE.
