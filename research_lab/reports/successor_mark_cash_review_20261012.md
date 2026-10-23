# Exact Demo MARK/owned Algo and current cash VWAP audit

## Current refresh: distinguish data representation from trade defects

At16:22:35UTC clean successor251closures net-37.00396991USDT;47after fixed204
net+11.09376815. Original204unchanged. Canonical527all-history fullDuckDB/JSON
parityOK; all-history net-40.41925418 is NOT clean successor net. Consumer
ACTIVE_DEMO/ordersenabledtrue with2filledreservations in that snapshot only.
No current exchange open-position/protection inventory audit claimed.

Initial refresh failed `new_owner_fill_mismatch`: LUMIA canonical entry
0.1137663897280966767371601208 vs order summary0.11376639. Exact executed quote
15.06267000 /qty132.4 explains the difference. This was an AUDIT comparison defect,
not evidence of wrong ownership or a losing trade. Cold audit helpers now verify
executed quote/quantity and explicitly distinguish exactcashVWAP from quantized
order summary; only source-defined decimal round/down representations accepted,
no tuned absolute/relative epsilon. Wrong quantity/quote/price still rejected.
Existing canonical rows, source plans, fills and live trading code NOT changed.

Five signed DemoGETs independently confirm LUMIA entry MARKETorig875.6, executed
132.4,statusEXPIRED; exitFILLED132.4. Fill quantities/quote cash match orders,
exact canonicalVWAP, gross/fee/net0.29375285USDT and ownedTPAlgo child reconcile.
Partial positive fill plus terminal EXPIRED is NOT an unfilled entry or an open
875.6-unit position. Stop/TP size follows actual executed quantity. No remaining
entry order/lifecycle leak established in this exact case; not a universal audit.

## Six-after212 stop/price ambiguity resolved to the supported scope

Six anonymous Demo1mMARK GETs and six signed owned-exit AlgoGETs: all200/complete,
all exactsymbol/clientID/actualOrderID/reduceOnly/quantity joins. All AlgoFINISHED,
STOP_MARKET/MARK_PRICE. Long ERA/LSK/TIA used their ORIGINAL submitted stops;
short CKB/PLUME/BAT used moved profitlock stops. Trigger minutes' MARKOHLC are
compatible with EVERY actual trigger. Exact tick-level MARK path is unavailable;
the Algo API supplies authenticated trigger times, not recovered subminute ticks.

Long initial-stop creation after fill:ERA1259ms,LSK1313ms,TIA1318ms. Their stops
occurred later, not during an unprotected initial-submit gap. TIAtrigger.5726
sameinitialstop; exit.5733 is favorable contractexecution relative to MARKtrigger,
not evidence a profitlock moved its stop. ERA trigger.0746 (normalizedraw.07452),
exit.0745; LSKtrigger/exit.2229. No missing/wrong-owned-stop cause verified.

Matched publicLAST/MARK close points INSIDE the trade and BEFORE actual trigger:

| Case | PublicR | MARKR |
|---|---:|---:|
| ERA long | -.681818 | -.625432 |
| LSK long | -.735294 | -.588235 |
| TIA long | -.901639 | -.775570 |
| CKB short | +1.572034 | +1.561653 |
| PLUME short | +.679245 | +.716981 |
| BAT short | +.174129 | +.278609 |

Both price bases show adverse moves for three stopped longs at those aligned
points. Thus 'profitable public source but Demo alone broke it' is not supported.
This does not prove unique source-loss causation or no Demo contribution.
CKBpublic+1.572R vs actualgross+.847R was a DIFFERENT-clock comparison, not
.725R execution slippage. Same-clock MARK+1.562R nearly agrees withpublic; later
price retracement triggered its ownedprofitlock. Do not alterPL/TP fromthatgap.

Economic source remedy remains OPEN. Current47-positive delta does not establish
sustainable edge, and inspected historical source prototypes remain unqualified.
Neither another execution guard nor cash-precision repair is claimed as a new
profitable entry model. Preserve original losers/winners and exact price bases.

## Verification, requests, operational boundary

11tests PASS Windows/NAS: cashrepresentation/partialpositivefill, real wrongcash/
qty/price rejection, old204identity/net/drift controls, correct initialvsPLstop,
ownedchild/quantity/basis conflicts, missingMARK/publicvariants. Complete parsed
local and NAS MARKreconciliation and currentcashrefresh results equal (allpins).
MARK-result450adf785b50731af31ece7360977110e3e901519dff267a6d86e568d3d61599.
Cash-result8fc9b4a8ca88ea25d296c56fff7214743a25f7a388f07f7dc5fdcccaa3df89ff.
LUMIA-audit73a3c1d237da79582416c441e26f81472b9d9b9438a13328c9fdc9a299a83718.

Binance skill auth/Futures rules read; CLI unavailable on NAS, existing Demo
transports used instead, no install/profile/key change. One HOST anonymous MARK
attempt failedDNSbeforeHTTP/no artifact; retry used existing manager's network
context, no DNS/service patch. Actualsuccessful requests6anonymous+11signed=17;
totalattempts18including failedhost. No mainnet, exchange/runtimedata writes,
Collector/V4/config/service/financial rule edits, restarts or other-project edits.
Audit helper changes local/stage/coldpacket only, NOT live financial imports.
Cold mark_cash_pack_v1; firstsectionopsmerge timestampbackup. GoalACTIVE.
