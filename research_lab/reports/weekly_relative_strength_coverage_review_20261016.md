# Weekly relative-strength: full-calendar coverage and reader correction

2026-10-16. Research only. No PnL, strategy success/failure or live fix claimed.

## What changed the next action

The formation inventory is insufficient to run a reliable net-return test as-is.
All27 scheduled Mondays in the observed hourly range are retained. One lacks
formation coverage;26 produce the frozen ten-leg basket,260 selected legs.
All260 have entry bars,246 have exit bars and237 have168 distinct holding hours.
Only20 baskets have complete hourly price paths for all ten names. In34 legs
there are no observed holding-period funding rows. Eleven baskets have both
complete prices and nonempty funding on every leg, but nonempty is NOT proof
of complete funding. None has settlement Mark prices in the inventoried funding
schema. The final Aug17 holding interval extends beyond the lake's Aug22 end;
four other missing exits occur inside coverage. Missing prices are UNKNOWN,
not zero returns or evidence of delisting. No selected name was replaced.

## Measured reader defect, fixed at its source

Different Parquet files have different physical numeric types. DuckDB's default
multi-file schema used the first file (0GUSDT March) whose base volume and taker
base volume were BIGINT. That rounded other files' fractional quantities.
Example RIVER Feb15 23:00UTC: stored/raw volume445364.8 was read as445365;
taker base225159.6 became225160. A direct single-file read matches raw exactly.
This was OUR cold reader's coercion, not corrupted source rows. Do not describe
the initial311 archive-comparison discrepancies as damaged market data.

Changed all three new research readers to union_by_name=True, which promotes
mixed integer/double fields to DOUBLE. Did not loosen comparison tolerance or
round raw data. A synthetic two-Parquet regression exercises actual options
extracted from each reader and preserves1.75/1.25 rather than rounding.
The V1 and corrected V2 formation selections, coverage and complete file-content
pins are EXACTLY equal. Price/USDT quote-volume fields had already matched;
this correction did not discover or qualify a new trade or economic edge.

Old V1 results and reader implementations are retained as superseded evidence.
The initial slow coverage attempt was explicitly terminated without output;
the completed reader materializes only three columns once, rather than repeatedly
scanning thousands of files per leg. One DuckDB thread,192MB configured limit;
child165s alarm prevents an orphan after the parent180s observation bound.

## Raw-source evidence and its boundary

Four boundaries per selected leg, deduplicated:902 requested points.888 exist
in Parquet.613 existing daily/monthly archives were read and content-pinned.
603 points have at least one raw locator and all present source rows match all
11 fields; corrected V2 has ZERO field mismatches.299 have no raw locator.
These numbers are point coverage, not all169 formation bars for every candidate
and not reconciliation of the full ranking universe. File-content hashes pin
all4,845 hourly/funding Parquet inputs; they are not authenticity signatures.
No current API request or download was made to manufacture missing evidence.

## Instrument-domain issue, not a post-hoc performance filter

The frozen V1 rule deliberately selects across all observable lake symbols;
that is a heterogeneous USD-M universe, not verified crypto-only membership.
The first available archived Public exchangeInfo snapshot is Sep10, AFTER the
formation/holding sample. It classifies232 selected leg occurrences as COIN,
20 as COMMODITY and8 as EQUITY. Examples include XAU/XAG and SOXL/MRVL.
This later snapshot proves reference taxonomy, NOT historical membership or
the type known at each old decision. It was NOT used to change selection.
The paper's cryptocurrency result cannot be presented as direct justification
for this mixed-instrument portfolio. Resolve/freeze the intended domain before
seeing outcomes; do not silently remove non-coins after a losing result.

## Verification and operational scope

- Windows: ten tests (six selection, four archive parser), all passed.
- NAS: those ten plus seven exact formation-SQL cases and one mixed-schema
  regression with all three reader subcases:18 tests, all passed.
- Full V1/V2 selected-week/leg/coverage and Parquet-content-hash parity checked.
- Cold output only; existing native entry source/settings hashes unchanged.
- No source deployment, service restart, Collector edit or financial request.

Next work: freeze instrument-domain handling before outcomes, then repair only
the identified archive/funding coverage gaps using declared official historical
sources. Keep every scheduled date and unresolved selected leg. A bounded public
archive acquisition plan can avoid Collector/Binance trading-API calls. Do not
build an executor or conclude profitability from this readiness result. The
root economic goal remains OPEN, not solved by the reader fix.

<!-- OPS_HANDOFF_BEGIN -->
## 2026-10-16 — Weekly source coverage gaps; mixed-schema reader fixed, no economic verdict

Read weekly_relative_strength_coverage_review_20261016.md.27scheduledMondays,
26baskets/260legs:260entry246exit237completepaths,34nofundingrows;20wholeprice
weeks,11withnonemptyfundingNOTcompletefundingproof. No returns/PnLevaluated.
CorrectednewcoldDuckDBreadersunion_by_name=True:BIGINTfirstfilewasroundingbase
volumes;603rawpointsnow11fieldmatch/0mismatch,299norawlocator. V1/V2selections/
coverage/all4845contentpinsexact.18NAS/10Windows tests passed. LaterSep10Public
taxonomy232COIN/20COMMODITY/8EQUITYlegoccurrences,NOhistoricalmembershipproof;
V1selectionUNCHANGED. Nextfreezeintendeddomainbeforeoutcomes,thenboundedofficial
archive/fundinggaprepair. No live source/config/service/Collector/orderchange.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
## 2026-10-16 — Weekly source full-calendar coverage and lossless Parquet union

Newcoldinventory/coverage/raw-pointreadersnowpromotemixedphysicaltypesratherthan
roundfractionalbasevolumes. Initial311archivecomparisondiscrepancieswereOURreader,
notrawdatacorruption;V2zero. Selectedbaskets/coverageunchanged. Recorded14missing
exits,34nofundinglegs,299raw-pointlocatorgapsandlaterreference28noncoinlegs.
18NAS/10Windows tests;noeconomic/PnLtestyet. Coldpackcoverage_20261016 under
data_lake/research/weekly_relative_strength_v1;backed-upops-onlypublication.
No motor/V4/config/Collector/service/exchangechange. Rollbackcoldartifacts/docs.
<!-- OPS_CHANGELOG_END -->
