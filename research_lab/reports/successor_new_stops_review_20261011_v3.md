# Fresh natural winner/stop pair: directional candle and volume are insufficient

Canonical snapshot refreshed on TrueNAS197: 2026-10-11T00:19:00.605412Z,
442 total records, full DuckDB/JSONL payload parity true, 170 eligible native
closures. All 168 previously inspected IDs excluded without outcome selection;
two remaining CLOSED owners match immutable candidate/plan identities.

| Case | Outcome | Net USDT | Signal body / range | Signal/base median volume | Context |
| --- | --- | ---: | ---: | ---: | --- |
| NMR long | profit lock | +0.53502888 | 0.8163 | 1.8127 | ranging, confidence 0.0757 |
| OGN long | stop | -1.22034096 | 0.8529 | 2.4723 | trending up, confidence 0.5414 |

This pair does not establish a statistical rule. It is a concrete counterexample
to treating stronger directional candle, larger volume or higher regime confidence
as a sufficient cure. OGN wasn't a red/direction-opposed signal candle: its close
was near the top of a favorable closed candle. Its native base efficiency was
0.0323 versus NMR's 0.3876; this descriptive difference is not a validated cutoff.
Both hourly momentum acceleration readings were negative, more negative in the
winner. Do not revive a simple momentum-decay veto from this pair.

OGN actual IOC entry was 0.034030 versus PUBLIC signal 0.03405 (better for long);
its closed owner records a full reduce-only FILLED v4stop exit at 0.033640.
NMR actual entry 13.332 versus PUBLIC 13.333 was also better; full v4pl exit
13.415. Stored owner evidence is not fresh independent exchange authentication.
Neither this pair's stop nor loss is explained by adverse entry slippage alone.

## Post-entry counterexample to another quick exit patch

Both PUBLIC paths first closed back inside the frozen base after ten minutes.
OGN maximum favorable closed-bar upper bound was only 0.3721R, then stop.
NMR recovered and later showed PUBLIC favorable upper bound 1.7959R, ending
in a profitable Demo profit-lock closure. Thus mandatory first-return-inside exit
would also remove this winner. Previous broader source-invalidation experiment
already stayed negative; do not repeat it as a new fix.

NMR PUBLIC lows also passed its original stop while the Demo position survived.
This is not proof of a missing stop: the exit protection uses Demo MARK, while
these audit bars are PUBLIC Last. No new MARK query was made and no exact
intrabar excursion/fill inferred. Keep bases distinct in subsequent economics.

## Provenance and verification

Single frozen committed head, 984,670,793 bytes / 319,897 chained rows, 16
segments; record hashes, contiguous chain and terminal head verified. Two exact
contexts, complete six-hour pre-windows, no context or price conflicts. Volume
quality MEASURED for both and observed before their original decisions. Post
paths use the same captured head, no unknown grids. Audit is cold, never live
decision input. Extraction is outcome-independent, no new threshold/search.

14 local/same 14 NAS cohort/source/post tests pass. First NAS suite lacked an
unchanged test file; copied only that test into staging and reran. Measurement
initially lacked research namespace resolution; added existing staged namespace
in the diagnostic invocation, no native module modification. Complete local
price/volume results independently equal saved NAS payloads.

Hashes:
- cohort v3: 8684fdf7f605929f4ccbcdd28115df3312fe9f9200cf28bd9d18e47c92afe084
- entry sources v3: 7879319c963e998de572955bfe522212c53c52d9f7193e353394b631667813af
- source measurements v3: 7c88eeeac91b199421acf5e2291ddab2279c27b5c7fa26240868407fe115c748
- post paths v3: 7f74495f272a3576c94040b83b3a2e4e5d54398666c6123b93bdb3436d603891

No exchange requests, Collector/config/service/financial source changes or orders.
Economic cure remains OPEN. Next reconcile all retained causal observations with
cost-normalized outcomes and phase/continuation persistence; do not manufacture
a threshold from these two cases or call stronger volume a proven missing gate.
