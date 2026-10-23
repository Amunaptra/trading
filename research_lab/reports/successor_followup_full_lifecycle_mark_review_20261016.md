# Full owned-lifetime Mark bounds: ten stop losses did not reach initial locks

## Finding and scope

This is the frozen 16-closure delta captured October14 22:54UTC, NOT every trade
closed by today. All16 are retained:10stops/4profit-lock/2TP. For each position,
one anonymous Demo Mark1m request spans the entire owned interval, including
the FULL partially-owned entry and exit minutes. All16 requests succeeded;948
minute rows across overlapping owned intervals (not independent market samples)
are retained and
every expected minute is present. No interpolation, new feed, retry, signed
account request or order write.

All TEN stop positions have a complete-minute favorable cash upper bound below
BOTH existing initial activation paths. Thus sparse local peak tracking is not
hiding a threshold contact in this server-recorded Mark history. This is
stronger than the earlier first-minute-only check on five other closures.
It does not authenticate every internal exchange tick, prove software latency,
simulate a tighter exit or validate the entry model.

| Stop position | Conservative favorable cash upper bound USDT | First activation cash floor USDT |
|---|---:|---:|
| BLUR long | 1.25996000 | 1.28 |
| AVAX long | 0.32000000 | 0.912000 |
| LUMIA short | 0.834889920 | 1.28 |
| BR short | 0.1114400000000000000000000046 | 0.9289919999999999999999999945 |
| LSK short | 0.00262880 | 1.01779200 |
| MINA short | 0.03983616 | 0.902880000 |
| RSR short | -0.01033040 | 1.28 |
| DASH long | 0.07782576459 | 0.9252240 |
| ZAMA long | 0.14650000 | 1.177860000 |
| RLC short | -0.014208404 | 1.0547040 |

Negative upper bounds are NOT rounded to break-even. They mean even this
over-inclusive historical Mark envelope stayed below the recorded entry price.
Not a claim that the executable bid/ask or trade-price path was identical.

BLUR is the closest case. Ignoring the declared .08USDT fee buffer would create
a false ambiguity against the USD1.20 trigger. Actual current USD activation
uses1.20+.08=1.28gross. Its hard1.20R path requires still more cash. No threshold
was lowered to fit that result. Six winner controls retain threshold-reaching
envelopes; a contact alone is never labelled proof of a missed stop update.

## Contract and identity

Pinned live settings SHA256:
a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690.
Plan timeframe5m, successor engine, BE-after-TP disabled. No5m staged-R tier;
USDT profile uses existing defaults, not1h tier transplantation. Bound floor is
min(1.20USD+.08buffer, 1.20 x original-plan stop risk at actual entry quantity).
The result concerns these two initial activation paths, not a universal proof
of every V4 execution behavior or a new protection design.

Every source cash row matches the frozen canonical row. Candidate, symbol,
entry/exit clocks, complete contiguous minute grids and positive OHLC geometry
are checked. Entry quantity/cumQuote/average identity uses the existing verifier.
BR has an exact cash VWAP distinct from its quantized order-average string;
both valid representations are conservatively bounded, without an epsilon or
changing an execution price. Canonical fees/funding are not newly exchange-audited.

Exact source SHA aa9177e6df77a4547bf6b2b2b950925fab7bae6536ee60e814954fccddd5ece9.
Mark capture SHA 668fb6b9fa71b746cd388901c9ad549f2d87b4d848b50555876f6d64a82db59b.
Owned-peak capture SHA 6ae941bdee1bbd194a465744823b4f19baa16168af5748d29034fd7966f6c0fe.
Cross-links to source and cash snapshot are verified. The collector uses the
existing bounded Demo DNS HTTP adapter; CLI help was inspected, not falsely
reported as the data source. No credentials were used. Initial local analyzer
attempt rejected BR's quantized average; the existing executed-cash identity
contract resolved that representation issue. This was an audit-harness fix,
not evidence of a live financial-price error.

## Verification and current-state boundary

11tests pass on Windows and NAS, no skips: complete cohort/outcome preservation,
bounded16anonymous requests, stop-on429/no retry, missing-minute refusal,
corrupted cash/profile rejection, exact equality remains ambiguous, and old
first-minute geometry tests. Full parsed local/NAS v2analysis objects match.
Preliminary local v1preceded the additional settings-hash metadata and is not
the sealed final analysis. Helper implementations changed; live source did not.

At October15 21:01:01UTC a SEPARATE bounded live canonical read showed514eligible
successor closures, stored net-80.77760266USDT, projection updated21:00:40UTC,
latest close20:59:11UTC, parity true. This is58more records/net-3.51760934 versus
the frozen456group; it is NOT a fully joined cash-delta/fee/exchange audit and
is not included in the16-Mark result. Native source stillc9b35268...1690224;
settings still match the full hash above. The count/net differences are
aggregate snapshot differences, not a proof that every prior row is unchanged.

## Consequence

Do not lower PL activation, widen stops, rename routes, add body/regime/age
gates or assume missed profit-locks cure these ten losses. The source admits
cross/reclaim geometry without a validated continuation advantage. Existing
unused-movement/volume ablations already establish field consumption; repeating
them is not new progress and merely adding unused indicators is not a remedy.
The actual source-level economic correction remains OPEN. This packet excludes
a management explanation; it does not implement or claim a profitable replacement.

No Collector/live source/settings/service/order change. Only cold evidence,
helper code, report and backed-up ops notes are retained. Research artifacts
are not imported into the hot decision path.
