# ADR-CPC-DATA-002 — Public decision data, demo execution

Date: 2026-09-08. ACCEPTED: operator answered `evet` to the explicit source
decision, then requested continuation. Parent: ADR-CPC-DEMO-001.

CPC price, quote volume, trade count, taker flow, quantity open interest and
settled funding use Binance USD-M PUBLIC market data consistently. Execution
remains Binance Futures DEMO, never a public/mainnet trading endpoint. Existing
demo Collector configuration/UI and other NAS projects are unchanged.

This resolves source-environment approval only. It does not promote the old
FALSIFIED_VALIDATION, change CPC thresholds, authorize real money, settle the
pending risk/TTL/rebasing card, or authorize CPC order submission before its
adapter and protection chain are implemented and verified.

## Shared ownership and implementation boundary

- Extend shared ingestion, not private CPC raw storage. Public closed 1h
  candles/funding settlement observations are currently missing and justify
  a separate shared public source service. Never relabel demo bars as public.
- Existing shared five-minute OI owner remains the sole writer of
  data_lake/market_state/binance_usdm/open_interest_5m. Its liquidation scope
  stays BTC/ETH; separate optional OI scope can cover the public universe.
- New shared roots: data_lake/market_state/binance_usdm/closed_klines_1h and
  data_lake/market_state/binance_usdm/funding_settlements. Partition by actual
  receipt UTC day and symbol. Durable records retain event time, real receipt,
  endpoint, payload/reference and hash lineage. Derived snapshots/cache are
  separate and bounded. No second OI writer and no per-strategy raw copies.
- Public exchange-info membership is observed now, not retroactive listing
  truth. Frozen CPC 2160 completed 1h bars and per-feature >=50 observations
  remain requirements; collection scope is not certified eligible membership.
- REST history fetched now can warm up decisions evaluated after that receipt.
  Never backdate receipt or issue historical candidate orders. A missing source
  remains unavailable, never neutral or an invented price/funding value.
- Public/demo price translation, measured costs and freshness are explicit
  future execution-adapter work, not reuse of public historical fill prices.

## Contract for initial shared public candle/funding ingestion

`BinanceUsdmClosedKline1hV1`: symbol, timeframe=1h, open_time, close_time
(Binance inclusive millisecond), open/high/low/close, volume, quote_volume,
trade_count, taker_buy_base, taker_buy_quote, closed=true, source environment,
requested_at_ms, received_at_ms, source_ref and raw_payload. Only complete
rows with valid nonnegative volume and coherent OHLC/time keys are admitted.

`CPCFundingObservationV1` interchange retains symbol, actual fundingTime as
timestamp, signed funding_rate (zero valid), received_at_ms, source_ref,
market_environment=binance_usdm_public, endpoint and raw_payload. Use actual
settled rates only; predicted/estimated rate types are not settlements.

Historical frozen ATR14 is simple mean TR, not shared Wilder ATR. It needs
a distinct capability version. Rank formulas/winsorization/minimum counts
remain pinned to the frozen CPC source, with receipt-aware input selection.

## Rollout, bounds, rollback

First pure contracts/tests; then bounded public capture with timeout,
rate-limit backoff and one-writer lock. Bootstrap is resumable, rate limited,
and explicitly reported as incomplete until all required input coverage is
present. No financial risk settings are copied from local V4 configuration.
Before live deployment back up changed files and verify hashes, run relevant
tests in the existing runtime image, start only the scoped optional service.
If OI-owner extension is deployed, restart only that sidecar and report the
real coverage gap. Rollback disables only the new source/extension, restores
old code/config, preserves raw evidence and keeps V4 protection running.

Official API reference checked 2026-09-08:
https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data

Signature: CPC_PUBLIC_DATA_DEMO_EXECUTION_APPROVED_20260908
