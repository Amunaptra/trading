# Funding-complete as-of attribution, not an entry-policy cure

## New finding

The original frozen 14 closures and the full 357-closure delta now join to the
existing Demo funding receipt by exact candidate, symbol, plan hash, quantity,
owned entry creation/update clock and exit clock. All 14/14 and 357/357 join;
missing funding was not imputed as zero. The 14 are contained in the 357: do not
sum the cohorts. This is NOT a funding-complete result for all 561 closures.

| Frozen cohort | Gross | Commission | Signed funding cash | Net including funding |
| --- | ---: | ---: | ---: | ---: |
| Whole14 | 1.31574020 | 1.28716853 | -0.06881847 | -0.04024680 |
| Subsequent357 | -5.04608170 | 30.31874698 | +0.39111801 | -34.97371067 |

In the 14, six stops have net excluding funding -7.09078644 and funding
-0.07859544, giving -7.16938188 as of the receipt. Six profit-lock closures have
zero funding; two TP closures receive +0.00977697. Two trades have funding
debits, one a credit, eleven a reconciled zero. In the 357: 28 debit, 23 credit,
306 reconciled zero. Zero here means a complete covered interval with an empty
or net-zero transaction list, not unavailable data.

## Consequence for root-cause investigation

Funding does not explain the loss magnitude in this frozen 357 population. The
cash bridge is gross -5.04608170 minus commission 30.31874698 plus funding
0.39111801. Even removing the recorded commission arithmetically leaves
-4.65496369 on the SAME recorded fills. That is an accounting identity, NOT a
tradable zero-fee counterfactual or evidence maker entry would preserve fills.

Commission is a large cash drag, but lower fees alone do not establish a cure.
The source/management pair's recorded gross remains negative here. Nor does
funding explain why a particular level-cross subsequently fails. No funding
veto, side veto, new stop, TP, leverage, fee assumption or entry rule follows.

The prior claim that the 14 were approximately flat must now specify **excluding
funding**. Including the observed funding they are slightly negative. This is
new as-of accounting evidence, not an independently sampled strategy validation.
Original canonical net values and historical reports were not overwritten.

## Chronology, scope and provenance

Funding receipt window_end_ms=1792194659943. The cold join validates explicitly
at that frozen receipt clock. It does NOT assert the receipt is fresh whenever
this report is read, final settlement, or a new signed API audit. Receipt is
schema successor_demo_income_reconciliation_v2, query_complete=true,
Demo environment, exchange_writes=ledger_writes=0. Existing production projection
validation and exact joins were reused without modifying production code.

Raw files copied read-only from .197 into local
data_lake/research/successor_funding_loss_join_20261017_v1:

- closures_snapshot.json: d33b51ae7bf2976a26a5459883125b459f68d4ba803725e0b95d5b8ba02fd15f
- funding_receipt.json: 28f9d152755b72eede73049cdf992bf8fe6574dfd2c7221dd5a497ad8edeec97
- original 14 selection, research_lab/reports/successor_fresh14_source_review_20261017_v1.json:
  bf1b1a7bd690fbf473caf3459ab820a26afe54d525cdfe67835a74cce47979c6

CLI refuses any changed input SHA or cohort. analysis_v1.json is retained;
analysis_v2.json additionally records gross/commission and the finalized producer
hash. No history/financial file was edited. These new tools/report are local only.

## Verification

Six new pure tests plus eleven existing production funding-projection tests pass
(17 total): signed debit/credit, duplicate/ineligible owners, foreign/stale
projection rejection, exact as-of clock, malformed cash and duplicate/partial
income rejection; input objects unchanged. Tests do not contact the exchange.

Independent PowerShell Decimal/DateTimeOffset enumeration checks every selected
owner interval, signed transaction sum, exact cash equation and every per-row
and aggregate result against analysis_v2.json. An initial independent command
failed because PowerShell automatically parsed timestamp strings; that run is
not counted as validation. The corrected verifier uses -DateKind String.

Reproduce locally:

    python -m unittest tools.test_successor_funding_loss_join execution_layer_v4.tests.test_successor_funding_projection
    pwsh -NoProfile -File tools/verify_successor_funding_loss_join.ps1

Source/policy/activation hashes were refreshed on .197 before this investigation
and matched their frozen versions. No Collector, service, live source, V4,
settings, activation, order or canonical ledger write. No new Binance requests.
Discarding this local cold diagnostic is its rollback; no financial rollback.
The root economic remedy remains OPEN, not blocked or completed by this result.
