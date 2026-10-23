# Lagged same-session perpetual screen — 2026-10-17

## Decision

Remain within the user-approved single-leg perpetual scope. This distinct source
has positive low-cost preliminary measurements, not a qualified replacement for
the current engine. No financial/runtime/source/config/order change was made.
The existing stop-loss root-remedy goal remains OPEN.

## Frozen experiment

Source author repository: https://github.com/wzf01195010-png/Crypto-day-night-effects
at commit `5693993e108f2b3668bd21b1dd36ae31f79d8fcd`.
BTC UTC08/20 sessions reverse the previous SAME session's direction; ETH UTC05
day reverses, UTC17 night is long. The local DAY/NIGHT transcription was caught
and corrected before economic measurement. This is not a paper/Kraken replay or
evidence that its in-sample policy search generalizes to Binance perpetuals.

Protocols: `LaggedSessionSourcePrebuildV1.md`, `LaggedSessionPriceScreenV1.md`
and `LaggedSessionOfficialReconciliationV1.md` under
`docs/arch/strategy_acquisition_v1/`.
March–April2026 old TRAIN only; all244 prescribed slots retained,242 measured
(121 per asset),2 exit beyond the frozen development window. No parameter grid,
side inversion, coin selection or retired holdout access. Scheduled hourly OPEN
entry/exit,12-hour fixed-quantity hold, close/reopen each interval. Prior direction
uses only closed same-session history, not the immediately preceding session.

## Results

Mean net percentage per measured interval, relative to entry notional:

| Cost per side | BTC lower–upper | ETH lower–upper |
| --- | --- | --- |
| 5 bp | +0.067280% to +0.068944% | +0.258020% |
| 10 bp | -0.032780% to -0.031116% | +0.157960% |
| 20 bp | -0.232899% to -0.231235% | -0.042160% |

At5bp/side BTC63/121 and ETH61/121 intervals positive. Funding uses observed
payments with trade-hour OPEN as settlement-Mark proxy; exact boundary payment
ownership is bounded by inclusion/omission, not optimistically assigned. Fees
apply to both entry and exit notional. These are not account ROI, compounded
returns, actual fills, Demo results or statistically independent trade counts.
Do not discard BTC or select ETH-only after seeing these outcomes.

## Provenance and verification

Initial bounded read:14 existing Parquet files,419102bytes,3792 hourly rows and
648 funding rows. Independent Decimal50 verification recomputed directions and
every cash component/scenario from raw inputs for all242 observations.

Official reconciliation verified14 existing Binance monthly ZIP archives against
published SHA-256 checksums, then replayed every slot. Exactly14 small checksum
CDN requests, zero ZIP downloads (232014 existing archive bytes), no trading API
or Collector requests. Zero direction, quality or exact component discrepancies.
Binance checksum documentation: https://github.com/binance/binance-public-data#checksum.

Official outputV1 inherited an old-cache label from the shared evaluator.
V2 corrects metadata only, retains V1, and changes no row/result. Exact settlement
Mark and execution receipts remain unverified. Final18 local/NAS tests passed;
financial pins unchanged. Tests establish implementation/provenance, not edge.

Packet: `data_lake/research/lagged_session_source_20261017_v1/`.
Final proof: `final_evidence_proof_v1.json`.
Official manifest SHA256:
`94ecef16c2ae64ea2d5a5ea9597dce94e1047e2f286ef4541407a31f63e8c214`.
Official corrected output SHA256:
`0842d44c03aa541651505112a7a75d00f88ff1d8478467211a6137454c6dd5d0`.
Independent verification links the cached output SHA256:
`c3e563e0acf3e756d03da61a0ea0e721d96dd73c8e780c9ac58b65e89fde4872`.

## Limits / next phase

Only two months; correlated sessions; historically inspected TRAIN; original
source policy was selected in-sample. No depth/slippage/delay, protective stop,
TP/profit-lock, liquidation or joint account-capital simulation. Do not call this
an executable protected strategy or a cure for the native five-minute entries.

Next phase must declare an independent time/data evaluation and strategy-owned
protection semantics BEFORE inspecting their outcomes. No fitting stops to this
already inspected positive cohort, no live binding, and no mainnet authority.
