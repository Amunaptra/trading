# Unselected geometry price paths — 2026-10-10

Predeclared contract: successor_unselected_geometry_path_contract_20261010.md.
2280 sealed staged event-range first crosses, no selected-trade filtering.
These are NOT the full native hourly strategy signals. Stop uses latest three
closed bars at first cross, target is 2R from recorded Public close. No entry
fill, quotes, fees, funding, profit-lock or executable net PnL invented.

| Horizon from signal | First target | First stop | Neither yet | Missing future | Ambiguous |
|---|---:|---:|---:|---:|---:|
| 15 minutes | 45 | 273 | 1492 | 406 | 64 |
| 60 minutes | 212 | 758 | 740 | 506 | 64 |
| 120 minutes | 329 | 943 | 370 | 573 | 65 |

At120m Long:156target/412stop/154neither/307missing/20ambiguous.
Short:173target/531stop/216neither/266missing/45ambiguous.
Targets and stops are observable trigger-price ordering, not actual outcomes.
No-touch and missing cases cannot be counted as zero PnL or losses. Conditional
target frequency among resolved paths is not an unbiased unconditional win rate.
Same bar touches cannot establish event ordering. First forward touching bar
before original receipt visibility is explicitly ambiguous (64 cases).

These facts do not support promoting the bare event-range first-cross with
borrowed three-bar stop/2R geometry as a root remedy. They also do not establish
the current native engine's exact expectancy: its hourly base, room/cost and
executable admission differ. Persistent range ownership alone is insufficient
economic evidence. This is stronger than assuming a new lifecycle identity
automatically yields better trades; it is not proof all breakout methods fail.

Source architecture inspection found rotating-symbol resource admission and
ready distinct-symbol V4 batching, not an economic quality-score ranking.
Source hashes matched live TrueNAS .197. That selection observation alone
does not prove bad ranking caused losses; no fitted score was installed.

Six local and the same six Linux tests PASS. Full 6840 rows, source hashes and
groups match parsed JSON. Zero unavailable entry geometries. Linux first CLI
failed due to missing child PYTHONPATH; no artifact was produced or used. Retry
with explicit root PYTHONPATH passed. A comparison attempted while SCP still
held its destination was not used; after transfer exit0 full comparison passed.
Pure module import avoids loading the unrelated planner/V4 test graph.

No runtime/config changes, service restarts, Collector changes, new exchange
requests, financial ledger writes or admission gates. The active root objective
remains open: a qualified economic entry model must be established, not inferred
from technical pipeline tests or price crossing alone.
