# Retained terminal evidence: cash decomposition (2026-10-18)

## Finding

The recent retained-evidence diagnostic does NOT support attributing all losses
to adverse exit fills or late protective execution. Across six reconciled closes,
entry-to-trigger reference contribution is already negative. Fill differences and
fees worsen it. This is not a unique economic root cause or a profitable remedy.

Frozen read-only capture: `data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1800_v1.json`.
SHA256: `a3e232493051758d22137275db2591723f61366edb4729548ee1a7015bb2c7fa`.
Capture 18:00:24 UTC: actual consumer PID1264621, same epoch1792325588578;
fresh canonical parity/pins verified; no new closure after reset acceptance.

## Fixed diagnostic population

All actual entries since the first terminal-retention consumer epoch
1792322168390: seven entries, six reconciled closes and one wallet-reset unknown.
No selection on win/loss. Three winning closes are retained alongside three stops.
ZK remains ACCOUNT_RESET_UNRESOLVED with cash NULL, not a zero return.
This is not the complete source-opportunity denominator or the sealed prospective
economic sample. Whole seven-entry cohort net remains NULL.

## Exact identity, USDT excluding funding

Let s be +1 for long, -1 for short; q is conserved exit quantity.

`reference = s * (sum(trigger_price*q) - entry_cumQuote)`

`fill_difference = s * (sum(exit_cumQuote) - sum(trigger_price*q))`

`net = reference + fill_difference - commission`

Reference is an accounting decomposition, NOT an executable no-slippage
counterfactual, backtest, or promise that fills at trigger were possible.

| Close | Reference | Fill difference | Commission | Actual net |
|---|---:|---:|---:|---:|
| STRK short stop | -0.96912000 | 0 | 0.09949632 | -1.06861632 |
| RLC long profit lock | +0.83904000 | 0 | 0.08002343 | +0.75901657 |
| APR long profit lock | +1.34925000 | -0.23130000 | 0.09893856 | +1.01901144 |
| INJ short target | +1.22400000 | -0.01200000 | 0.07886880 | +1.13313120 |
| GTC short stop | -1.36990000 | +0.07828000 | 0.07939157 | -1.37101157 |
| ZEREBRO long stop | -2.87784000 | -0.68520000 | 0.09748110 | -3.66052110 |
| Six closed subtotal | -1.80457000 | -0.85022000 | 0.53419978 | -3.18898978 |

Three stops: reference -5.21686000, fill difference -0.60692000,
commission 0.27636899, net -6.10014899.
Three positive closes: reference +3.41229000, fill difference -0.24330000,
commission 0.25783079, net +2.91115921.
GTC's fill was favorable relative to trigger; it must not be called adverse slippage.

## Evidence checks and limits

Exact source owner/entry/canonical cash identity, full exit-quantity conservation,
recorded protection/Algo/child identity, trigger price, FINISHED status, MARK_PRICE,
and trigger <= child <= local observation clocks are checked. Saved actualPrice
must match the child fill. STRK's earlier whitelist lacks actualPrice; its child
fill is verified, and missing full-response coverage remains explicitly false.
Trigger-to-child observed timestamps are 0-6ms; same-ms is timestamp resolution,
not physical zero latency. Local observation delay is not exchange execution delay.
These checks do not establish entry optimality, economic edge, or future safety.

Reproduction: `python -m unittest tools.test_retained_terminal_cash_20261018 -v`.
Ten tests pass: exact cash and winners, unknown retention, old-body absence,
wrong owner, modified trigger/actual price, impossible clock, missing terminal,
duplicate owner, and audit error refusal. Initial test fixture selected an older
same-symbol closure; corrected to the fixed epoch before all ten passed.
Pure reader: `tools/decompose_retained_terminal_cash_20261018.py`.
Pinned output: `data_lake/research/successor_retained_terminal_cash_20261018_v1/analysis_v1.json`.
Output creation is exclusive; do not overwrite/rerun main over an existing packet.

## Operational boundary / next step

No runtime code/config, financial policy, gate, order, restart or new exchange
request in this diagnostic; only local cold tooling/report files. No operational
backup/rollback needed for these additive local artifacts. Production reset repair
and its backup/rollback are separately documented in
`successor_demo_wallet_reset_reconciliation_20261018.md`.
No new daemon, raw archive replay or threshold optimization. Preserve all outcomes
and continue the existing fixed-policy 18-25 October entry window, reporting
26 October UTC. Neither economic goal nor evidence collection is complete.
