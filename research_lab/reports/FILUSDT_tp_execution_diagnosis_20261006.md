# FILUSDT TP execution diagnosis — 2026-10-06

Scope: read-only examination of TrueNAS 192.168.100.197 and authenticated Binance Futures Demo GET responses. No exchange writes, configuration changes, or service restarts.

## Finding

The TP triggered correctly but its MARKET buy filled at a much worse Demo executable price. The failure is target-price realization, not missing protection, V4 dispatch latency, or incorrect PnL arithmetic.

## Exchange evidence

- Natural entry: SHORT 83.8 FIL at 1.185600; entry order 338478976.
- TP algo 1000000230815219: TAKE_PROFIT_MARKET, BUY, reduceOnly=true, workingType=MARK_PRICE, priceProtect=false, triggerPrice=1.171100, FINISHED.
- TP triggerTime=1791278858056 (2026-10-06 09:27:38.056 UTC).
- Actual exit order 338484914: MARKET BUY, FILLED at 1.184000, quantity 83.8, exchange time=1791278858057. Trigger-to-fill timestamp difference: 1 ms.
- Demo aggregate trade 42554787: price 1.169500, buyer-maker=true (seller taker), time=1791278858057.
- Demo aggregate trade 42554788: price 1.184000, buyer-maker=false (buyer taker), time=1791278858057, trade IDs 68169698–68169699. Our authenticated exit trade ID is 68169698.
- Next Demo aggregate trade 42554789: seller-taker price 1.169500 at 1791278858151.
- Simultaneous seller- and buyer-taker executions differ by 0.0145 (~1.24% of the lower price). This directly documents severe two-sided execution-price divergence. Historical bid/ask/depth snapshots are unavailable, so this is not a measured historical quoted spread or proof of Binance's internal cause.
- Mainnet aggregate executions around the same instant were approximately 1.1672–1.1673. No mainnet account or orders were accessed.
- Stop algo 1000000230815210 at 1.193300 subsequently CANCELED; current account flat and runtime open orders zero.

## Financial reconciliation

- Target-price gross: (1.1856 - 1.1711) * 83.8 = 1.215100 USDT.
- Actual gross: (1.1856 - 1.1840) * 83.8 = 0.134080 USDT.
- Target-to-fill adverse difference: (1.1840 - 1.1711) * 83.8 = 1.081020 USDT, 89% of target gross.
- Actual commissions: entry 0.03974131 + exit 0.03968768 = 0.07942899 USDT.
- Actual net: 0.05465101 USDT. Target-price net with the same observed fee rate would be approximately 1.13610343 USDT, not guaranteed.

## Interpretation and limitations

MARK_PRICE selects the triggering reference; it does not fix the execution price. TAKE_PROFIT_MARKET subsequently executes a market order. The Demo buying side was substantially worse than contemporaneous selling executions. Entry-time spread checks do not guarantee exit-time liquidity. The configured priceProtect=false does not block mark/contract divergence; enabling it alone would not guarantee fill price and could delay protection activation.

Do not classify the result as achieving 2R merely because outcome=tp1: actual realized gross R is 0.207792, despite a trigger-price R of 1.883117. Trigger category, realized price, and net result must remain distinct.

Potential follow-up, not implemented: review Demo exit-quality metrics, retain current protective safety, and separately evaluate TP execution policy. A limit TP can bound price but introduces non-fill risk; do not silently replace market protection or change stop behavior.

Sources: signed Demo algoOrder/order/userTrades; public Demo/mainnet aggTrades and 1m mark/contract klines; canonical reservation ledger and closed-trade report. Binance API semantics: https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order
