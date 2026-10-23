# UI status repair LIVE and outcome-complete exit cash review

19October2026, UI published12:20UTC/15:20EuropeBucharest. Human requested both
UI repair and the existing-record exit-cost investigation. This report separates
the completed software fix from an economic execution problem not yet cured.

## UI repair — completed, actual API verified

TrueNAS192.168.100.197:/mnt/SlotEng/Project/trading. Only production file changed:
execution_layer_v4/ui/app.py. Fresh consumerstatus grew~60KiB after recorderhealth
was repeated across16shards; UI's32KiB input bound rejected it. UI now reads at
most1MiB and returns a small whitelisted quote/recording summary, without repeated
per-shard histories. Existing authority/environment/schema/membership/freshness
checks unchanged. Missing/stale/future/oversize/malformed status still unavailable,
not an invented healthy engine. No exchange request, heavy historyread or DB query
added to UI status path. Display is not source of order authority.

Exact staged app actual UIimage:30testsPASS/0skip/networkconnectdenied. Includes
large replicated recorderhistory projecting bounded summary and stale/oversize/
wrongauthority rejection, plus closed-trade transport/accounting regressions.
Local29PASS/1deployedfixtureSKIP,6subtestsPASS. An unrelated unchanged-template
operator-surface test expects an absent 'Eleme nedenleri' label and fails on both
preimage/currenttemplate; not masked or repaired as part of this fix. Initial
actual-image fixture errors from missing copied static/template files were fixed
in TEMPstaging and complete30test suite rerun successfully before deploy.

Backup backups/v4_ui_consumer_projection_20261019T122034Z holds originalfile,
deployment/test receipts, live_proof.json and guarded deploy_or_rollback.py.
OldappSHAa77f9fa23c1fedcb8fa73114d6ffe9b840e119f74e30d85aa185dc85b34badf8.
NewappSHAa3542ec6d55375eec9f1d07b3923df2f218fb63dafe06f2bd95cac23df735bb7.
Only UIworkers HUP; actual consumerPID1375297/epoch1792386988798 unchanged.
Settings/activation/evaluation/sourcefinancial/recorder/originalseal hashes
unchanged. Six consecutive live HTTPGETs /api/cpc/coverage/overview each report
demo_execution.available=true,stateACTIVE_DEMO,orders_enabled=true,diagnostics[].
Responses~104,987bytes; executionprojection~14,187bytes; request.087–.134seconds.
No browser-render claim beyond actual HTTPcontract verification. Existing browser
polls5seconds; no JS change/browsercache purge is required.

Rollback at unchanged apphash:
sudo python3 /mnt/SlotEng/Project/trading/backups/v4_ui_consumer_projection_20261019T122034Z/deploy_or_rollback.py --rollback /mnt/SlotEng/Project/trading/backups/v4_ui_consumer_projection_20261019T122034Z
This rolls back only app.py and reloads UIworkers; old32KiB failure would return.

## Exit-cost analysis — completed descriptively, not an economic fix

Used ONLY already-local immutable captures in their verified SHAparentchain;
deduplicated owner identities, no production reread/archive/index replay or new
Binance request. As-of12:09:30UTC. All81CLOSED owner cash/qty/originalbrackets/owned
trigger identities verified,78clean+3excluded; retained1open/1resetUNKNOWN/
8expired/1zerofill. Incident wins and losses both preserved. The wider technical
cohort starts17Oct11:16:45.417UTC; it is NOT the current UIepoch nor the complete
sealed forward-study window. No reweighting, outcome exclusion or threshold fit.

| Exit class | Count | Trigger-reference gross | Fill difference | Fees | Actual net ex funding |
|---|---:|---:|---:|---:|---:|
| TP |23|47.814935|-7.252803|1.99238370|38.56974830|
| Profit lock |28|28.19054920|+.94430080|2.40856495|26.72628505|
| Stop |30|-41.37027000|+.82050900|2.76746915|-43.31723015|
| All closed |81|34.63521420|-5.48799320|7.16841780|21.97880320|

Clean78net17.67332738 and excluded3net4.30547582 separately retained. These totals
are descriptive, not a full-account equity change or proof of robust positiveedge.
Current UIentryepoch18Oct15:32:05.306UTC (live displaypolicy independently checked):
40allclosesnet19.37017136 /39cleanclosesnet20.56647358; ARCexcludedloss retained.
Entries inside sealed18–25OctUTC so far:63closednet15.74277686; open/unknown and
fullwindow incomplete. Report26OctUTC remains due; do not declare success early.

Largest adverse TP differences includeARIA-2.29635,APR-1.58760,WIF-.59391,
S-.57690,BAT-.496984,PROM-.36720. This is concentration evidence, not proof all
six are spreads: a difference from trigger includes trigger/Last/Mark divergence,
spread, marketimpact or pricechange. Only previously retained matched-window
evidence supports specific causal detail (ARIA, limited AVA etc). Do not relabel
every row as 'spread failure' or invent missingexactMarkticks/depth.

ARIA quote/cash mechanism remains documented in
research_lab/reports/successor_aria_tp_spread_review_20261019T1209.md: preplaced
TP->child1ms,Marktrigger.04364 vsBUYask/fill.04469,~246.9bpsspread. Initialspread
can be low while exitspread widens; entry20bpsfilter is not an exitprice guarantee.

## What is NOT fixed, and safe next decision

The2.29635ARIA or7.252803TP aggregate is NOT guaranteed recoverable profit.
MARKETprotective orders prioritize execution, not their trigger price. A LIMITTP
can constrain price but may not fill, leaving position/risk open. A bounded
price-controlled IOC close followed by MARKETfallback can still pay the wide
spread at fallback. No code can guarantee both immediatefullfill and a fixed
price in a gapped book. Stop MARKET safety must not be weakened to boost PnL.

Therefore no live ordertype/workingType/TPthreshold/PLgate change is installed.
The next execution change requires an explicit separate Demo protocol specifying:
TP price protection, partial/nonfill handling and timeout/fallback, keeping existing
stop active and preserving original ownership/idempotence. Test against defined
fixtures and future executableprice evidence; do not claim frozenquotes can prove
counterfactual limitfills. Preserve original sealed baseline rather than quietly
changing it mid-window. Decision needed before deploying that financial behavior;
UI repair and completed cash analysis do not imply this unresolved tradeoff is cured.

Reproduce via tools/analyze_successor_exit_cash_population_20261019.py --output
data_lake/research/successor_risk_exit_math_20261019_v1/<NEW_FILENAME>.json.
Frozen exit_cash_population_20261019T1209_v3.json includes capturechain/ownerrows/
allgroups. v1/v2 preserved, v3 adds the independent UIepoch group. Four analysis
and ARIAidentity testsPASS; all tests are technical, not economicproof.
Main researchgoal remains unfinished. No records deleted, no newcapital or
mainnet/exchange-order authority used.
