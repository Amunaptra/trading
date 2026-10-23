# Signal-to-fill Public Last diagnostic — 17 October 2026

## Decision

No new gate or strategy change. For all14 frozen actual closures, the413 returned
Public aggregate trades contain no trade on/inside the original frozen level
between signal close and recorded Demo fill. The six stop cases contribute192
of those trades. Thus this packet does not support the proposed explanation
that these entries were sent after an OBSERVED Public Last recross of the level.
A veto based on exactly that observed condition would not fire in these rows;
do not sell such a veto as the repair for this six-stop group.

| Actual outcome | Cases | Returned trades | Inside-level observations |
|---|---:|---:|---:|
| Stop | 6 | 192 | 0 |
| Profit lock | 6 | 120 | 0 |
| Target | 2 | 101 | 0 |

Every response is nonempty and below1000row limit. Stops' largest tail gap
between last returned trade and recorded Demo fill is1862ms; all14 maximum3531ms.
Do not invent a price in those gaps. No quote/Mark path, executable Public fill
or historical Public/Demo clock synchronization is established. This is provider
recorded-time overlap, not randomized latency treatment or proof of continuous
market validity. It does not rule out other execution problems or establish why
the later adverse move occurred. No general profitability or whole561 claim.

## Why this is distinct from the previous comparison

The previous same-second diagnostic queried entry/exit endpoint seconds for an
older28case group to bound Public/Demo price differences. This diagnostic queries
the entire short signal-close-to-entry interval of the NEW frozen14, and compares
Public Last against its own original frozen Public level. Neither Demo prices
nor a recent/nearest substitute tick are used as the level's price path.
All14 outcomes had already been seen: this is exploratory, not untouched holdout.

## Acquisition and verification

- Skill-prescribed unsigned Binance CLI first request NXPC timed out after25s;
  terminal STOPPED_UNAVAILABLE checkpoint retained. No remaining CLI job.
- After that process audit, existing Binance USD-M market-data connector made
  14 serial bounded calls, one per original exact candidate interval. All raw
  tool envelopes and query identities are retained. No retry/pagination loop.
- One failed CLI invocation plus14connector calls; internal HTTP attempts unknown.
  No new NAS/Collector feed or service, private exchange query or financial write.
- Protocol before CLI is identified by SHA112f0e3ffe89fdb394c08f15c1a3ac120770b028d5a361d29e703e29e316289f.
  Appended transport amendment was recorded before inspecting fallback results;
  current complete document SHA4c7e107d3c99c2fee3cb657295adf02eda6864e430e3610c283f3f80eab34867.
- Eight pure tests PASS: mirrors, contact, recovery, missing/saturated responses,
  clock/ID/price rejection and no invented continuous path. Actual14candidate
  identity, bounds, response count and per-file SHA also checked by analyzer.
- Independent PowerShell Decimal comparisons on all14 raw responses reproduce
  zero inside observations for every case and the same last-trade tail gaps.
  These are measurement checks, not an economic-success test.

Files: docs/arch/cpc_successor_v1/SignalToFillPublicPathDiagnosticV1.md;
tools/collect_successor_signal_to_fill_public.py;
tools/analyze_successor_signal_to_fill_public.py;
tools/test_successor_signal_to_fill_public.py.
Raw local data: data_lake/research/successor_signal_to_fill_20261017_local.
Output: research_lab/reports/successor_signal_to_fill_public_20261017_v1.json,
which records source, protocol, implementation and each raw-envelope hash.

## Root-remedy boundary

The native local-cross source still lacks a demonstrated positive cost-aware
continuation advantage. That is not solved by this negative latency hypothesis.
Keep single-leg scope, original protection and financial policy unchanged.
Do not repeat this14's source/body/flow/latency tests as fresh progress or alter
the original metric cutoff to make these observed outcomes look better.
Economic remedy OPEN. No live fix or completed-goal claim is made.
