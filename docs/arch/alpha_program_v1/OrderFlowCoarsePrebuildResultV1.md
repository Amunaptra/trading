# Order-Flow Coarse Prebuild Result V1

Status: **REJECT_PREBUILD_ECONOMICS_NO_AGGTRADES_BACKFILL**  
Hypothesis: `HYP-ORDER-FLOW-PERSISTENCE-0004-V0`  
Partition: sealed Development `[2025-02-01, 2025-12-26)` only  
Runtime authority: `NONE`

## Data proof

The server already contained the required core-10 monthly 15m archives. The
audit verified 110/110 Development files against Binance official SHA-256
records and checked full calendar coverage, exact 15m cadence and the canonical
12-field schema. It wrote 110 normalized checksum sidecars without rewriting
the ZIP archives.

For the frozen aggregate OFI formula, kline fields are sufficient:

```text
aggressive_buy_quote  = taker_buy_quote_volume
aggressive_sell_quote = quote_volume - taker_buy_quote_volume
OFI15 = (buy - sell) / (buy + sell)
```

Therefore aggTrades would reproduce the same 15m aggregate numerator and
denominator for this frozen signal. It could expose other trade-level
mechanisms, but those are not authorized sibling specifications.

## Frozen result

| Metric | Result |
|---|---:|
| Non-overlapping episodes | 27,481 |
| Symbols with at least 75 episodes | 10/10 |
| Gross-positive symbols | 2/10 |
| Gross expectancy | -1.0924 bps |
| NET_BASE expectancy | -27.0961 bps |
| NET_STRESS expectancy | -40.0961 bps |
| NET_BASE whole-week bootstrap 95% lower bound | -28.2283 bps |
| Raw OFI future-return coefficient | -0.00033264 |
| OFI coefficient controlling current return | -0.00023278 |

Both the raw effect and the controlled coefficient have the opposite sign to
the pre-registered persistence thesis. Reversing the side after observing the
result is forbidden and would produce only approximately +1.0924 gross bps,
still far below the 26 bps frozen base cost.

## Decision

The frozen aggregate aggressor-flow persistence thesis is locally falsified for
this universe, horizon and Development window. No Validation or Holdout read is
allowed, and the 40.85 GiB aggTrades backfill is not justified for this frozen
formula.

This does not claim that every possible order-level microstructure mechanism is
false. Large-trade concentration, intensity, queue dynamics or cross-venue flow
would require a new economic hypothesis and operator-approved pre-outcome
contract; they cannot be mined as siblings of this observed result.

## Integrity

- Candidate spec SHA-256:
  `442b95587f4aa3e08163cbcd4bc9d66d79a547d29b10fa4bbbf892af5cbb4473`.
- Data audit payload SHA-256:
  `fa3c048b434a226b7c038b119e1eaf830f68a7c3804c59ad91a22887d00817e0`.
- Data audit file SHA-256:
  `5f548884f8e991637223749e3afb2ba95c3a50fdb4f0381e8d115e294f726a39`.
- Result payload SHA-256:
  `db4be019613800f3f18c05727d5d377871770ac2f94d1d4b934aa21d6bce981a`.
- Result file SHA-256:
  `bc7a565ce67239e837efd6c537c70f00a4e84b20ba96055aec1e5734deaa522f`.
- Payload recomputation: PASS.
- Episode overlap count: 0.
- Validation/Holdout read: false/false.

Collector, production Feature Engine, MarketContext, allocator, V4, services,
configuration and exchange state were unchanged. Rollback removes the isolated
audit/replay/tests/results and the 110 additive checksum sidecars; no runtime
restart is required.
