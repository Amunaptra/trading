# Source repair before the first return measurement

2026-10-16. First two diagnostic attempts computed NO holding returns.

Official archives exposed21 observed hourly rows differing from old Parquet;
all21 have monotone partial-accumulation shapes (same open, lower/equal high,
higher/equal low and lower/equal accumulated volumes/counts). One intersects a
selected formation week. The legacy recent-API updater saves rows without
excluding a still-open hour. This is a demonstrable writer design defect and
consistent with these discrepancies, not proof of the exact historic producer
for every row or the cause of live successor stop losses. The current Collector
bootstrap separately marks closure; no Collector change is authorized here.

Replace the21 ALREADY OBSERVED rows only in a cold in-memory view with verified
official archive values. Do not fill missing formation rows, expand historical
membership, remove losing names or alter any selection parameter. Replay the
FULL original observable formation universe over all27 scheduled dates, not
only the conflicting selected name. Preserve original pool-size checks.

The recorded replay proves all original selections AND all eligible-name counts
unchanged after source repair. Measurement can therefore use official source
values for the SAME26 baskets, with the original cost protocol unchanged.
This resolves the formation conflict; it does not ignore it or weaken comparison
tolerance. Both initial no-return results and their reader code remain evidence.

No old Parquet partition, updater, live source, Collector, configuration or
financial order is changed. Full non-selected official input reconciliation
and historical listing membership remain unproved; results remain conditional
unprotected-factor diagnostics, never an execution or economic-cure claim.
