# Actual pre-entry response and source / plan / fill geometry

Frozen ten actual post-flow entries from the 2026-10-12 21:43:28 UTC cash
snapshot: seven stops, one profit-lock exit, two TP exits, net -2.38104099 USDT.
This is not current exchange state or a representative independent sample.
Original input packet: 210496 bytes, SHA256
614169f7e399debbf2a074e3abeaf369fcf89746b296db419ca09b74fe320396.
Previously-certified forward spans (281363731 bytes) rehashed; selected original
record hashes checked. Previous chain proof reused, no new head/genesis proof.
Future inspection can use compact original archives without journal rereading.

ALL30 last-three pre-entry price/activity measurements replayed from preserved
raw inputs; all ten source IDs, original geometry, cash identity and causal clocks
verified. Four pure tests PASS on Windows and NAS; full verifier output exact.

Six of seven stops had last-5m pressure aligned with direction. STRK short stop
body/range .610 versus later STRK short TP .177. RVN short stop .857 body/range
and .444 pressure versus GTC short TP .302 and .011. STRK stop and GTC TP have
near-identical price-step-per-million-traded-quote (42.59/42.68 bps). This is
realized response per traded quote, NOT causal impact or book liquidity.
RVN short stop has DOWN/TRENDING confidence .9477; GTC short TP UP/TRENDING .75.
Neither stronger response, aligned pressure nor hard HTF admission is a cure.

SignalPlanV2 copies current_geometry.entry_vwap and retains original stop/target.
Source-to-Public-plan includes movement/spread/VWAP; Public-plan-to-Demo-fill
mixes venue/basis and execution timing. Neither is pure measured slippage.
Verifier uses exact cumQuote/executedQty, preserving rounded cash avgPrice.
Quantized recorded TP and original unquantized stop are separately labeled.
Three stops have adverse plan-to-fill, three favorable, one zero; both TP exits
also adverse. Entry deterioration does not explain the complete loss sample.
At-fill gross TP/original-stop ratios 1.7763–2.2571 exclude costs/exit fills.
Historical protection ACKs are NOT current exchange protection or fill proof.

Net-target R is payoff conditional on hitting TP, NOT expectancy or calibrated
P(TP). The economic source problem remains: crossing/geometry/strong flow do
not establish continuation probability. A different pre-entry continuation/path
forecast needs disjoint unseen outcomes, original SL/TP paths, costs, unknowns
and unselected controls. Ten selected actual trades cannot train and validate it.
Do not retune failed ridge/impact probes or promote pressure/body/confidence gates.
No Collector, V4, financial rule, settings, services or order changes. Cure OPEN.
