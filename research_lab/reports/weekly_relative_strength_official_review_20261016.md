# Weekly relative-strength V1: official-data diagnostic is negative

2026-10-16. Decision: NOT_PROMOTION_ELIGIBLE for this frozen source.
No live motor/configuration/Collector/order changes. Economic root-remedy OPEN.

## Outcome first

The declared one-week mixed USD-M winner/loser basket does not provide a usable
positive result in this observed cohort. All26 selected weeks/260 legs now have
complete official168-hour holding paths, entry/exit opens and observed funding
inputs. No selected leg/week was removed, replaced or renormalized. The first
of27 scheduled dates remains INSUFFICIENT_FORMATION, not an invented zero return.

Returns below are fractions of gross ENTRY NOTIONAL, expressed as percentages;
they are NOT margin/account ROI, USDT profit, leveraged returns or Demo fills.

| Fixed measurement | Mean per portfolio week | Median | Positive weeks |
|---|---:|---:|---:|
| Price only | -3.0252% | -3.2799% | 10/26 |
| Funding proxy plus5bp all-in per side | -1.6953% | -3.4083% | 12/26 |
| Funding proxy plus10bp all-in per side | -1.7933% | -3.5074% | 12/26 |
| Funding proxy plus20bp all-in per side | -1.9893% | -3.7056% | 12/26 |

Signed funding proxy contributes+1.4279 percentage points/week on average;
it partially offsets adverse price movement, not the reverse. Gross long-side
contribution to the whole basket is-3.5161pp/week; short-side+0.4909pp/week.
These are explanatory contributions, NOT permission for post-hoc short-only
promotion. Best/worst5bp weeks are+25.4174%/-15.7346% of gross entry notional:
tails are material, and a low-friction average alone would not imply safe leverage.

No inverse signal, different lookback, different holding horizon, universe
removal or fitted stop is used to rescue this result. It does NOT prove every
momentum source or every crypto strategy unprofitable. It is a conditional,
already-inspected, mixed-instrument cohort, not an untouched holdout.

## Data completion — no waiting for additional collection

478/478 monthly archives verified against official CDN SHA256 records.
915 anonymous CDN requests,9,146,203 admitted bytes; no Binance trading API,
credentials, Collector call, service or hot-data writes. Existing archives were
read-only; new archives reside in the isolated research cache. One TLS reset
terminated the first process after250 verified files; the same immutable plan/
implementation resumed without redownloading completed files and stayed below
the956-request/64MiB limits. The final manifest retains the historical error
fields but terminal state COMPLETE and all478 VERIFIED entries are authoritative.

The prior14 missing exits,23 incomplete holding paths and34 no-funding legs are
resolved for THIS research measurement by official archive inputs. Observed
funding is not zero-imputed. Settlement Mark remains unavailable: the published
trade-hour OPEN is explicitly a proxy. All-in friction scenarios are hypothetical,
not verified current fee-tier/spread/fill estimates. Funding archive completeness
beyond its published observations is not independently established.

## Genuine old-cache defect and controlled source repair

76,128 relevant official points were compared with the pinned old Parquet;
75,287 existed there,841 were absent.21 existing rows differed, all consistent
with unfinished accumulation; ONE occurs in selected formation data (HMSTR).
The legacy recent-API updater saves returned rows without a closed-candle filter.
That is a concrete writer-design hole; without original request/receipt logs,
do not claim it uniquely caused all21 records or today's live successor stops.

The initial measurement attempts V1/V2 computed NO returns. V1's broad conflict
condition was narrowed to the pre-existing contract's formation ownership,
but V2 correctly still stopped on that one formation conflict. It was NOT
silently ignored. A cold official-value overlay replaced all21 EXISTING rows,
added no missing formation observations and replayed the FULL original formation
pool for ALL27 dates. All eligible-name counts and all26 selections remained
exactly equal. V3 therefore measures the SAME baskets using repaired authoritative
inputs. Compare tolerance and selection parameters did not change. Both earlier
no-return artifacts and source code are retained in the evidence pack.

No old Parquet partition or updater was edited. Current Collector bootstrap has
separate closure marking; this historical writer issue is not a demonstrated
cause of the live motor's negative expectancy. Repairing historical measurement
quality must not be advertised as repairing the live strategy.

## Independent verification and remaining boundary

21 unit tests passed on Windows and NAS, covering archive scope, partial listing
months, checksums' source domain, funding signs, exit notional, missing-leg/funding
propagation and formation ownership. Full original-pool source replay preserved
all selections. A separate Decimal40 calculation reread the official CSVs and
verified all260 leg components,26 weekly aggregates and all three cost scenarios
within1e-10 normalized units; it did not reuse the producer's component helper.

The V1 domain intentionally remains mixed USD-M; later reference taxonomy had
232COIN/20COMMODITY/8EQUITY leg occurrences. No historical taxonomy filter was
applied after inspecting returns. Historical listing membership and ALL non-
selected official ranking inputs remain unproved. The source has NO protective
SL/TP/profit-lock/liquidation model, so no executable or economic-cure claim.

Operational rollback is cold artifacts/ops notes only. Timestamped ops backup
and original/published document hashes are recorded by the ops-only publisher
under backups/successor_full_docs_<publicationUTC>/publication.json. No runtime
file deployment or financial rollback is required.

## Next action

Close this weekly source as a negative prebuild candidate; do not spend another
round tuning it or build a basket executor. Preserve the verified official data
and defect evidence. The active task remains finding and implementing a genuine
economic repair/new qualified source for the motor, not accumulating successful
engineering checks. Further source selection must use a different pre-specified
economic mechanism and prior-work review, without quietly changing live Demo.

<!-- OPS_HANDOFF_BEGIN -->
## 2026-10-16 — Weekly source measured on official data: negative, do not promote/tune

Read weekly_relative_strength_official_review_20261016.md.478official archives/
915CDNrequests/9,146,203bytes verified;no tradingAPI/Collector/hotwrite.26baskets/
260legs complete;all27scheduled dates retained(oneinsufficient).21oldpartial-
shape cache rows incl1formation fixed in cold view;fulloriginalpool replay
preserves everyselection/eligiblecount. SourceV1/V2NOreturns;V3samebaskets.
Price mean-3.0252%/week;fundingproxy+1.4279pp;5/10/20bp per-side netmeans
-1.6953/-1.7933/-1.9893%,12/26positive,NOTmarginROI/DemoPnL.21tests/host plus
independentDecimal260legs/26weeks/allscenarios verified. FrozenmixedUMsource
NOT_PROMOTION_ELIGIBLE;noinverse/shortonly/lookback/stoprescue or basketbuild.
Legacyupdaterpermitsunclosedbars,notprovedcauseofcurrentlivestops. Source/
config/V4/Collector/services unchanged. EconomicgoalOPEN;nextdistincteconomic
mechanism requirespriorworkreview,not another variation of this negative source.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
## 2026-10-16 — Official-data weekly source negative; partial-cache repair preserved cohort

Bounded478archiveacquisitioncompleted915CDNrequests/9.15MB,no tradingAPIcalls.
Officialsourcefills14exits/23holdingpaths/34fundinglegs.21oldpartiallyaccumulated
rows confirmed;legacyupdaterhasnoclosedfilter. Coldoverlay/full27datereplay
preservesoriginalpoolcounts/26baskets. FirsttwoattemptsNOreturns;V3conditional
meanprice-3.0252%,proxy-net5bp-1.6953%,allcostscenariosnegative.21tests/host and
Decimalindependent260leg/26weekcashverification. No strategy promotion, source/
config/V4/Collector/service/orderchange. Sealedresearchpackplusbacked-upopsnotes;
rollbackcoldartifacts/docs only. Active economicroot-remedygoalNOTachieved.
<!-- OPS_CHANGELOG_END -->
