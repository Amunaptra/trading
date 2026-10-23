# Native signal price location — 2026-10-11

All original100/later15/new43 sources and their exact hashes retained. 158 cases:
154 measurable, four previous conflicts/gaps remain UNKNOWN. Separate source
dataset and cohort columns prevent original100/later15 (both have null cohort)
from being silently combined. V1 combined those two group labels; V2 supersedes
that preliminary report and is the authoritative grouped result.

Price uses the native signal_reference, not eventual exchange fill or future peak.
Each parent/child is measured separately against its immutable origin-to-boundary
span. A consumed_fraction of 1.2 means the reference traveled 120% of that span,
not that 120% of a forecast move has elapsed. Missing owners stay null; failed
owners retain failed status. Neither is an active fresh zero. No clamping, bins,
chosen thresholds, filters or trade rule.

For original100 active children, long stops (14) have median fraction 1.18076,
profit-lock (11) 1.28125 and TP (3) 1.26590. Short stops (17) have 1.40826,
profit-lock (9) 1.32850 and TP (5) 1.53374. The newest39 active long stops (5)
have 1.56667 versus TP (4) 1.87268 and profit-lock (4) 1.98165. These small,
overlapping distributions do not establish that excluding more extended entries
would cure losses. The report includes all remaining failed/missing cohorts;
these examples are not a selected tradable subset.

This rejects a simple monotone price-location explanation in the retained sample,
not all possible formation-quality models. No descriptive association proves an
entry-time intervention. Testing confirmation versus crossing must retain all
causally confirmed correction pairs, including pairs that never cross, with
separate stop geometries. Contract successor_entry_location_contract_20261011.md
sets that distinction before any new phase payoff comparison.

Eight local/same eight Linux tests cover mirrors, negative/unbounded fractions,
missing/failed owners, future confirmations/birth/failure, invalid prices/geometry,
irrelevant stop/leverage/outcome fields, separate datasets, UNKNOWN retention and
duplicates. Linux recomputation of the full analytic payload equals local V2.
This is cold research only. Existing V4, financial configuration, services,
Collector and exchange untouched. No profitable replacement validated.

NEXT implement bounded correction-pair formation/confirmation identity before
first crossing and an all-seed matched phase comparison, not another extension
gate. Goal ACTIVE; economic remedy OPEN.
