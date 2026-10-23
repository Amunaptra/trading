# Old research Short return corrected; not a cure for current stops

## Root defect and scope

The old compression/reclaim exploratory script computes Short percentage return
as entry/exit-1. For fixed quantity in a linear USDT-M contract, price cash PnL
divided by entry notional is (entry-exit)/entry. This is not margin ROI or an
inverse-contract payoff. Entry100,exit90 is+10%, not+11.111%; exit110 is-10%,
not-9.091%. The old formula is optimistic for both winning and losing Shorts.

For legacy fractional return g=entry/exit-1>-1, corrected linear return is
g/(1+g), so legacy minus corrected is g*g/(1+g)>=0. Correcting this error cannot
raise a Short result. It does NOT explain why a profitable linear strategy was
rejected, nor why the current live source selected its losing entries.

## Change, ownership and immutable history

Local research_lab/scripts/evaluate_compression_reclaim_v1.py now uses a tested
fixed-quantity linear return helper for BOTH directions. Outcomes retain modeled
exit reference and explicit LINEAR_USDT_M_FIXED_QUANTITY_ENTRY_NOTIONAL_V1 role;
new CLI reports carry schema compression_reclaim_v1_exploratory_replay_linear_v1_1.
Existing output paths are refused before replay. Stop/target selection, entry
drag0.13%, remaining cost0.26%, horizons, symbol/split rules remain unchanged.
This is arithmetic repair, not source threshold optimization or strategy reopening.

Original source preimage SHA94d476dacf24e34ba664d6e0f506666b79b14395ba22e0d1cb53df14c6b1880f.
Corrected local source SHA4c43c596c69a4b91d800cb58d3a755595721daca54abf13e83c242c6d57d8c66.
Original report remains byte-unchanged:
cf6dfc9aa90ecd1295ea33b2f877a9f6d7d4e0a775fbfb4f094550515b69fffd.

The script is ABSENT at the current TrueNAS production root; its correction was
tested in /tmp only, not installed into any live import path. Do not describe this
as a live engine fix or restart a retired research/strategy service.

## Reconciliation without another price backtest

All original1348events/4044target outcomes remain. Retained stop/target geometry
reproduces their original price returns before correction. Horizon exits were
not stored as raw prices; their corrections use the algebraic transform of the
stored rounded return, explicitly labelled, not claimed recovered exchange prices.
No raw historical archive scan or new market download was needed.

| Frozen split,2R target | n | Old mean net % | Corrected mean net % |
|---|---:|---:|---:|
| Train | 796 | -0.34565021 | -0.35608769 |
| Validation | 309 | -0.34635533 | -0.35455229 |
| Audit | 243 | -0.31754134 | -0.32276804 |

All nine split/target groups retain negative gross AND net means. This does not
revive compression/reclaim or furnish a profitable replacement. Existing declared
cost scenarios remain scenarios, not measured current Demo execution cost.
Source code search found no identical reciprocal-Short expression in the inspected
current successor tools or benchmark engines. That search is not an all-code audit.

## Verification, rollback and remaining work

9local/9NAS manager-image tests PASS. They check fixed-quantity cash identities,
side symmetry, invalid values, actual _outcome Short stop/target paths, Long
same-bar stop priority, all1348events/9groups conservation, immutable input and
tampered geometry refusal. NAS/local complete reconciliation objects match.
Pure stdlib reconciliation also runs on NAS host. Tests are accounting evidence,
not economic strategy qualification.

Cold pack:data_lake/research/compression_linear_return_correction_20261017_v1.
No production engine/V4/settings/activation/Collector/service/order change.
No exchange requests. Restoring only the shown local arithmetic/schema hunks
returns the known defect; do not overwrite original reports or restore a live
ledger. Research rollback does not constitute an economic improvement.

Separate holding check: in the existing frozen357delta the longest closed trade
is12.247535hours. The successor24h candle outcome window explicitly does NOT
promise join+24h lifecycle liquidation. The legacy CPC fixed_single_2r_24h_v1
handler must not be silently applied to successor. No new time-exit introduced.
The original economic root-remedy objective remains OPEN.
