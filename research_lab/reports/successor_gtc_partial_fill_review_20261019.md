# New small winner: GTC IOC partial fill — 19 October 2026

Read-only heartbeat02:15UTC, capture02:15:50UTC (05:15:50Europe/Bucharest).
No new stop or execution incident. One new natural profit-lock close GTCUSDT
candidate17e81fa5aa2f0c6411369f887f6b3c5cad27f81325cee9c7708d0d7c07a84e47.

## New risk/exit mathematics evidence, not a blanket explanation of old small wins

The entry requested372.1units at.2674,99.49954USDT near the100notional ceiling.
IOC entry267442168 expired the unfilled remainder, but executed19units/.2674,
5.0806USDT (5.106% of requested quantity). EXPIRED does NOT mean zero fill.
This is a real partial-fill trade, not a discarded/failed no-entry candidate.
The owner records and actual signed exchange response preserve that distinction.

Original SL.26005 implies actual filled risk19*(.2674-.26005)=.13965USDT,
not planned372.1*(.2674-.26005)=2.734935USDT. Original reservation may retain
its prefill cap/history; do not use that as realized stop risk or infer a capital
leak from historical metadata. All retained protection legs cover actual19units,
not372.1. Actual exit quantity totals19. Owned profit-lock child cash/trigger and
original quote clock verified: source-close-to-entry8.145s, quote882ms atclaim,
1184ms atfill. Gross.1064-fees.00410703=net.10229297USDT excluding funding.

Therefore this NEW10-cent winner is principally small because actual position
size was5.08USDT, not100USDT; it does not prove the target was configured to earn
10cents on100USDT. Do NOT generalize this to old STRK/RSR70-cent closes, whose
different management branches were already examined separately.

IOC partial fills do not identify their own unique market-microstructure cause.
No new orderbook/depth request or attempt to refill the remainder is authorized
or performed. Raising the IOC band/forcing100USDT could increase adverse entry
and risk; no such change follows. Future risk/exit comparisons must use actual
filled notional, fill fraction and actual original-stop risk, not only requested
maxima. Partial fills are retained in total results, not removed to beautify
average dollar wins. Net here is about.733actualinitialR, not accountROI.

## Runtime/evidence status, limits and pending permission

Actual consumerPID1326408/epoch1792359975687 fresh373ms ACTIVE_DEMO/ordersON;
canonical parityOK. Now67CLOSED/4FILLED/7EXPIRED_UNSENT/1ZERO_FILL/
1ACCOUNT_RESET_UNRESOLVED. Previous66closed payloads not reread, preserved by
reference; old winners/open/unknown incidents untouched. No whole-cohort or edge
success claim before sealed18–25October/report26OctoberUTC.

Recorder2,512,329written,queue0,currenterrorNULL but cumulativewriter_errors3
(was1), so two further recovered errors; actual causes remain unknown. Previously
reported last-error-history defect still awaits human approval; no production
repair or repeated approval prompt. Do not say "no errors" from currentNULL.
Journal1,572,498,246bytes in96segments of2,147,483,648quota,73.2% used; free disk
~9.1TB, so this is recording quota, not NAS capacity. At quota, recording will
declare failure without deleting evidence or gating trades. No quota/config/
archive/restart change performed. Continue recording-health monitoring.

Existing cash/source verification plus2new frozen partial-fill tests PASS;
not profitability tests. Nextdelta /tmp/successor_post_clock_epoch_20261017/
heartbeat_20261019T0215_v1.json SHA
0a7fd5038b5bd20c035cb5ace3a04d8778651552eee477b05f5c9b3aa6c7716f.
Packet successor_risk_exit_math_20261019_v1; analysis sameprefix_analysis_v1.
No new Binance request, production code/config/order/service change, restart,
entry disable or threshold optimization. Main goal unfinished.
