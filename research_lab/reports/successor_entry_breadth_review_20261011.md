# Entry-time market breadth: seven frozen natural trades

## What was measured

Used the same seven-case freeze and the same committed coverage head as the
prior source/path audit: 907,643,246 bytes / 293,701 records, terminal chain
verified; first-partition predecessor retained, genesis not verified.
No Binance requests, service changes, entry gates or financial writes.
17,226 distinct receipts were retained for exact requested clocks.

For each signal, only receipts received by that signal's own as_of_ms are
eligible. Conflicting closes and missing causal endpoints are excluded and
counted, never replaced with zero. Returns use exact 5m, 15m and 60m endpoint
clocks, not a continuous-path reconstruction. Positive/negative counts and
median returns describe equal-weighted observed coins, not a market index.

V1 showed only 6–139 matched coins at the just-closed signal clock because
individual receipts arrive asynchronously. This is an observation-order issue,
not proof the feed or executor is broken. That partial subset cannot stand in
for complete market breadth. V1 is retained but superseded by V2, which also
uses the prior closed 5m endpoint. This endpoint is deliberately five minutes
older, not contemporaneous signal-bar breadth. All seven prior-endpoint rows
have 522 matched coins at every horizon; exchange membership identity itself
was not independently verified, so this remains an observed-universe measure.

## Counterexamples to a simple market-direction or relative-strength cure

The following 5m returns END one bar before each actual signal, and were known
by its receipt cutoff. Rank is favorable-direction percentile among 521 peers,
not a tradable threshold or a preregistered prediction.

| Trade | Actual close | Market median | Own return | Directional peer rank |
|---|---|---:|---:|---:|
| OGN Long | Profit lock | -0.0887% | +0.6711% | 99.23% |
| MINA Short | Profit lock | +0.0714% | -0.0588% | 79.65% |
| ZK Short | Stop | 0.0000% | -0.4918% | 98.85% |
| W Short | Stop | 0.0000% | -0.7075% | 99.42% |
| AERO Short | Stop | -0.1463% | -0.5076% | 96.35% |
| KAIA Long | Stop | -0.1463% | +0.0712% | 89.44% |
| LUMIA Long | Profit lock | -0.0083% | +0.1523% | 91.94% |

AERO's short was aligned with broad declines and still stopped. MINA's short
opposed a positive market median and closed through profit lock. OGN's long
also opposed broad declines and closed through profit lock. The losing ZK/W
were already among the strongest favorable-direction movers, overlapping OGN.
Therefore neither broad alignment nor favorable cross-sectional rank alone
separates this cohort. This is not proof of population equivalence or proof
that market context is useless. Seven selected trades cannot validate a new
filter; profit-lock labels are not hypothetical untouched 2R outcomes.

## Verification and consequence

Six local and same six Linux tests pass: known returns/rank, future receipt
and future-only symbol exclusion, conflict UNKNOWN, missing counts, outcome
independence/side mirror, and lagged measurement independence from signal prices.
The combined existing/new local suite has 22 passing tests. Computation uses
only frozen sources; outcome labels are attached after measurement.

No new gate is supported. The economical root remedy remains OPEN. Next inspect
the actual decision-time executable-market evidence: distinguish liquidity/cost
feasibility from directional persistence evidence. Do not retrofit market-alignment,
relative-strength or profit-lock thresholds to these seven observed results.
