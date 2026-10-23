# Native setup join: the proposed local correction rule does not replace entry

Exact native12-bar frozen range/first-cross clocks reproduced for all100 original
and15 later candidate owners. No staged pivot-range substitution. Same predeclared
local correction rule, no threshold fitting, outcome-based clock choice or stop
borrowed from a later native decision.

Original100 actual outcomes:52stop/32profitlock/16TP.
- Closed back inside original level BEFORE any local confirmation:64, including
  45stop/11profitlock/8TP. Thus the proposal separates many actual losses but
  would also remove19winners; removed historical cash cannot be counted as saved
  counterfactual PnL.
- Level-contact local confirmation:11,4stop/4profitlock/3TP;10AFTERnative signal,
  1SAME. No BEFORE signals.
- No-contact local confirmation:24,3stop/17profitlock/4TP;allAFTERnative signal.
- One original TP source-censored. Not classified as failure.

Later15 initially had13source-censored because the old holdout file had no
forward prices. Read1,423,812,850bytes of22 existing archived segment prefixes,
capturing354 contemporaneously observed Public5m receipts. No API request,
future REST backfill as early trigger, archive edits or pre-entry reestimation.
Every original holdout candidate/pattern/prebar/outcome/net/open/close unchanged.
Prefix hashes authenticate captured bytes, NOT the full historical commit chain.

Completed later15:11closedfailures(7stop/4profitlock),2levelcontact(1stop/1PL),
2nocontact(1TP/1PL). All4confirmationsAFTERnative signal;zero unavailable records,
no censoring in this later acquisition. This supports rejecting the proposed
rule as a universal replacement, not pretending independent profitability.

Timing fact in64original closedfailures:40stops failed before actual exit and
5after actual exit;9PL before/2after;all8TP before exit. Median actual exit minus
failure close692.067s stop/1629.1s PL/2766.5605s TP. These are archived Public
close timestamps versus stored actual closure clocks, not executable earlier
exit fills. A simplistic close-on-return-inside rule would also interrupt real
winners; no such exit patch is warranted by these facts.

Conclusion: price returning into the original range is common in losing entries,
but neither universally fatal nor proof the native builder violates its contract.
The currently tested local proposal has no earlier-than-native confirmations,
so it does not address the user's earlier-entry goal on these actual candidates.
Its apparently attractive retained original outcomes are not the outcomes of
the changed later entries. The 2,280-event diagnostics already showed its later
entry/correction geometry not economically supported. Do not promote it.

7local/same7Linux nativejoin tests and3local/same3Linux forwardvisibility tests
PASS. Full115 ownership rows/groups/code/source hashes parsedJSONequal; unchanged
holdout causal prefixes checked. Initial v1/v2 partial-holdout reports retained,
v3 is the authoritative expanded-forward join. Explicit archived conflict clocks
are honored rather than silently selecting one price variant.

No production source/config/Collector/orders/ledger/network/service changes.
Root economic remedy remains OPEN, GoalACTIVE. NEXT qualify the entry at the
actual first-cross clock rather than adding more waiting; any proposal must be
supported by original pre-entry data and untouched forward economics, not only
retrospective saved-loss counts. Volume missing from older entries stays missing.
