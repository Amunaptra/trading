# CPC shared derivative capability V1

Date: 2026-09-08. LOCAL_IMPLEMENTED; no collector, runtime or exchange binding.
Authority: measurements only. Parent: ADR-CPC-DEMO-001.

## Ownership and exact meaning

The source adapter and derivative capability do not select a direction, place
orders or keep per-strategy raw copies. They are pure transforms for the shared
feature layer. Callers supply verified append-only source records and explicit
event/receipt cutoffs; functions do not authenticate a chain or invent receipt.

- OI input: existing BinanceUsdmOpenInterest5mV1; quantity sum_open_interest,
  not sum_open_interest_value. Preserve raw sample timestamp (currently named
  period_end_ms by ingestion). The field name is not proof of period closure.
- Select only timestamp modulo 900000 == 0. No rounding, averaging, filling or
  re-labeling 24 five-minute samples as a six-hour movement.
- Receipt after as_of is excluded BEFORE duplicates/conflicts; event after
  decision is excluded too. Equal duplicates retain earliest receipt then
  deterministic source ref. Visible conflicts/invalid identifiable keys are
  excluded and reported. No latest-wins guessing.
- Rejected identifiable on-grid keys remain in deterministic rejected_keys,
  including invalid-only keys. If a symbol's latest visible event is rejected,
  the affected capability is unavailable, not recalculated at an older event.
  Earlier rejected keys remain gaps, not a permanent veto of later valid events.
  Rejected-only symbols remain observable. OI off-grid rows are not candidates.
- Funding pure interchange contract: CPCFundingObservationV1 with symbol,
  actual settlement-event timestamp, received_at_ms, signed funding_rate and
  source_ref. This is NOT current/predicted next funding. No live capture
  implements this contract yet; adapting history must preserve actual receipt.
- Nonfinite/bool/overflow/underflow-to-zero values are rejected. Funding zero
  is valid; OI zero is not. Missing is never converted to zero.

## Calculation

OI change = log(quantity_t) - log(quantity_(t-6h)); both exact keys required.
Current oi_regular_6h also checks every one of the 25 samples in that span.
Z-score uses preceding 30 exact 15m slots, at least 20 defined six-hour changes,
population standard deviation; zero variance is unavailable. With complete,
nondegenerate data, 45 OI samples suffice (first-to-last span 11h). Funding
Z-score uses previous 30 actual settlement observations, at least 20, plus
the current observation. This does not imply a fixed funding cadence.

The offline code shifts OI by row count. The online capability intentionally
requires exact time pairs to prevent a gap from changing the economic horizon.
Parity is demonstrated for complete inputs only; gap behavior is a source
correctness rule, not claimed historical replay parity or a new PnL result.

Derived provenance includes source references and maximum receipt time of
dependencies (up to 55 OI / 31 funding observations), rather than only the
latest observation's receipt. Symbols are never mixed. Missing/conflicted
samples remain explicit diagnostics; scalar results alone do not certify
complete capture. These raw derivative scalars still need per-feature >=50
symbol cross-sectional ranking before cpc_demo_decision can consume them.

## Live source audit and decision still required

TrueNAS shared historical directories contain 525 OI and 525 funding symbol
directories. BTC sample max timestamps in the latest month files:
OI 2026-08-22T22:00Z; funding 2026-08-22T16:00Z. This is a BTC sample check,
not a full-universe freshness scan. Parquet schemas have no receipt timestamp.

Live shared 5m OI is public market and currently only BTC/ETH. Latest Collector
BTC 1h row is source=demo_rest_poll and lacks quote_volume, trade_count and
taker_buy_quote. Local REST and WebSocket normalization code also omits these
fields. Thus merely widening OI symbols does NOT complete CPC's input contract.

Recommended next source decision (NOT ACTIVATED): CPC price, taker flow, OI and
settled funding should all use a coherent public market source; execution stays
Binance Demo. Existing Collector demo data/UI is preserved and cannot silently
serve as public price/taker evidence. Public/demo price rebasing, cost/TTL and
source lineage need an explicit adapter contract before order submission.

The alternative is an all-demo data contract, but derivative availability and
comparability must be established first. Do not silently combine demo candles
with public OI or reuse stale historical snapshots as current data. Changing
CPC's decision-data environment needs explicit operator approval; the earlier
demo-only exception by itself did not settle this issue.

## Tests and deployment boundary

32 local tests PASS: 11 decision + 1 frozen-selection parity (40 synthetic
panels), 11 source normalization, 9 derivative tests. Direct derivative tests
reuse frozen pure feature functions on complete inputs. No new backtest.
No capture service, raw data, live config, exchange or unrelated project was
changed. To revert, remove only the new unbound capability and its tests.
