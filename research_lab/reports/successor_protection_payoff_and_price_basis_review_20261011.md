# Protection payoff versus trigger price basis — paired attribution

No live financial change. No new market request. This phase uses the original
100-trade immutable Demo MARK collection, published original-protection V2 paths,
and exact stored-owner geometry. Five missing protection owners remain UNKNOWN.
Selection retains all trades, not only successful exits or favorable future paths.

## Profit lock is not demonstrated to be the loss cause

The fixed 120-minute FROM ENTRY original-protection path resolves for 67 cases;
28 have no touch and five lack original protection owner evidence. No missing
case is replaced by a stop/target/zero payoff. Raw original stop-risk units are
used consistently; actual target rewards and emitted stop rounding are retained.

For 14 resolved actual profit-lock exits:

| Side | Cases | Actual gross exit sum R | Initial hold ideal sum R | Hold minus actual R |
| --- | ---: | ---: | ---: | ---: |
| long | 9 | 7.5793 | 5.6954 | -1.8839 |
| short | 5 | 3.9036 | 4.3110 | +0.4074 |
| total | 14 | 11.4829 | 10.0064 | -1.4765 |

Eight subsequently reach initial target first; six initial stop first. Seventeen
more profit-lock paths have no initial touch within 120m, and one lacks an owner.
They cannot be labeled saved or truncated. A blanket profit-lock disable is not
supported; neither are these conditional figures proof of unconditional benefit.
Hypothetical fills/fees/funding/latency/book depth are not reconstructed.

Across ALL 67 paired resolved cases, actual gross sum is -6.3976R; unchanged
initial barrier ideal sum is -3.0603R. Most apparent uplift comes from 13 target
cases: ideal target minus actual fill payoff is +5.7960R. This is not evidence
that a different exit policy earns that sum: a MARK touch is not a MARKET fill.
Forty joined actual stops have initial stop-first, zero target-first by 120m;
nine joined actual stops have no touch yet. Profit-lock removal cannot explain
away the original stop cohort. Full economic root remedy remains OPEN.

## Actual exit price and contemporaneous MARK are different quantities

All 100 original observations retained; 95 exact stored exits join. Compare each
quantity-weighted actual exit with the ONE MARK bar containing actual exit time,
not a favorable chosen window. Interval width is retained in every row.

| Actual outcome | Full cases | Owner known | Inside MARK | Adverse outside MARK | Favorable outside MARK |
| --- | ---: | ---: | ---: | ---: | ---: |
| stop | 52 | 49 | 46 | 2 | 1 |
| profit_lock | 32 | 31 | 25 | 6 | 0 |
| tp1 | 16 | 15 | 8 | 6 | 1 |
| total | 100 | 95 | 79 | 14 | 2 |

Inside the envelope does NOT prove matching quote/trigger/fill prices. Outside
the full envelope establishes that actual fill is not a price on the observed
MARK path in that time bin. It does not isolate delay, venue malfunction or
order-code error. Contract quotes/order-book snapshots at the exit are absent.

Examples independently re-read from CLOSED reservation owners (not re-queried
from the exchange in this phase):

- AIN long: entry 0.04816, original TP trigger 0.05047, actual owned v4tp1 MARKET
  exit 0.04870. The entire containing 1m MARK range is 0.04979550–0.05068720;
  actual exit is below it. Actual gross 0.4615R versus target 1.9744R.
- ZRO short: entry 2.2479, TP trigger 2.206, actual owned v4tp1 MARKET exit 2.2291.
  Containing MARK range 2.20315179–2.22653843; actual exit is above it.
  Actual gross 0.9592R versus target 2.1378R.

Both exits retain correct reduceOnly, FILLED, side, quantity and v4tp1 identity
in stored owner records. A chosen local obstacle annotation is not an alternate
exit order. These are not unowned manual closures based on the stored evidence.

## Root-level execution question now isolated

A strategy target price, a MARK trigger and executable contract proceeds are
not interchangeable. Estimated 2R reward cannot be promoted into realized 2R
solely because a TP trigger exists. Next inspect exact authenticated trigger /
exit records and historical contract-side evidence for these cases, plus the
declared round-trip cost allowance versus the unbounded MARKET exit semantics.
Do NOT silently switch TP/SL workingType, install a gate, lower PL thresholds,
or substitute reduceOnly LIMIT without testing no-fill/partial/cancel recovery.

This may explain reward erosion; it does not create the missing continuation
edge or explain all source-selected stops. Economic remedy remains OPEN.

## Verification and immutable source identity

19 local and SAME 19 Linux tests pass (paired payoff 7, original path 6, exit
envelope 6). All source rows and full report groups match across hosts. Windows
and Linux original path JSON raw bytes differ by encoding/newlines; parsed
source and result content match after excluding host-specific source SHA lists.
Do not claim raw report equality. No source report is overwritten.

Authoritative TrueNAS result hashes:

- protection_payoff_pairs_20261011_v1.json:
  9f260ee18478bc2e99180fc3d429bfc2f98cffe8adfde7649f6915fe55e2e6f8
- exit_price_basis_20261011_v1.json:
  832cbc01ec6624b6e28303a4fa3d91d5394d22541cb284f3372e1b4d4754c370

Local report names use the `successor_` prefix. Research outputs, declarations
and source inputs are copied to an immutable cold pack; only backed-up first
handoff/changelog sections are merged. Native source/V4/settings/runtime and
Collector are unchanged. No financial rollback is needed because no new rule
was deployed.
