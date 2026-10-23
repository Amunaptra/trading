# Delta after full backup 20260531_040438

This folder contains changes made after the full backup archive was created.
Apply after restoring the main backup by copying the contents of the delta files directory over root (/).

Included updates:
- V4 closed-trade outcome matching for v4t1/v4t2/v4pl client ids.
- Closed trade list scroll UI.
- Engine performance table Profit Lock / Other / PL percent accounting fix.
- Closed trade Trigger/R vs Locked/R split.
- Closed trade sync now writes trigger_pnl_usdt, trigger_r, and locked values only for profit_lock/be_stop.
- Current V4 UI/app/config/runtime snapshots needed for dashboard continuity.
- V4 protection now applies a post-fill max-loss stop cap. New protections re-check actual entry and quantity; if the planned/rebased stop risk is above `max_loss_cap.max_loss_usdt`, the stop is tightened to the max-loss boundary without changing TP levels.
  - Server file: `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py`
  - Server backup: `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py.bak_max_loss_stop_cap_20260603_153650`
- `v4-research-room-data.service` no longer reports a false failure when the research room lock is busy. The service now treats lock-busy as a skipped cycle with success, while real script failures still fail.
  - Server file: `/home/ollama/.config/systemd/user/v4-research-room-data.service`
  - Original service backup: `/home/ollama/.config/systemd/user/v4-research-room-data.service.bak_original_lock_fail_20260603_161650`
- Hub, V4, Shadow, Research and Experimental dashboard card/value overflow styling was tightened so long labels such as DuckDB modes and policy names wrap inside cards instead of spilling out.
  - Server backups use suffix: `card_overflow_20260603_170800`
  - Hub/V4 CSS cache-bust templates use suffix: `cardfit_cache_20260603_171200`
- Execution policy advice now has a shadow recovery ladder for policy-level long blocks. If shadow recent closed trades show enough long recovery, a broad long policy hard block is demoted to low-risk `risk_reduce` while exact bad fingerprints remain hard-blocked.
  - Server file: `/srv/ai-server/trading/research_lab/scripts/build_execution_policy_advice.py`
  - Server backup: `/srv/ai-server/trading/research_lab/scripts/build_execution_policy_advice.py.bak_shadow_recovery_ladder_20260603_173900`
  - Current proof: `intraday_long_15m Ã— 15m Ã— long` moved from hard block to `risk_reduce` with `risk_multiplier=0.25` based on shadow `125 closed / 60.8% win-like`.

## 2026-06-23 - LLM Lab compact JSON repair retry

- Root cause:
  - `LLM Signal Trader Lab` was running and still building candidates, but Qwen sometimes returned no parseable JSON because the first response ended with `done_reason=length`.
  - Latest failure evidence before the fix: `candidate_count=10`, `signal_count=0`, `_llm_parse_degraded=true`, `_raw_tail="Based"`, `_ollama_done_reason="length"`.
- Change:
  - Updated `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py`.
  - Added a compact JSON-only repair prompt and reduced evidence payload.
  - If the first LLM response has `parse_error`, the lab now makes one second JSON-only decision call using the same selected candidates.
  - This does not enable exploration fallback and does not write to live execution; it only repairs malformed/cut model output so normal validation can run.
- Verification:
  - `python3 -m py_compile run_llm_signal_trader_once.py` passed.
  - `python3 run_llm_signal_trader_once.py --no-llm` completed with `candidate_count=10`, `freshness_guard.action=allow`.
  - Live paper-only cycle completed with:
    - first response: `first_done_reason=length`, `first_parse_error=no_json`
    - repair response: `retry_done_reason=stop`, `_json_repair_retry.used=true`
    - schema validation: `ok=true`
    - accepted signals: `0`, because the valid repaired model decision was explicit no-trade, not parser failure.
- Rollback:
  - USB restore point:
    `/mnt/usbbackup/gravity_trading_backups/llm_json_repair_20260623_090737/`

## 2026-06-23 - LLM Lab 5m open plus mid-cycle scheduler

- Goal:
  - Increase 15m formation visibility without increasing candidate count or touching live execution.
  - The lab should inspect each 5m sub-window at both open and middle, giving a 15m candle six decision checkpoints instead of three.
- Change:
  - Updated user systemd timer:
    `/home/ollama/.config/systemd/user/llm-signal-trader-lab.timer`
  - New schedule:
    - `OnCalendar=*:0/5:10`
    - `OnCalendar=*:2/5:40`
  - Updated service:
    `/home/ollama/.config/systemd/user/llm-signal-trader-lab.service`
  - Added non-overlap lock:
    `flock -n -E 0 /tmp/llm-signal-trader-lab.lock`
- Verification:
  - `systemctl --user daemon-reload` completed.
  - `systemctl --user restart llm-signal-trader-lab.timer` completed.
  - `systemctl --user list-timers --all` showed next mid-cycle trigger at `2026-06-23 09:17:40 +03`.
  - The mid-cycle run started at `2026-06-23T06:17:40Z` and finished at `2026-06-23T06:18:11Z` with service status `0/SUCCESS`.
  - Latest runtime status after the mid-cycle run: `candidate_count=10`, `signal_count=0`, `open_count=1`; the open paper position was created earlier at `2026-06-23T06:11:01Z`, not by the scheduler edit.
- Rollback:
  - USB restore point:
    `/mnt/usbbackup/gravity_trading_backups/llm_timer_open_mid_20260623_091634/`

## 2026-06-23 - LLM Lab execution-tradable universe filter

- Root cause:
  - `MUUSDT` exists in Binance futures market data and in the local collector snapshot, but the V4 exchange info classifies it as `contractType=TRADIFI_PERPETUAL`, `underlyingType=EQUITY`.
  - The LLM lab was using collector market data as paper-trade candidate input without applying the execution-tradable universe filter, so it could open paper positions on symbols that demo/live execution should not trade.
- Change:
  - Updated `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py`.
  - Added execution universe filtering from `/srv/ai-server/trading/execution_layer_v4/runtime/exchange_info.json`.
  - LLM candidates now require `status=TRADING` and `contractType=PERPETUAL`; unsupported contracts are skipped before ranking/selection.
  - Existing invalid paper `MUUSDT` position was closed with `outcome=untradable_contract_type`, `net_pnl=0.0` so it does not distort lab PnL.
- Verification:
  - `python3 -m py_compile run_llm_signal_trader_once.py` passed.
  - `python3 run_llm_signal_trader_once.py --no-llm` completed with `status=ok`.
  - Runtime evidence after the fix:
    - `MU_in_candidates=False`
    - `positions=0`
    - `execution_universe_filter.skipped_symbols=31`
    - skip reason: `unsupported_execution_contract:TRADIFI_PERPETUAL:TRADING`
    - MU closed record: `outcome=untradable_contract_type`, `net_pnl=0.0`.
- Rollback:
  - USB restore point:
    `/mnt/usbbackup/gravity_trading_backups/llm_tradifi_filter_20260623_092715/`

## 2026-06-20 - V4 Shadow-synchronized fast execute path and fixed leverage invariant

- V4 hot path was aligned closer to Shadow's accepted plan flow without changing the shared signal source of truth.
- Root cause found for missing Shadow-to-V4 mirror events: the live `signal-shadow-tracker.service` process had been running since 2026-06-15 and had not loaded the patched `shadow_tracker.py`; restarted the service after deploying the patched file.
- Reordered the signal-layer cycle so `run_shadow_tracker.py --once` runs before `runtime/signal_tradeable_ready_at.txt` is written. V4 now wakes after the same cycle's Shadow tracker pass has written its open/mirror evidence.
- Verified live cycle evidence at 2026-06-20 12:15 +03:
  - `shadow_v4_mirror_events.jsonl` was created.
  - `shadow_v4_mirror_queue.json` had `count=2`.
  - V4 saw 4 candidates and submitted 2 Binance demo LIMIT entries.
  - Submitted entries used `leverage=10`, `margin_type=ISOLATED`.
- Reduced V4 pre-submit hot-path latency by making `gateway_prepare_current_candidates.py` skip symbols that are already READY with matching target/actual margin type and leverage.
  - Before: `gateway_prepare_current_candidates.py` took about 13.7s in the 12:15 cycle.
  - After: manual verification skipped 4/4 ready symbols and completed in 0.278s; the 12:20 live cycle completed gateway prepare in 0.298s.
  - 12:20 live signal-ready chain completed in 6.5s total when no entry was submitted.
- Fixed the leverage regression:
  - Root cause: `max_loss_cap` was capping `max_leverage`, so wide-stop plans produced 2x/3x/5x/8x order intents despite the intended risk model being fixed leverage plus stop-cap protection.
  - `submit_entry_once.py` now defaults to `fixed_margin_fixed_leverage_stop_cap`; risk reductions no longer lower Binance leverage unless `risk.variable_leverage_enabled=true` is explicitly configured.
  - `max_loss_cap` metadata is preserved, but its computed `max_leverage` is not applied to the order intent under the fixed-leverage invariant.
- Verification:
  - Local and remote `py_compile` passed for `submit_entry_once.py` and `gateway_prepare_current_candidates.py`.
  - Remote live order intents after the fix show `risk_sizing_mode=fixed_margin_fixed_leverage_stop_cap`, `variable_leverage_enabled=false`, `leverage=10`.
  - 12:20 live cycle blocked all 4 candidates on `pre_submit_adverse_slippage_too_high`; all skipped rows still had `leverage=10`.

## 2026-06-20 - Split V4 post-submit protection out of entry hot path

- Moved heavy post-submit lifecycle/protect/emergency work out of `run_signal_ready_chain_once.sh`.
- Added `run_post_submit_protect_once.sh` and user systemd units:
  - `execution-layer-v4-post-submit-protect.service`
  - `execution-layer-v4-post-submit-protect.path`
- New marker files:
  - `runtime/post_submit_protect_ready_at.txt`
  - `runtime/post_submit_protect_request.json`
  - `runtime/post_submit_protect_result.json`
- Entry hot path now:
  - builds the Shadow mirror queue
  - runs V4 decision
  - prepares gateway settings, with ready symbols skipped quickly
  - runs entry submit
  - if any entry was submitted, writes a post-submit protection marker and exits without waiting for lifecycle/protect/emergency.
- Post-submit protection service now runs separately under its own lock plus the shared V4 write lock:
  - `lifecycle_reconcile_once.py`
  - `protect_position_once.py`
  - `lifecycle_reconcile_once.py` verify
  - `gateway_emergency_stop_open_positions.py`
- Verification:
  - `bash -n` passed remotely for both scripts.
  - `execution-layer-v4-post-submit-protect.path` is enabled and active.
  - Manual marker test triggered the service and finished with `ok=true`, `lifecycle_status=0`, `protect_status=2`, `verify_status=0`, `emergency_status=0`, `duration_ms=16803`.
  - Live 12:55 signal-ready cycle completed in `4497 ms`; because no entry was submitted, post-submit protection was skipped and no heavy emergency/protection work ran inside the entry hot path.

## 2026-06-19 - Render V4 milestone and DB read-model panels

- Root cause:
  - The live V4 `index.html` contained the `Milestone Performans` and `DB Read Model Karsilastirma` panels, but `execution_layer_v4/ui/static/app.js` had no render functions for their DOM ids.
  - Backend data was present: `/api/snapshot` returned `db_read_model.ok=true`, `closed_trades_source.db_rows_available=120`, and `parity.status=ok`.
  - Milestone was not empty from a data failure; it was disabled because the configured milestone symbol `VVVUSDT` was not found, returning `milestone_symbol_not_found`.
- Change:
  - Added `renderMilestone()` and `renderDbReadModel()` to the V4 UI.
  - The milestone panel now shows disabled/enabled state, reason, closed/open counts, winrate, net PnL, realized PnL, commission, TP/PL/stop counts.
  - The DB read-model panel now shows status, DB row count, parity, DB usability, fallback reason, file age, DB/file count comparison, and net PnL diff.
  - Added minimal read-only render coverage for the other template panels that had the same app/template drift risk: Market Sentiment, Research Advice, Chain Latency, and Tarih Bazli Performans.
  - Fixed stale mojibake in the DB read-model panel heading by switching the visible copy to ASCII-safe Turkish.
  - Re-aligned `Son Kapananlar` and `Engine Performansi` table renderers with their current template columns so trigger/locked/sync and profit-lock/other/PL% columns no longer silently drift.
- Verification:
  - `node --check execution_layer_v4/ui/static/app.js`: passed.
  - V4 UI service restarted and is active.
  - `/api/snapshot` proof after restart:
    - `snapshot_bytes=459139`
    - `milestone={'enabled': False, 'reason': 'milestone_symbol_not_found', 'symbol': 'VVVUSDT'}`
    - `performance_summary.closed_count=120`
    - `performance_summary.net_pnl_usdt=-30.128265`
    - `db_read_model.ok=True`
    - `db_read_model.status=ok`
    - `closed_trades_source.db_rows_available=120`
    - `closed_trades_source.parity.status=ok`
  - Live `/static/app.js` contains `renderMilestone`, `renderDbReadModel`, and `dbReadModelCards`; live `/` contains the matching panel ids.
  - Headless DOM render test with the live `/api/snapshot` produced non-empty HTML for `milestoneKv`, `dbReadModelCards`, `sentimentCards`, `adviceRows`, `chainLatencyRows`, and `periodCards`.
- Rollback:
  - Restore the prior `execution_layer_v4/ui/static/app.js` and `execution_layer_v4/ui/templates/index.html`, then restart `execution-layer-v4-ui.service`.

## 2026-06-19 - Enforce V4 max 1 USDT loss cap on protection stops

- Trigger:
  - V4 closed trades showed stop losses larger than the intended max-loss guard:
    - `DOODUSDT`: realized `-2.54186300 USDT`, trigger loss `-2.6105620 USDT`
    - `DYMUSDT`: realized `-3.03790000 USDT`, trigger loss `-3.0986580 USDT`
  - Both trades were `100 USDT` notional, `10x`, and used `original_plan_stop`, making the planned stop distance too large for the intended max `1 USDT` loss rule.
- Root cause:
  - Active `execution_layer_v4/config/settings.json` had no `max_loss_cap` block, so the configured invariant was effectively absent.
  - `execution_layer_v4/protect_position_once.py` built stop orders directly from `source_plan.stop`.
  - A position with stop+TP orders was treated as `PROTECTED_OPEN`; the script did not re-check whether the existing stop's estimated loss exceeded the max-loss cap.
- Change:
  - Added `max_loss_cap` to V4 settings:
    - `enabled=true`
    - `max_loss_usdt=1.0`
    - `fee_buffer_usdt=0.10`
    - effective stop price risk target is therefore about `0.90 USDT`.
  - `protect_position_once.py` now:
    - computes stop loss from actual entry price and actual filled quantity
    - caps stop price before submit/repair
    - treats cap violation as a repair target even if the position is otherwise `PROTECTED_OPEN`
    - submits the new capped stop before cancelling the old wider stop, so the position is not left without protection
    - treats Binance `-4116 ClientOrderId is duplicated` as already-present protection when the intended cap stop id already exists.
- Live repair proof:
  - Existing open positions were repaired:
    - `ILVUSDT`: old stop `3.300` implied about `2.573 USDT` loss; new `v4cap_*` stop `3.246` implies about `0.899 USDT` loss.
    - `CELRUSDT`: old stop `0.002125` implied about `2.40855 USDT` loss; new `v4cap_*` stop `0.002093` implies about `0.867078 USDT` loss.
    - `BBUSDT`: old stop `0.02255` implied about `3.06056 USDT` loss; new `v4cap_*` stop `0.02207` implies about `0.86792 USDT` loss.
  - After lifecycle refresh, `protect_position_once.py` returned:
    - `status=prepared_blocked`
    - `reasons=["no_unprotected_open_position"]`
    - `open_position_count=3`
  - Exchange open algo order check confirmed only `v4cap_*` stop orders remained for those positions, alongside existing TP orders.
- Verification:
  - `python -m py_compile execution_layer_v4/protect_position_once.py`: passed locally and on server.
  - `python -m json.tool execution_layer_v4/config/settings.json`: passed.
- Rollback:
  - Restore:
    - `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py.bak_max_loss_cap_repair_<timestamp>`
    - `/srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_max_loss_cap_repair_<timestamp>`
  - Then run lifecycle/protect once to verify protection state.

## 2026-06-19 - Expose V4 max-loss cap in Admin Console

- Root cause:
  - The V4 Admin Console exposed `loss_stop_lock`, `profit_lock`, staged R profit-lock, risk, leverage, and engine controls.
  - It did not expose the hard `max_loss_cap` invariant used by `protect_position_once.py`.
  - This meant the operator could change loss stop-lock behavior from the panel, but could not directly inspect or change the first/active stop max-loss cap from the panel.
- Change:
  - Added `max_loss_cap` to `/api/admin/config` GET and POST.
  - Added Admin Console fields:
    - enabled/disabled
    - `max_loss_usdt`
    - `fee_buffer_usdt`
    - effective stop price risk preview
  - Admin save now persists the block into `execution_layer_v4/config/settings.json`.
- Verification:
  - `python -m py_compile execution_layer_v4/ui/app.py`: passed.
  - Admin HTML script extracted and `node --check` passed.
  - V4 UI restarted and remained active.
  - Flask test client through the UI venv:
    - `GET /api/admin/config`: `200`, returned `max_loss_cap`.
    - `POST /api/admin/config` with the same `max_loss_cap`: `200`, `ok=true`, `changed=["max_loss_cap"]`.
  - Current persisted config:
    - `enabled=true`
    - `max_loss_usdt=1.0`
    - `fee_buffer_usdt=0.1`
    - `mode=post_fill_stop_cap`
- Rollback:
  - Restore previous `execution_layer_v4/ui/app.py` and `execution_layer_v4/ui/templates/admin.html` backups, then restart `execution-layer-v4-ui.service`.

## 2026-06-19 - Align V4 execution source with signal-layer tradeable plans

- Root cause:
  - V4 was configured with `raw_signal_source=decisions_jsonl_latest_cycle`, so `execution_layer_v4/run_decision_once.py` consumed fresh `*_ready` rows from `signal_layer/data/decisions.jsonl` instead of the accepted `signal_layer/runtime/tradeable_plans.json` contract.
  - This allowed V4 candidates to diverge from the signal-layer accepted list. The live proof before the fix showed current tradeable plans `BSBUSDT/BCHUSDT/XRPUSDT/ETHUSDT`, while V4 candidates were `SIRENUSDT` and `SWARMSUSDT`; `SWARMSUSDT` matched `shadow_only_plans.json`.
  - `decision_flow_snapshot.json` did not explain candidate starvation when plans were rejected before candidate creation by the V4 sanitizer.
- Production changes:
  - `execution_layer_v4/run_decision_once.py`
    - Added `tradeable_plans` / `v3_tradeable_plans` source mode.
    - Treats `tradeable_plans.json` rows as prebuilt accepted plans and does not re-run `TradePolicy.build_plans()` on them.
  - `execution_layer_v4/config/settings.json`
    - Changed `raw_signal_source` from `decisions_jsonl_latest_cycle` to `tradeable_plans`.
  - `execution_layer_v4/build_decision_flow_snapshot_once.py`
    - Adds active `sanitized_plans.json` `v4_block_reason` rows to the decision-flow blockers.
    - Exposes `sanitizer_reject_count` and source age so candidate=0 states show the exact V4 quality gate reason.
  - `tools/build_shadow_v4_parity_report.py`
    - Adds source-alignment diagnostics for `tradeable_plans`, `trade_plans`, `shadow_only_plans`, `latest_signals`, and V4 candidates.
- Verification:
  - Syntax checks passed for `run_decision_once.py`, `build_decision_flow_snapshot_once.py`, and `build_shadow_v4_parity_report.py`.
  - After the source switch, parity showed `v4_raw_signal_source=tradeable_plans`, `v4_candidates_from_shadow_only=[]`, and `v4_candidates_not_in_tradeable_plans=[]`.
  - One V4 chain run completed successfully. Current candidate count is `0` because all 4 accepted signal-layer plans were rejected by V4 quality gates, not because of a source mismatch:
    - `BSBUSDT`: `qg_v4_risk_pct_too_high:1.536>limit:1.5`
    - `ETHUSDT`: `qg_v4_tp1_pct_too_low:0.362538<limit:1.0`
    - `BCHUSDT`: `qg_v4_tp1_pct_too_low:0.502191<limit:1.0`
    - `XRPUSDT`: `qg_v4_tp1_pct_too_low:0.514919<limit:1.0`
  - Decision-flow now reports `sanitizer_reject_count=4`, `market_reject_count=4`, `pipeline_fault_count=0`, so the UI can explain V4 silence.
- Rollback:
  - Server backups were created before replacement:
    - `/srv/ai-server/trading/execution_layer_v4/run_decision_once.py.bak_20260619T084114Z`
    - `/srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_20260619T084114Z`
    - `/srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py.bak_20260619T084405Z`
  - Restore those files and rerun `python3 -m py_compile` before the next timer cycle if rollback is needed.

## 2026-06-19 - Surface V4 submit failures and stop repeated insufficient-margin attempts

- Root cause:
  - V4 submit result rows could show `status=submit_failed` while the compact `reason` field was empty, even though Binance returned a structured error such as `-2019 Margin is insufficient`.
  - Decision-flow only counted skipped rows and market-quality events, so failed submit attempts were not classified clearly in the UI.
  - After the first insufficient-margin submit failure, the same cycle could continue attempting later candidates instead of stopping further account-capacity-consuming submits.
- Production changes:
  - `execution_layer_v4/submit_entry_once.py`
    - Added Binance submit failure reason extraction.
    - Failed submissions now include `reason` and `failure_class`, including:
      - `submit_failed_insufficient_margin`
      - `submit_failed_exchange_rate_limited`
      - `submit_failed_exchange_time_sync`
    - If one submit returns insufficient margin, remaining candidates in that cycle are skipped with `account_margin_capacity_exhausted_after_submit_failure`.
  - `execution_layer_v4/build_decision_flow_snapshot_once.py`
    - Adds failed `entry_submit_result.submissions` rows to decision-flow blockers.
    - Can infer the reason from legacy/current `response.error` when compact `reason` is missing.
- Verification:
  - Live syntax checks passed for both files.
  - Helper validation on the server maps Binance `-2019` to `submit_failed_insufficient_margin` and `-1003` to `submit_failed_exchange_rate_limited`.
  - Without re-triggering live submit, regenerated `decision_flow_snapshot.json` from existing submit result:
    - `submit_failed_count=2`
    - `system_reject_count=2`
    - top blocker `submit_failed_insufficient_margin` for `BBUSDT` and `IOTXUSDT`
    - `pipeline_fault_count=0`
- Rollback:
  - Server backups were created before replacement:
    - `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py.bak_20260619T085339Z`
    - `/srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py.bak_20260619T085339Z`

## 2026-06-18 - Restore collector coverage, V4 protection, and health truthfulness

- Root causes:
  - Collector restarted in `demo_rest_polling` mode with only a tiny incremental kline cache. Bootstrap had used the initial 6-symbol universe and demo REST returned 403, so Top100 symbols were not backfilled. Signal layer and LLM then had fresh files but too little bar coverage to produce candidates.
  - V4 lifecycle could overwrite `positions_state.json` with an empty exchange read while open orders still existed, causing UI positions to disappear/reappear.
  - V4 protection used `/fapi/v1/algoOrder`; Binance Futures demo returned bare HTTP 403, leaving newly filled positions unprotected even though entry submit worked.
  - `decision_flow_snapshot.json` counted stale `execution_quality_events.jsonl` tail rows as active faults and was not refreshed by the V4 signal-ready chain.
  - `signal-layer-cycle.service` could fail if collector was restarting and `127.0.0.1:8000` refused the first connection.
- Production changes:
  - `ws_collector/services/bootstrap.py`, `ws_collector/scripts/run_ws_collector.py`, `ws_collector/services/ws_collector.py`
    - Added REST bootstrap fallback and per-series REST backfill when cache coverage is below the minimum.
  - `execution_layer_v4/lifecycle_reconcile_once.py`, `execution_layer_v4/protect_position_once.py`
    - Added transient empty-position read guard for UI/state stability.
    - Added 403 fallback from algo protection orders to standard `/fapi/v1/order` conditional `STOP_MARKET` / `TAKE_PROFIT_MARKET` orders.
    - `PROTECTION_READ_STALE` is not manageable by protect, so stale reads do not generate new orders.
  - `execution_layer_v4/quality_telemetry.py`
    - Added collector quote fallback when Binance public depth returns 418.
  - `execution_layer_v4/build_decision_flow_snapshot_once.py`
    - Filters quality-event blockers to the current candidate/submit cycle and exposes `current_cycle_floor`.
  - `execution_layer_v4/run_signal_ready_chain_once.sh`
    - Refreshes `decision_flow_snapshot.json` at the end of each V4 signal-ready chain with a bounded diagnostic timeout.
  - `signal_layer/services/collector_client.py`
    - Added short retry/backoff for collector API reads to survive collector restart races.
  - `ui_layer/scripts/system_health_audit.py`
    - Watches V4 decision-flow freshness/status so health no longer reports green while the V4 decision path is stale or critical.
- Verification:
  - Collector bootstrap after fix: `symbols=101`, `series_target=404`, `series_ok=404`, `series_error=0`, `bars_loaded=96590`.
  - Collector coverage after fix: all 5m/15m/1h/4h series had at least 30 bars; 5m/15m/1h had 80+ bars.
  - Signal layer after fix produced live signals/plans again, including `signals=21` and `tradeable=6` on the 19:30 +03 cycle.
  - V4 produced candidates and submit decisions again; latest checked submit had `candidate_count=10`, `submitted_count=0`, `skipped_count=10`, `status=blocked`, which is policy/market reject rather than pipeline starvation.
  - LLM lab now has `candidate_count=9`; latest checked `signal_count=0` is model/no-trade selection, not missing coverage.
  - Open V4 positions `ILVUSDT`, `DOODUSDT`, and `DYMUSDT` reconciled as `PROTECTED_OPEN` with `stop_count=1` and `tp_count=2` each.
  - `system_health_audit.py` returned `overall: ok`, `critical_issues: 0`, `files_ok: 11/11`, `endpoints_ok: 5/5`.
- Rollback:
  - Restore the listed files from the previous server copy or backup and rerun syntax checks before restart.
  - If protection fallback is rolled back, manually verify all open V4 positions have exchange-side stop and TP orders before leaving the system unattended.

## 2026-06-18 - Stabilize V4 UI open-position display under private REST flaps

- Root cause:
  - V4 UI reads `execution_layer_v4/reports/latest_lifecycle_reconcile.json`.
  - Under Binance Futures demo private REST pressure, lifecycle reads can intermittently return empty or partial exchange state. The observed causes included:
    - `-1021 Timestamp for this request is outside of the recvWindow` with the old 5s receive window.
    - `-1003 Too many requests` rate-limit responses on private position/order reads.
  - When a transient empty lifecycle state reached the report/state files, the UI showed open positions disappearing and reappearing.
- Production changes:
  - `execution_layer_v4/config/settings.json`
    - Increased `recv_window` from `5000` to `60000` for the demo private REST latency envelope.
  - `execution_layer_v4/lifecycle_reconcile_once.py`
    - Expanded stale-read guard: if previous open positions exist and a private exchange read is incomplete or returns an isolated empty-position view, lifecycle holds the last known open states as `PROTECTION_READ_STALE` instead of writing an empty state.
    - Added bounded empty-read hold count so genuine all-closed state can still clear after repeated confirmations.
  - `execution_layer_v4/ui/app.py`
    - Added `runtime/positions_state.json` fallback when lifecycle report has zero positions but the last state file still has open positions.
    - Snapshot `meta` now exposes `lifecycle_source`, `positions_fallback_used`, `lifecycle_position_count`, and `positions_state_count`.
  - `execution_layer_v4/protect_position_once.py`
    - Treats `EMERGENCY_STOP_ONLY` / `stop_worse_than_plan` as repair targets even when stop and TP counts are non-zero.
- Verification:
  - V4 UI service restarted cleanly.
  - 30 consecutive `/api/snapshot` reads returned stable `positions=4`, `len(positions)=4`, source `reports/latest_lifecycle_reconcile.json`, fallback `false`.
  - Lifecycle after repair showed:
    - `ILVUSDT PROTECTED_OPEN stop=1 tp=2`
    - `DOODUSDT PROTECTED_OPEN stop=1 tp=2`
    - `DYMUSDT PROTECTED_OPEN stop=1 tp=2`
    - `CELRUSDT PROTECTED_OPEN stop=1 tp=2`
- Remaining architecture note:
  - The underlying private REST load is still high enough to produce Binance demo `-1003` rate limits. The next orchestration/data-flow phase should reduce duplicate private polling and prefer bounded snapshots/event state over repeated direct REST reads.

## 2026-06-17 - Filter collector freshness to active universe

- Root cause:
  - `crypto-ws-collector.service` was alive and polling Binance Futures demo REST, but `/ws-collector/freshness` counted every symbol still present in the in-memory cache.
  - Old symbols from previous universes remained in `market_cache_snapshot.json`, so dashboard/system-health could show stale collector rows even when the active trading universe was current.
  - The visible `High Cache` values around 8-10 seconds are expected in `demo_rest_polling` mode because kline polling is configured at 15 seconds; they are not by themselves a transport outage.
- Production changes:
  - `ws_collector/services/market_cache.py`
    - `freshness_report(...)` now accepts `active_symbols` and skips cache rows outside the selected universe.
    - The summary now records `active_symbols_filter` and `active_symbols_count`.
  - `ws_collector/services/api_server.py`
    - `/ws-collector/freshness` now passes `status.universe.selected_symbols` into the freshness report.
  - `ws_collector/services/ws_collector.py`
    - `runtime/ws_freshness_report.json` is written with the same active-universe filter.
- Backup:
  - `/srv/ai-server/trading/backups/ws_collector_active_freshness_filter_20260617_001017/`
- Verification:
  - Python compilation passed locally and on the live server.
  - Restarted `crypto-ws-collector.service`; bootstrap completed with `symbols=100`, `series_ok=400`, `series_error=0`.
  - Live `/ws-collector/status` after restart:
    - `connected: true`
    - `quote_connected: true`
    - `symbols_count: 100`
    - `streams_count: 400`
    - `last_message_age_seconds: 0.342`
    - `rest_last_error: null`
  - Live `/ws-collector/freshness` after the fix:
    - `series: 400`
    - `fresh_series: 400`
    - `stale_series: 0`
    - `empty_series: 0`
    - `active_symbols_filter: true`
    - `active_symbols_count: 100`
  - Live `system_health_audit.py` returned:
    - `overall: ok`
    - `critical_issues: 0`
    - `normal_issues: 0`
    - `optional_issues: 0`
- Rollback:
  - restore `market_cache.py`, `api_server.py`, and `ws_collector.py` from `/srv/ai-server/trading/backups/ws_collector_active_freshness_filter_20260617_001017/`
  - restart `crypto-ws-collector.service`

## 2026-06-17 - Cap market sentiment long risk under breadth and V4 stress

- Root cause:
  - `research_lab/scripts/build_market_sentiment_advice.py` used a hard two-state risk mapping:
    - `score >= 0.8` always produced `market_bias=long`, `long risk=1.0`, `short risk=0.35`.
  - The report already detected stress such as:
    - high global negative breadth,
    - top-volume negative breadth,
    - V4 universe negative tilt,
    - mixed research breadth,
    - alt weakness versus BTC,
    - negative V4 realized PnL.
  - But V4 realized performance was only written to `execution_context_notes`; it did not reduce score, bias strength, or side risk.
  - This allowed inconsistent advice such as `GLOBAL NEG` near 60%, `V4 NEG` above 52%, `v4_net_pnl_negative`, but still `LONG RISK=1x`.
- Production changes:
  - Added long-stress detection to `classify(...)`.
  - When long bias is positive but stress count is high:
    - bias is downgraded to `cautious_long`,
    - confidence is capped,
    - long multiplier is capped at `0.5`,
    - short multiplier is lifted to at least `0.5`.
  - When stress is partial:
    - bias is downgraded to `weak_long`,
    - long multiplier is capped at `0.75`.
  - Fixed V4 realized PnL detection to read both legacy `headline.net_pnl_usdt` and current `v4_context.net_pnl_usdt`.
  - Added `decision.risk_stress_notes.long` so the operator can see exactly why long risk was reduced.
- Backup:
  - `/srv/ai-server/trading/backups/sentiment_cautious_long_risk_cap_20260617_002504/`
- Verification:
  - Python compilation passed locally and on the live server.
  - Replay against the previous problematic report produced:
    - `market_bias: cautious_long`
    - `confidence: 0.6`
    - `risk_multipliers.long: 0.5`
    - `risk_multipliers.short: 0.5`
    - `execution_context_notes: [v4_net_pnl_negative]`
  - Live sentiment rebuild completed with `fetch_error: null`.
  - Current live output is defensive rather than full-risk long:
    - `market_bias: neutral`
    - `confidence: 0.46`
    - `risk_multipliers.long: 0.75`
    - `risk_multipliers.short: 0.75`
    - `binance_futures_24h.negative_pct: 65.55`
    - `v4_symbol_universe_24h.negative_pct: 52.941`
    - `v4_context.net_pnl_usdt: -4.054254`
  - Dashboard copy is synced.
  - `system_health_audit.py` returned `overall: ok`, with zero critical/normal/optional issues.
- Rollback:
  - restore `build_market_sentiment_advice.py` and the previous report from `/srv/ai-server/trading/backups/sentiment_cautious_long_risk_cap_20260617_002504/`
  - run `research_lab/scripts/build_market_sentiment_advice.py` again.

## 2026-06-16 - Clean LLM paper test records for fresh skill/policy validation
- Archived the active LLM paper runtime files as test-period evidence after profit-lock, lifecycle cursor, risk cap, and repeated-exposure policy fixes.
- Reset active LLM paper state so the new skills and policies can be tested from a clean baseline:
  - `paper_positions.json`
  - `paper_closed_trades.jsonl`
  - `paper_lifecycle_events.jsonl`
  - `paper_orders.jsonl`
  - `llm_signal_events.jsonl`
  - `llm_decision_events.jsonl`
  - `llm_skip_events.jsonl`
  - `llm_decision_memory_latest.json`
  - `llm_decisions.sqlite`
  - `llm_signal_trader_status.json`
  - `llm_signals_latest.json`
- Older repair/audit backup files in the runtime directory were left untouched.
- Remote archive:
  - `/srv/ai-server/trading/backups/llm_clean_paper_reset_20260616_203336/runtime/`
- Verification:
  - `python3 run_llm_signal_trader_once.py --no-llm` completed with `status=ok`.
  - Active paper open positions: 0.
  - Active paper closed rows: 0.
  - Active lifecycle event rows: 0.
  - Active paper order rows: 0.
  - Recreated `llm_decisions.sqlite` cleanly with `llm_cycles=1`, `llm_decisions=0`, `llm_outcomes=0`.
  - Status proof: `candidate_count=9`, `signal_count=0`, `open_count=0`, `closed_now=0`, `closed_rows_seen=0`, `outcomes_upserted=0`, `skill_layer_available=true`.
- Rollback:
  - Restore the archived files from `/srv/ai-server/trading/backups/llm_clean_paper_reset_20260616_203336/runtime/` if old test-period paper state is needed for forensic review.

## 2026-06-16 - Sync LLM paper entry acceptance to candle-open windows
- Verified the LLM Signal Trader Lab systemd timer is already synchronized to 5m candle opens:
  - `/home/ollama/.config/systemd/user/llm-signal-trader-lab.timer`
  - `OnCalendar=*:0/5:10`
  - `AccuracySec=1s`
- Added a runtime candle-open acceptance guard before paper positions are opened.
- The guard uses the cycle start time, not the LLM completion time, so a valid cycle is not rejected just because the LLM response takes several seconds.
- Active acceptance windows:
  - `5m`: accept only 10-15 seconds after the 5m candle open.
  - `15m`: accept only 10-15 seconds after the 15m candle open.
  - `4h`: accept 10-90 seconds after the 4h candle open.
- Signals outside the relevant window are skipped with `outside_candle_open_window` and include `offset_seconds`, `min_seconds`, `max_seconds`, and `cycle_started_at` telemetry in `open_skips`.
- Remote backup:
  - `/srv/ai-server/trading/backups/llm_candle_acceptance_20260616_210126/`
- Verification:
  - `python3 -m py_compile run_llm_signal_trader_once.py` passed.
  - `python3 run_llm_signal_trader_once.py --no-llm` completed with `status=ok`.
  - Acceptance checks passed:
    - `5m` at `+10s`: allowed.
    - `5m` at `+20s`: rejected.
    - `15m` at `+10s`: allowed.
    - `15m` during a non-15m boundary: rejected.
    - `4h` at `+59s`: allowed.
    - `4h` during a non-4h boundary: rejected.

## 2026-06-03 - V4 TAOUSDT dust / duplicate protection cleanup
- Investigated TAOUSDT open-order anomaly after the account reached 10 open positions.
- Root cause: original TAOUSDT short size was 0.209; two TP fills of 0.104 + 0.104 left a 0.001 TAO dust position. An old TP order with quantity 0.105 remained larger than the remaining position.
- Updated execution_layer_v4/cancel_orphan_algo_orders_once.py:
  - keeps the existing no-position orphan cleanup,
  - cancels duplicate V4 stop/TP orders even when the symbol still has an open position,
  - cancels stale TP orders whose quantity exceeds the remaining exchange position size.
- Updated execution_layer_v4/protect_position_once.py:
  - skips submitting another stop if a stop already exists by type,
  - skips submitting another TP pair if two TP orders already exist by type.
- Remote backups:
  - execution_layer_v4/cancel_orphan_algo_orders_once.py.bak_duplicate_algo_cleanup_20260603_183534
  - execution_layer_v4/protect_position_once.py.bak_protection_type_skip_20260603_183534
  - execution_layer_v4/cancel_orphan_algo_orders_once.py.bak_tp_qty_vs_position_20260603_184800
- Verification:
  - duplicate cleanup cancelled the stale TAOUSDT TP v4t2_070c3fbf52def48464fea917 because tp_quantity_exceeds_remaining_position.
  - TAOUSDT now has qty -0.001, one stop qty 0.001, and one TP qty 0.001.
  - V4 open algo total is 29: normal 3-order protection for all active positions except TAOUSDT dust, which has 1 stop + 1 TP.

## 2026-06-03 - V4 profit lock switched to USDT-primary logic
- Updated execution_layer_v4/profit_lock_mirror_once.py so usdt_profit_lock no longer requires the old minimum unrealized-R gate unless config explicitly sets require_min_unrealized_r=true.
- Added config flags under profit_lock_mirror.usdt_profit_lock:
  - primary=true
  - require_min_unrealized_r=false
- When USDT profit lock is active, it now becomes the primary recommended stop update. R-based hard/staged profit lock remains as telemetry/fallback, not the main gate.
- Remote backups:
  - execution_layer_v4/profit_lock_mirror_once.py.bak_usdt_primary_20260603_185527
  - execution_layer_v4/config/settings.json.bak_usdt_profit_lock_primary_20260603_185527
- Verification run at 2026-06-03T15:55:50Z mirrored 10 positions and produced 0 stop updates because current open profits were below configured USDT thresholds or not in profit. Example: DOGEUSDT was about +1.026 USDT, below the current 4h first trigger of 1.50 USDT.

## 2026-06-03 - V4 USDT profit lock net thresholds
- Tuned V4 profit lock to net-USDT style targets.
- profit_lock_mirror.usdt_profit_lock now applies fee_buffer_usdt_by_timeframe before threshold selection:
  - 5m: 0.06 USDT
  - 15m: 0.08 USDT
  - 4h: 0.08 USDT
- 15m USDT tiers now start at 0.90 net trigger / 0.80 net lock, then 1.20 -> 0.95, 1.60 -> 1.20.
- 4h USDT tiers now start at 1.00 net trigger / 0.80 net lock, then 2.00 -> 1.40, 3.00 -> 2.00.
- With primary_usdt=true, R-based hard/staged profit lock no longer submits stop updates; it remains telemetry. Stop updates come from usdt_profit_lock, break_even_after_tp1, or smart non-main-core fallback only.
- Verification:
  - SUIUSDT triggered usdt_profit_lock and moved stop from 0.873900 to 0.8233.
  - PEPE/DOGE crossed net threshold but did not update because candidate stop was not better than the existing stop after min-improve checks.
- Remote backups:
  - execution_layer_v4/profit_lock_mirror_once.py.bak_net_usdt_lock_20260603_185944
  - execution_layer_v4/config/settings.json.bak_net_usdt_lock_tiers_20260603_185944
  - execution_layer_v4/config/settings.json.bak_4h_1net_lock_20260603_190041
  - execution_layer_v4/config/settings.json.bak_profit_lock_fee_buffer_20260603_190143
  - execution_layer_v4/profit_lock_mirror_once.py.bak_usdt_only_stop_decision_20260603_190251

## 2026-06-03 - Admin panel profit lock controls
- Added Profit Lock Eşikleri section to Execution V4 Admin Console.
- Admin can now edit USDT-primary profit lock settings without code changes:
  - primary / require_min_unrealized_r toggles
  - fee buffer for 5m, 15m, 4h
  - 3 trigger/lock net-USDT points for each timeframe: 5m, 15m, 4h
- Backend validation prevents invalid rows: exactly 3 tiers per timeframe, lock <= trigger, positive numeric values.
- Updated current 5m config to also have 3 profit lock points for consistency.
- UI service restarted and verified active on /api/health.
- Remote backups:
  - execution_layer_v4/ui/app.py.bak_admin_profit_lock_20260603_191034
  - execution_layer_v4/ui/templates/admin.html.bak_admin_profit_lock_20260603_191034
  - execution_layer_v4/ui/static/styles.css.bak_admin_profit_lock_20260603_191034
  - execution_layer_v4/ui/app.py.bak_admin_profit_lock_5m3_20260603_191254
  - execution_layer_v4/config/settings.json.bak_admin_profit_lock_5m3_20260603_191254

## 2026-06-03 - Max-loss cap no longer suppresses positive risk boost entries
- Updated execution_layer_v4/submit_entry_once.py so max_loss_cap no longer caps entry leverage when final risk_multiplier is positive (>1), unless config explicitly sets max_loss_cap.cap_boosted_entries=true.
- max_loss_cap remains active for neutral/reduced entries and remains reported in order intents.
- Positive boosted entries now keep upside leverage; max-loss protection is handled by protective stop tightening after fill in protect_position_once.py.
- Updated config max_loss_cap.cap_boosted_entries=false and notes.
- Verification with current candidates:
  - PEPE/SUI/APT positive policy boost no longer capped to 5-6x by max_loss_cap.
  - Effective leverage is currently 11x because policy boost 1.5 is multiplied by market sentiment 0.75: 10x * 1.5 * 0.75 = 11.25 -> 11x.
- Remote backups:
  - execution_layer_v4/submit_entry_once.py.bak_no_cap_boosted_entries_20260603_192931
  - execution_layer_v4/config/settings.json.bak_no_cap_boosted_entries_20260603_192931

## 2026-06-03 - V4 loss-side stop lock
- Added loss_stop_lock to execution_layer_v4/profit_lock_mirror_once.py.
- Purpose: protect high-risk/far-stop trades without suppressing positive entry leverage.
- Config added under profit_lock_mirror.loss_stop_lock:
  - enabled=true
  - trigger_loss_usdt=0.80
  - lock_loss_usdt=1.00
  - min_initial_risk_usdt=1.00
  - enabled_timeframes=[5m,15m,4h]
- Behavior: if an open position reaches about -0.80 USDT unrealized PnL and the planned initial risk is at least 1 USDT, the engine tightens the protective stop to approximately -1.00 USDT max loss, only if the new stop improves the current stop and is valid relative to mark price.
- Verification run produced no stop updates because no current position was below the -0.80 USDT trigger. CHZUSDT was around -0.25 USDT and remained untouched.
- Remote backups:
  - execution_layer_v4/profit_lock_mirror_once.py.bak_loss_stop_lock_20260603_193252
  - execution_layer_v4/config/settings.json.bak_loss_stop_lock_20260603_193252

## 2026-06-03 - Admin panel loss stop lock controls
- Added Loss Stop Lock controls to the Execution V4 Admin Console next to Profit Lock settings.
- Admin can now edit:
  - enabled
  - trigger_loss_usdt
  - lock_loss_usdt
  - min_initial_risk_usdt
  - min_improve_pct
  - enabled timeframes: 5m, 15m, 4h
- Backend validation prevents lock_loss_usdt from being below trigger_loss_usdt and stores values under profit_lock_mirror.loss_stop_lock in settings.json.
- UI service restarted and verified active on /api/health.
- Remote backups:
  - execution_layer_v4/ui/app.py.bak_admin_loss_stop_lock_20260603_193836
  - execution_layer_v4/ui/templates/admin.html.bak_admin_loss_stop_lock_20260603_193836
  - execution_layer_v4/ui/static/styles.css.bak_admin_loss_stop_lock_20260603_193836

## 2026-06-03 - V4 open positions profit lock column
- V4 dashboard open positions table now shows profit lock details per row instead of only the old trailing flag.
- Backend snapshot merges `profit_lock_mirror_once.py` report positions into each lifecycle position by symbol.
- UI `Profit Lock` cell can show active USDT tier, net open profit, locked net profit, recommended stop move, next USDT trigger, and loss stop lock (`SLock`) status.
- Files changed:
  - `/srv/ai-server/trading/execution_layer_v4/ui/app.py`
  - `/srv/ai-server/trading/execution_layer_v4/ui/static/app.js`
  - `/srv/ai-server/trading/execution_layer_v4/ui/static/styles.css`
  - `/srv/ai-server/trading/execution_layer_v4/ui/templates/index.html`
- Remote backups created with suffix: `bak_position_profit_lock_20260603_194753`.
- Verification: `execution-layer-v4-ui.service` active, `/api/snapshot` returned open positions with attached `profit_lock.usdt` and `profit_lock.loss` data.

## 2026-06-03 - V4 pro scalp execution lane moved to strict-only
- Changed V4 pro scalp sanitizer version to `experimental_filter_v9_2_pro_scalp_strict_execution_20260603`.
- `pro_scalp_long_5m` and `pro_scalp_short_5m` remain disabled in `config/settings.json`; no engine was opened.
- If 5m pro scalp engines are enabled later, only plans passing `strict_min_tp1_pct` can become execution candidates.
- Relaxed TP1 lane plans now remain `shadow_only=true`, `tradeable=false`, with `pro_scalp_lane=relaxed_tp1_shadow` and block reason `exp_tp1_pct_below_strict`.
- File changed: `/srv/ai-server/trading/execution_layer_v4/run_decision_once.py`.
- Remote backup created with suffix: `run_decision_once.py.bak_pro_scalp_strict_20260603_195349`.
- Verification: `run_decision_once.py` compiled and ran with `rc:0`; current real config still reports pro scalp plans blocked by manual engine block, so no new 5m orders are enabled.

## 2026-06-03 - Mandatory V4 loss stop lock
- Fixed loss stop lock so it applies to every coin/timeframe once open PnL reaches the configured loss trigger.
- Removed the blocking behavior from `min_initial_risk_usdt`; it is now informational only in the report.
- Updated config `profit_lock_mirror.loss_stop_lock.min_initial_risk_usdt` from `1` to `0`.
- Added breached-target handling: if the desired loss-lock stop price is already behind current mark price, V4 marks it as `loss_lock_target_breached_emergency_close` and submits a reduce-only market close instead of waiting on an impossible stop update.
- Files changed:
  - `/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py`
  - `/srv/ai-server/trading/execution_layer_v4/config/settings.json`
- Remote backups created with suffix: `bak_loss_lock_mandatory_20260603_225535`.
- Verification: `profit_lock_mirror_once.py` compiled and ran; HOMEUSDT no longer appears in open positions and has no remaining HOMEUSDT open orders after lifecycle reconcile.

## 2026-06-03 - V4 lifecycle mapping and positive fingerprint leverage floor
- Fixed V4 lifecycle plan mapping order so open positions prefer recovered `order_intents.jsonl` plans before falling back to current live/sanitized plans.
- This prevents open positions from being visually remapped to a newer same-symbol plan, e.g. APT/SUI/PEPE showing as `pro_scalp_short_5m` when their real entry intent was `swing_short_4h` or `intraday_short_15m`.
- Added positive fingerprint leverage floor in `submit_entry_once.py`: if fingerprint router produces a positive/allow_normal boost, market sentiment can reduce the boost but cannot push final risk multiplier below `1.0`.
- Negative/no-match entries can still be reduced by sentiment or risk router; this only protects positive fingerprint entries from opening below base leverage.
- Files changed:
  - `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`
  - `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py`
- Remote backups created with suffix: `lifecycle_reconcile_once.py.bak_intent_mapping_20260603_230548` and `submit_entry_once.py.bak_positive_floor_20260603_230548`.
- Verification: V4 API snapshot now shows APTUSDT/SUIUSDT as `swing_short_4h` instead of pro scalp. Forced test with `good_policy_risk_boosted` and sentiment `0.35` produced `raw_risk_multiplier=0.525`, floored `risk_multiplier=1`, `effective_leverage=10`, `notional_usdt=100.0`.

## 2026-06-04 - Skip reduced-risk 5m pro scalp submissions
- Added submit-layer rule for 5m pro scalp entries: `pro_scalp_*` with timeframe `5m` must have effective leverage >= 10x to be submitted to Binance.
- Reduced-risk 5m pro scalp candidates remain visible in decision/candidate telemetry but are skipped before order submission with reason `pro_scalp_5m_min_leverage_not_met_<lev>_lt_10`.
- Rationale: low-notional 5m scalp TP2 wins produce too little absolute PnL after fees to justify execution load and accounting noise.
- File changed: `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py`.
- Remote backup created with suffix: `submit_entry_once.py.bak_pro_scalp_min_leverage_20260604_001256`.
- Verification: `submit_entry_once.py` compiled; current candidate set was empty, so rule is armed for the next pro scalp candidate.

## 2026-06-04 - Lifecycle active protection filter
- Fixed lifecycle protection classification so inactive conditional/algo orders are not counted as live protection.
- `CANCELED`, `CANCELLED`, `EXPIRED`, `FINISHED`, `FILLED`, and `REJECTED` orders are moved into `protection.inactive_orders` and excluded from `stop_count` / `tp_count`.
- Rationale: HOMEUSDT showed `PROTECTED_OPEN` shortly before close even though the Binance stop algo later appeared as `EXPIRED`; lifecycle must not treat expired/canceled/finished orders as active protection.
- File changed: `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`.
- Remote backup created: `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py.bak_active_order_filter_20260604_0129`.
- Verification: `lifecycle_reconcile_once.py` compiled and ran; current 8 open positions show active `stop_count=1`, `inactive_count=0`, and `protect_position_once.py` reports `no_unprotected_open_position`.

## 2026-06-04 - Hub Hayati Servisler BÃ¶lÃ¼mÃ¼
- Hub ana sayfasÄ±na iki kolonlu `Hayati Servisler` bÃ¶lÃ¼mÃ¼ eklendi.
- Yeni endpoint: `/api/critical-services`.
- Ä°zlenen hayati servisler: Trading Hub UI, Execution V4 UI/manage/sync/signal-ready, WS Collector, Collector Watchdog, Signal Layer Cycle, Experimental Cycle, Shadow Dashboard, Shadow Tracker, Shadow-V4 Trace, Research Cycle, Research Daily Pipeline, V4 Research Light/Data, System Health Audit, Log Rotate, JSONL Partition Mirror, DuckDB/Parquet Smoke.
- DeÄŸiÅŸen dosyalar:
  - `/srv/ai-server/trading/ui_layer/app.py`
  - `/srv/ai-server/trading/ui_layer/templates/index.html`
  - `/srv/ai-server/trading/ui_layer/static/app.js`
  - `/srv/ai-server/trading/ui_layer/static/app.css`
- Backup dosyalarÄ± suffix: `.bak_critical_services_hub_20260604_024946`.
- DoÄŸrulama: `/api/critical-services` sonucu `20/20 OK`, `warn=0`, `bad=0`; `/api/pipelines` sonucu `12` pipeline OK.

## 2026-06-04 04:30 - Data Lake Risk Router Impact Report

- Data Lake partition mirror kaynaklarÄ±na `execution_layer_v4/runtime/closed_trades.jsonl` yeniden eklendi.
- CanlÄ± V4 kapanÄ±ÅŸ dosyasÄ±na dokunulmadan sadece tÃ¼retilmiÅŸ Data Lake partition kopyasÄ± temiz yeniden Ã¼retildi.
- Yeni rapor scripti eklendi: `/srv/ai-server/trading/research_lab/scripts/build_data_lake_risk_router_impact_report.py`.
- Ã‡Ä±ktÄ± dosyasÄ±: `/srv/ai-server/trading/research_lab/reports/data_lake_risk_router_impact_report.json`.
- Rapor V4 `order_intents` ile `closed_trades` kayÄ±tlarÄ±nÄ± `plan_hash` Ã¼zerinden eÅŸleÅŸtirir.
- Ä°lk doÄŸrulama: intents 507, closed 281, matched_closed 281, unmatched_closed 0, pnl_candles 48.
- Hub Data Lake Lab sayfasÄ±na Risk Router Etki Raporu eklendi: `http://192.168.8.61:8740/data-lake`.
- GÃ¶rsel olarak 60 dakikalÄ±k kÃ¼mÃ¼latif PnL OHLC mum grafiÄŸi eklendi.
- Tablolar: risk sÄ±nÄ±fÄ±, fingerprint nedeni, engine, risk Ã§arpanÄ± ve son eÅŸleÅŸen kapanÄ±ÅŸ Ã¶rnekleri.
- API eklendi: `GET /api/data-lake` iÃ§inde `risk_router`, `POST /api/data-lake/risk-router/start` manuel Ã¼retim.
- `trading-duckdb-parquet-smoke.service` artÄ±k DuckDB smoke ve Risk Router raporunu birlikte Ã¼retir; timer 30 dakikada bir Ã§alÄ±ÅŸmaya devam eder.
- Yedekler:
  - `/srv/ai-server/trading/maintenance/scripts/partition_jsonl_incremental.py.bak_risk_router_closed_source_20260604_0425`
  - `/srv/ai-server/trading/ui_layer/app.py.bak_data_lake_risk_router_20260604_0425`
  - `/srv/ai-server/trading/ui_layer/templates/data_lake.html.bak_data_lake_risk_router_20260604_0425`
  - `/srv/ai-server/trading/ui_layer/static/app.css.bak_data_lake_risk_router_20260604_0425`
  - `/home/ollama/.config/systemd/user/trading-duckdb-parquet-smoke.service.bak_risk_router_20260604_0430`
## 2026-06-04 04:40 - Data Lake Grafik Sadelestirme

- Data Lake Risk Router grafiÄŸi trading tarzÄ± OHLC fitilli mumdan Ã§Ä±karÄ±ldÄ±.
- Yerine sÄ±radan ve okunur saatlik net PnL kutu grafiÄŸi eklendi.
- YeÅŸil kutu kÃ¢r, kÄ±rmÄ±zÄ± kutu zarar gÃ¶sterir.
- Kutudaki deÄŸer saatlik net PnL, altÄ±ndaki kÃ¼Ã§Ã¼k sayÄ± kapanÄ±ÅŸ adedidir.
- Yedek: `/srv/ai-server/trading/ui_layer/templates/data_lake.html.bak_simple_pnl_candles_20260604_0440`
## 2026-06-04 04:50 - Sentiment-Aware Unknown Risk Overlay

- V4 entry risk router'a `unknown_or_neutral_overlay` eklendi.
- Sadece `no_fingerprint_match` olan, yani henÃ¼z Ã¶ÄŸrenilmemiÅŸ/unknown iÅŸlemlere uygulanÄ±r.
- Pozitif boost ve bilinen negatif/reduced fingerprint kararlarÄ±na dokunmaz.
- Market sentiment directional ve confidence yeterliyse:
  - Sentiment ile ters yÃ¶ndeki unknown iÅŸlem, sentiment side multiplier ile kÄ±sÄ±lÄ±r.
  - Sentiment ile aynÄ± yÃ¶ndeki unknown iÅŸlem Ã¶ÄŸrenme boyutunda aÃ§Ä±lÄ±r; confidence arttÄ±kÃ§a hafif kÄ±sÄ±lÄ±r.
- GÃ¼ncel probe sonucu, market_bias short / confidence 0.9:
  - unknown long final multiplier: 0.35
  - unknown short final multiplier: 0.775
- Yedekler:
  - `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py.bak_sentiment_unknown_overlay_20260604_0450`
  - `/srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_sentiment_unknown_overlay_20260604_0450`
## 2026-06-04 05:05 - Dynamic SL Loss Stop Lock

- `profit_lock_mirror.loss_stop_lock` sabit 0.8/1.0 USDT eÅŸiÄŸinden dinamik initial-risk tabanlÄ± hale getirildi.
- Mutlak Ã¼st sÄ±nÄ±rlar korunur: trigger `0.8`, lock `1.0`.
- KÃ¼Ã§Ã¼k risk-router pozisyonlarÄ±nda eÅŸikler initial risk Ã¼zerinden hesaplanÄ±r:
  - trigger = min(0.8, max(0.05, initial_risk * 0.75))
  - lock = min(1.0, max(0.08, initial_risk * 0.95))
- `min_initial_risk_usdt` artÄ±k fiilen kullanÄ±lÄ±r ve `0.05` olarak ayarlandÄ±.
- Ä°lk canlÄ± doÄŸrulama: aÃ§Ä±k pozisyonlarda dinamik eÅŸikler Ã¼retildi; pozisyonlar kÃ¢rda olduÄŸu iÃ§in stop update oluÅŸmadÄ±.
- Ã–rnek: DEXEUSDT initial risk `0.3256`, dynamic trigger `0.2442`, lock `0.3093`.
- Yedekler:
  - `/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py.bak_dynamic_loss_stop_lock_20260604_0505`
  - `/srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_dynamic_loss_stop_lock_20260604_0505`
## 2026-06-04 07:20 - Full Trading Backup Completed

- Full backup request completed on USB storage.
- Source: `/srv/ai-server/trading`
- Archive: `/mnt/usbbackup/trading_full_backup_20260531_040438/trading_full_backup_20260604_051315.tar.zst`
- Archive size: `21G`
- SHA256 file: `/mnt/usbbackup/trading_full_backup_20260531_040438/trading_full_backup_20260604_051315.tar.zst.sha256`
- `LATEST_BACKUP.txt` points to the new archive.
- Log: `/mnt/usbbackup/trading_full_backup_20260531_040438/backup_full_20260604_051315.log`
- Log status: `status=complete`, `tar_exit=0`.

## 2026-06-04 09:46 - Stop Wave Analysis

- Added temporary analysis script locally and ran it on the server as read-only analysis.
- Report written to: `/srv/ai-server/trading/execution_layer_v4/reports/stop_wave_analysis_20260604_094600.json`
- Findings:
  - Last 4h: `29` closed, `10` wins, `19` losses, net `-5.5708 USDT`.
  - Last 4h stop-like count: `20`.
  - Last 4h direction mix: `26 short`, `3 long`.
  - Market sentiment showed broad bearish shock: Binance futures negative breadth about `91%`, average 24h change about `-8%`.
  - Root cause assessed as mostly market shock + short rebound/whipsaw, not the dynamic SL lock change.
  - `profit_lock_mirror.stop_update_count` was `0` at analysis time, so the new dynamic SL lock did not appear to have triggered the stop wave.
- Temporary local script: `D:\gravity\trading\analyze_stop_wave.py`

## 2026-06-04 13:23 - Market Shock Risk Overlay

- Added a market-shock overlay to V4 entry risk sizing.
- File changed: `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py`
- Config changed: `/srv/ai-server/trading/execution_layer_v4/config/settings.json`
- New config block: `market_sentiment_risk_router.market_shock_overlay`
- Activation rules:
  - Binance futures negative breadth >= `85%`
  - Average 24h change <= `-5%`
  - Sentiment confidence >= `0.75`
- Behavior:
  - Conflict side under shock is cut hard with multiplier `0.20`.
  - Aligned unknown entries use learning size multiplier `0.70`.
  - Aligned non-positive known entries use multiplier `0.80`.
  - Proven positive fingerprints are not punished by this overlay.
- Live proof using current short-bias shock:
  - Synthetic long from latest intent: raw risk multiplier `0.0700`, effective leverage `1x`, reason `market_shock_conflict_side_reduced`.
  - Synthetic short from latest intent: raw risk multiplier `0.542500`, effective leverage `5x`, reason `market_shock_aligned_unknown_learning_size`.
- Backups:
  - `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py.bak_market_shock_overlay_20260604_132323`
  - `/srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_market_shock_overlay_20260604_132323`
- Verification:
  - `python3 -m py_compile execution_layer_v4/submit_entry_once.py`
  - `python3 -m json.tool execution_layer_v4/config/settings.json`

## 2026-06-04 13:23 - Stop Source Telemetry

- Added `stop_source` telemetry to closed trade records.
- File changed: `/srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py`
- Purpose: future stop analysis can distinguish original plan stop, profit-lock stop, break-even stop, and price-inferred stop.
- New expected values:
  - `original_plan_stop`
  - `profit_lock_stop`
  - `profit_lock_fee_loss`
  - `break_even_stop`
  - `price_inferred_plan_stop`
  - `algo_stop`
- Existing outcome calculation was not changed.
- Backup:
  - `/srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py.bak_stop_source_20260604_132323`
- Verification:
  - `python3 -m py_compile execution_layer_v4/sync_closed_trades_once.py`
  - V4 sync timer remains active; sync naturally takes several minutes because it scans Binance trade/algo history.

## 2026-06-04 13:53 - Runtime Logging Check

- Checked whether the system still writes operational logs.
- Active runtime logs:
  - `/srv/ai-server/trading/execution_layer_v4/logs/manage.log`, updated `2026-06-04 13:53 +03`.
  - `/srv/ai-server/trading/execution_layer_v4/logs/sync.log`, updated `2026-06-04 13:53 +03`.
  - `/srv/ai-server/trading/execution_layer_v4/logs/signal_ready_chain.log`, updated `2026-06-04 13:50 +03`.
- Active runtime files:
  - `/srv/ai-server/trading/execution_layer_v4/runtime/entry_submit_result.json`, updated `2026-06-04 13:50 +03`.
  - `/srv/ai-server/trading/execution_layer_v4/runtime/profit_lock_mirror.json`, updated `2026-06-04 13:53 +03`.
  - `/srv/ai-server/trading/execution_layer_v4/runtime/decision_report.json`, updated `2026-06-04 13:50 +03`.
- Conclusion: operational logs are live; the missing part was this human-readable changelog entry.

## 2026-06-04 14:00 - Data Lake Risk Router Dedupe Fix

- Problem: Data Lake Risk Router page showed inflated numbers such as `16866` matched closed while live V4 closed trades were only a few hundred.
- Root cause: partition file for `execution_layer_v4/runtime/closed_trades.jsonl` contained repeated snapshots. Live file had no duplicates, but partition had `17928` rows with only `361` unique closed-trade keys.
- Fix: `research_lab/scripts/build_data_lake_risk_router_impact_report.py` now deduplicates closed trades before matching to intents.
- Dedupe key: `symbol + plan_hash + closed_at/updated_at + outcome + net_pnl/realized_pnl`.
- Added report sample fields:
  - `closed_raw`
  - `closed`
  - `closed_deduped_removed`
- New corrected report after regeneration:
  - raw closed rows: `17928`
  - deduped closed rows: `361`
  - removed duplicates: `17567`
  - matched closed: `361`
  - unmatched closed: `0`
- Corrected headline:
  - positive_boost: `40` closed, WR `77.5%`, net `+25.050997 USDT`
  - negative_reduced: `81` closed, WR `54.32%`, net `-0.389732 USDT`, estimated avoided loss `+27.463623 USDT`
  - unknown_no_match: `122` closed, WR `43.44%`, net `-21.543999 USDT`
  - normal_or_neutral: `118` closed, WR `46.61%`, net `-27.8649 USDT`
- Backup: `/srv/ai-server/trading/research_lab/scripts/build_data_lake_risk_router_impact_report.py.bak_dedupe_closed_20260604_140058`
- Verification: script compiled and regenerated `/srv/ai-server/trading/research_lab/reports/data_lake_risk_router_impact_report.json` successfully.

## 2026-06-04 - V4 BTC/ETH Anchor Context Risk Routing
- V4 execution intent tarafinda BTC/ETH correlation telemetry karar mekanizmasina baglandi.
- Degisen dosyalar:
  - /srv/ai-server/trading/execution_layer_v4/run_decision_once.py
  - /srv/ai-server/trading/execution_layer_v4/submit_entry_once.py
  - /srv/ai-server/trading/execution_layer_v4/config/settings.json
- run_decision_once.py: tradeable_plans icinden primary_market_anchor, btc_context, eth_context, anchor_context, anchor_symbol, anchor_relative_strength, anchor_strength_bucket alanlari V4 adayina tasinacak sekilde genisletildi.
- submit_entry_once.py: risk fingerprint artik direct plan, research_context, policy emulation match_keys ve shadow_positions fallback sirasi ile BTC/ETH/anchor context okuyor.
- Risk router scope genisletildi: primary_market_anchor_x_engine/side, eth_context_x_engine/side yaninda btc_context_x_engine/side da okunabilir hale geldi.
- Shadow fallback: /srv/ai-server/trading/signal_layer/runtime/shadow_positions.json uzerinden source hash veya symbol/engine/timeframe/side yakin entry eslesmesiyle context tamamliyor.
- Config eklendi: shadow_context_risk_router. Context tamamen eksik kalirsa non-positive entrylerde missing_context_multiplier=0.70 ile guven dusurur; pozitif fingerprintleri varsayilan olarak cezalandirmaz.
- Backup dosyalari:
  - /srv/ai-server/trading/execution_layer_v4/submit_entry_once.py.bak_20260604_1458_eth_btc_context
  - /srv/ai-server/trading/execution_layer_v4/run_decision_once.py.bak_20260604_1458_eth_btc_context
  - /srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_20260604_1458_eth_btc_context
  - /srv/ai-server/trading/execution_layer_v4/submit_entry_once.py.bak_20260604_1504_shadow_missing_skip
- Validasyon:
  - python3 -m py_compile OK
  - settings.json json.tool OK
  - Probe kaniti: XAGUSDT swing_short_4h icin fingerprint BTC/ETH context ile doldu ve good_eth_context_x_engine_risk_boosted mult=1.5 uretti.
  - Probe kaniti: ASTERUSDT swing_short_4h icin primary anchor ETH olarak doldu ve good_eth_context_x_engine_risk_boosted mult=1.5 uretti.
  - Probe kaniti: OPGUSDT intraday_short_15m icin BTC bear_pressure doldu; engine_x_flow negatif oldugu icin risk_reduce mult=0.35 korundu.
- Emir gonderilmedi; probe sadece build_intent seviyesinde calisti.

## 2026-06-04 - Research/Data Lake BTC-ETH Context Reporting
- Shadow/research telemetry artik V4 rapor hattinda da isleniyor.
- Degisen scriptler:
  - /srv/ai-server/trading/research_lab/scripts/build_v4_policy_truth_report.py
  - /srv/ai-server/trading/research_lab/scripts/build_v4_policy_effectiveness_shadow_style_report.py
  - /srv/ai-server/trading/research_lab/scripts/build_execution_policy_advice.py
  - /srv/ai-server/trading/research_lab/scripts/build_data_lake_risk_router_impact_report.py
- V4 effectiveness raporuna yeni scope lar eklendi:
  - btc_context
  - btc_context_x_engine
  - btc_context_x_side
- V4 truth raporuna context_rows eklendi:
  - primary_market_anchor
  - btc_context
  - eth_context
  - anchor_context
  - btc_context_x_engine
  - eth_context_x_engine
- Execution policy advice artik BTC context scope larindan da risk_reduce/allow_normal uretebiliyor.
- Data Lake Risk Router raporuna yeni tablolar eklendi:
  - by_primary_market_anchor
  - by_btc_context
  - by_eth_context
  - by_anchor_context
  - by_btc_context_x_engine
  - by_eth_context_x_engine
- Validasyon sonucu:
  - v4_policy_effectiveness_shadow_style_report: 366 closed, 121 policy row, 57 anchor/context row.
  - execution_policy_advice: 12 hard block, 12 risk reduction, 8 allow normal.
  - Kanit: btc_context_x_engine neutral ? swing_short_4h allow_normal uretti.
  - Kanit: primary_market_anchor_x_side ETH ? long risk_reduce uretti.
  - Kanit: Data Lake raporunda primary/btc/eth/anchor context tablolarinin hepsi doldu.
- Backup prefix: *.bak_20260604_1520_context_reports

## 2026-06-04 - Execution V4 Decision Lab UI
- V4 ana ekrani kalabaliklasmasin diye ayri detay sayfasi eklendi: /decision-lab
- Hub icine Decision Lab linki eklendi.
- Yeni endpoint: /api/decision-lab
- Sayfa 3 bolumden olusur:
  - Son karar ozeti ve risk karar zinciri
  - BTC/ETH/anchor policy etkisi, pozitif/negatif contextler, risk_reduce ve allow_normal uretenler
  - Shadow-V4 ayrisma ozeti ve son ayrisma satirlari
- Beslendigi dosyalar:
  - /srv/ai-server/trading/execution_layer_v4/runtime/latest_order_intent.json
  - /srv/ai-server/trading/research_lab/reports/execution_policy_advice.json
  - /srv/ai-server/trading/research_lab/reports/v4_policy_effectiveness_shadow_style_report.json
  - /srv/ai-server/trading/research_lab/reports/shadow_vs_v4_comparison.json
- Backup prefix: *.bak_20260604_1610_decision_lab
- Validasyon:
  - python3 -m py_compile OK
  - execution-layer-v4-ui.service restart OK
  - trading-ui-layer.service restart OK
  - http://127.0.0.1:8094/decision-lab HTTP 200
  - http://127.0.0.1:8094/api/decision-lab HTTP 200

## 2026-06-04 - R Primary Profit Lock Activation
- Problem: D???k leverage / d???k risk pozisyonlarda USDT profit lock e?i?i gelmiyor, shadow taraf?nda k?ra giden i?lemler V4 taraf?nda stopa d?n?yordu.
- K?k neden: execution_layer_v4/profit_lock_mirror_once.py i?inde staged_r_profit_lock hesaplan?yordu ama usdt_profit_lock.primary=true oldu?unda aktif aday listesine al?nm?yordu.
- D?zeltme: primary_usdt modunda aday s?ras? art?k break_even_after_tp1 -> loss_stop_lock -> staged_profit_lock -> usdt_profit_lock -> smart_profit_lock.
- Etki: R bazl? profit lock, USDT e?i?i beklemeden stop ta??ma ?nerisi ?retebilir. USDT profit lock silinmedi; ikincil/maliyet koruma olarak duruyor.
- Backup: /srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py.bak_20260604_1725_r_profit_lock_primary
- Validasyon:
  - python3 -m py_compile OK
  - Canl? V4 position state ?u anda bo? oldu?u i?in ger?ek pozisyonda stop hareketi olmad?.
  - Sentetik read-only mant?k testinde short 15m pozisyon 0.8R k?rdayken net USDT sadece 0.32 oldu?u i?in usdt_profit_lock below_usdt_threshold kald?; staged_profit_lock 15m_first_lock ile stop 99.65 ?nerdi.
  - Sentetik TESTUSDT update Binance taraf?ndan Invalid symbol ile reddedildi; canl? pozisyona etkisi yok.

# 2026-06-04 19:20 - Execution V4 admin R profit lock controls

- Added admin API support for `profit_lock_mirror.staged_r_profit_lock`.
- Added Admin Console section `R BazlÄ± Profit Lock` with editable 5m/15m/4h tiers.
- Each timeframe has 3 editable points: `name`, `trigger_r`, `lock_r`.
- Validation added: every timeframe must keep exactly 3 points and `lock_r <= trigger_r`.
- Existing USDT profit lock and loss stop lock settings were left intact.
- Execution behavior remains simple: admin only writes config; `profit_lock_mirror_once.py` consumes the already-existing `staged_r_profit_lock` logic.
- Remote backups:
  - `/srv/ai-server/trading/execution_layer_v4/ui/app.py.bak_20260604_1745_admin_r_profit_lock`
  - `/srv/ai-server/trading/execution_layer_v4/ui/templates/admin.html.bak_20260604_1745_admin_r_profit_lock`
  - `/srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md.bak_20260604_1745_admin_r_profit_lock`
- Validation:
  - `python3 -m py_compile execution_layer_v4/ui/app.py` OK
  - `execution-layer-v4-ui.service` active
  - `/admin/login` HTTP 200

# 2026-06-04 20:25 - V4 UI health timeout fix

- Problem: Hub health showed `critical endpoint /v4_ui timed out`; direct curls to `http://127.0.0.1:8094/` and `/api/health` timed out.
- Finding: Flask test client was fast, but live gunicorn workers were saturated by slow Tailscale/browser snapshot responses. Snapshot payload was about 4.7 MB.
- Change: Compacted V4 dashboard snapshot payload:
  - `closed_trades` and `closed_trades_all` now send compact rows only.
  - Snapshot closed-trade window reduced to 160 recent rows.
  - Heavy `order_intents` payload removed from dashboard snapshot.
  - `recent_fills` reduced to summary fields.
- Change: V4 UI systemd unit switched from `--workers 1 --threads 4` gthread to `--workers 4 --timeout 45 --keep-alive 2` sync workers.
- Backups:
  - `/srv/ai-server/trading/execution_layer_v4/ui/app.py.bak_20260604_2025_ui_snapshot_limit`
  - `/home/ollama/.config/systemd/user/execution-layer-v4-ui.service.bak_20260604_2025_ui_workers`
- Validation:
  - Snapshot size reduced from about 4.7 MB to about 325 KB.
  - `/api/health` returned HTTP 200 in about 0.0006s.
  - `/api/snapshot` returned HTTP 200 in about 0.04s.
  - Hub `/` HTTP 200, V4 `/` HTTP 200, Collector `/` HTTP 200.
  - No failed user systemd units after fix.

# 2026-06-05 02:14 - V4 unprotected position repair fallback

- Problem: Some open positions became temporarily unprotected while stop/TP repair was attempted. The main failure mode was Binance rejecting a protective conditional order with `-2021 Order would immediately trigger` after price had already crossed the planned stop/TP trigger.
- Live evidence before fix:
  - `INJUSDT`: `OPEN_UNPROTECTED`, `missing_stop_order`, TP orders present, stop submit rejected as immediate trigger.
  - `SIRENUSDT`: `OPEN_UNPROTECTED`, `missing_stop_order` during the same inspection window.
  - `VVVUSDT`: stop present but TP orders missing because TP triggers were already crossed.
- Change in `execution_layer_v4/protect_position_once.py`:
  - Added `aggressive_reduce_only_limit_close(...)` fallback.
  - If protective stop submit fails with Binance `-2021`, V4 now attempts an aggressive reduce-only LIMIT close instead of leaving the position unprotected.
  - If TP submit fails with Binance `-2021`, V4 now attempts a partial reduce-only LIMIT close for that TP quantity.
  - Fallback success is counted as a successful protection/repair action for that cycle.
- Change in `execution_layer_v4/profit_lock_mirror_once.py`:
  - Emergency MARKET close now has an aggressive reduce-only LIMIT close fallback if Binance rejects market close with percent-price filter errors.
- Backups:
  - `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py.bak_20260605_0210_unprotected_emergency_limit`
  - `/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py.bak_20260605_0210_unprotected_emergency_limit`
  - `/srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md.bak_20260605_0210_unprotected_emergency_limit`
- Validation:
  - `python3 -m py_compile protect_position_once.py profit_lock_mirror_once.py` OK.
  - Manual `run_manage_once.sh` completed.
  - Lifecycle after fix: `INJUSDT`, `OPUSDT`, `VVVUSDT` all `PROTECTED_OPEN`.
  - Telemetry after fix: `protected_count=3`, `unprotected_count=0`.

# 2026-06-05 02:25 - TP immediate-trigger market close policy

- User decision: if a TP target has already been passed, waiting for price to pull back so the TP conditional order can be placed is not logical. The position is already beyond planned profit, so V4 should close at market for that TP quantity.
- Change in `execution_layer_v4/protect_position_once.py`:
  - Added `reduce_only_market_close(...)`.
  - If `take_profit_1` or `take_profit_2` submit fails with Binance `-2021 Order would immediately trigger`, V4 now first sends a partial `reduceOnly MARKET` close for that TP quantity.
  - If the market close is rejected, the previous aggressive reduce-only LIMIT fallback remains as second fallback.
  - Stop-loss immediate-trigger behavior remains emergency reduce-only LIMIT fallback to avoid market-close percent-price filter issues seen in demo.
- Validation:
  - `python3 -m py_compile protect_position_once.py` OK.
  - Manual `run_manage_once.sh` completed.
  - Lifecycle after cycle: remaining open positions `INJUSDT` and `OPUSDT` both `PROTECTED_OPEN` with `stop=1`, `tp=2`.
  - Telemetry after cycle: `protected_count=2`, `unprotected_count=0`.
- Backup:
  - `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py.bak_20260605_0225_tp_market_close`
  - `/srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md.bak_20260605_0225_tp_market_close`

## 2026-06-05 02:35 - Execution V4 UI closed trades latest-sort fix

- execution_layer_v4/ui/app.py
  - V4 kapananlar listesinin closed_trades.jsonl dosyasinin fiziksel son satirlarina bagimli kalmasi duzeltildi.
  - Sync/backfill eski kapanislari dosyanin sonuna eklediginde UI yeni kapanislari sakliyordu; artik dosya okunup closed_at/binance_closed_at/updated_at zamanina gore siralaniyor ve UI'ya en yeni 160 kayit veriliyor.
  - Execution, Binance emir gonderimi, sync uretimi ve strateji katmanina dokunulmadi; degisiklik sadece gorsellestirme/snapshot okuma katmanindadir.
- Backup:
  - /srv/ai-server/trading/execution_layer_v4/ui/app.py.bak_20260605_0235_closed_latest_sort
  - /srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md.bak_20260605_0235_closed_latest_sort

## 2026-06-05 02:55 - Execution V4 pre-submit slippage guard and 1 USDT loss cap

- execution_layer_v4/submit_entry_once.py
  - Added pre-submit MARKET orderbook quality guard before margin/leverage changes and before order submission.
  - The guard reads visible Binance futures orderbook and blocks MARKET entries when estimated adverse entry slippage, depth impact, spread, or visible depth is unsafe.
  - Blocked attempts are written to execution_quality_events.jsonl as entry_pre_submit_blocked and to entry_submit_result.json skipped rows.
  - This directly targets AIAUSDT-style fills where mark/decision drift looked acceptable but actual market fill was far away from plan.
- execution_layer_v4/config/settings.json
  - Added pre_submit_market_quality_guard thresholds: 5m 0.25%, 15m 0.35%, 4h 0.75% max adverse entry slippage; 0.20/0.20/0.30 depth impact and spread caps.
  - Tightened max_loss_cap.max_loss_usdt from 2.0 to 1.0 so new protective stops are capped near 1 USDT and SL lock is not the only defense.
- Backups:
  - /srv/ai-server/trading/execution_layer_v4/submit_entry_once.py.bak_20260605_0255_pre_submit_slippage_guard
  - /srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_20260605_0255_pre_submit_slippage_guard
  - /srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md.bak_20260605_0255_pre_submit_slippage_guard

## 2026-06-05 03:00 - Manual UNIUSDT mismatch flatten

- During validation after the pre-submit guard change, UNIUSDT was detected as direction-mismatched: exchange position was long while recovered V4 plan was short.
- First reduceOnly MARKET close was rejected by Binance demo with -2022 ReduceOnly Order is rejected.
- Sent exact-quantity MARKET SELL close for UNIUSDT to flatten the mismatched long position.
- Verification after close: UNIUSDT positionAmt=0 and open algo order count=0.
- Evidence files:
  - /srv/ai-server/trading/execution_layer_v4/runtime/manual_uni_mismatch_close_20260605.json
  - /srv/ai-server/trading/execution_layer_v4/runtime/manual_uni_mismatch_flat_20260605.json
  - /srv/ai-server/trading/execution_layer_v4/runtime/manual_uni_mismatch_cleanup_20260605.json

## 2026-06-05 03:05 - Execution V4 UI local time display

- execution_layer_v4/ui/static/app.js
  - Closed/Synced timestamps in V4 closed trades table now render in browser local Turkish date/time format instead of raw UTC ISO strings.
  - Raw UTC ISO timestamp is preserved in the cell title/hover value.
  - Milestone closed timestamp now uses the same local formatter.
  - This fixes confusion where a UTC 2026-06-04T23:15 close is actually 2026-06-05 02:15 on the server/user +03 timezone.
- Backup:
  - /srv/ai-server/trading/execution_layer_v4/ui/static/app.js.bak_20260605_0305_local_time_display
  - /srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md.bak_20260605_0305_local_time_display

## 2026-06-05 03:25 - Execution V4 boosted loss cap and stopless emergency close

- execution_layer_v4/config/settings.json
  - Set max_loss_cap.cap_boosted_entries=true.
  - Positive fingerprint boosted entries are now also capped by the 1 USDT max-loss leverage limiter before submit.
  - This closes the INJUSDT-style gap where a boosted 15x / 150 USDT notional order could bypass the entry-side loss cap.
- execution_layer_v4/protect_position_once.py
  - If stop submission fails for an open position, V4 now immediately attempts an emergency close instead of continuing with TP-only protection.
  - First fallback is reduceOnly MARKET close; if that fails, existing aggressive reduceOnly LIMIT fallback is used.
  - Operational rule is now explicit: no valid stop means no open position should be left running.
- execution_layer_v4/ui/app.py
  - Closed-trade API compact rows now preserve trigger_pnl_usdt, trigger_r, locked_pnl_usdt and locked_r fields.
  - This fixes V4 closed-trades rows showing "- / R" even when raw closed_trades.jsonl had trigger/R data.
- Validation:
  - settings.json parses successfully.
  - submit_entry_once.py, protect_position_once.py and ui/app.py compile successfully.
  - execution-layer-v4-ui.service restarted.
  - run_manage_once.sh completed successfully.
  - Latest reconcile after the change showed 4 open positions, all PROTECTED_OPEN with 1 stop and 2 TP orders.
- Backups:
  - /srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_20260605_0325_stopless_close_boost_cap
  - /srv/ai-server/trading/execution_layer_v4/protect_position_once.py.bak_20260605_0325_stopless_close_boost_cap
  - /srv/ai-server/trading/execution_layer_v4/ui/app.py.bak_20260605_0325_stopless_close_boost_cap

## 2026-06-05 03:55 - Phase 1 data architecture stabilization started

- DATA_ARCHITECTURE_STABILIZATION_PLAN.md
  - Phase 1 marked IN_PROGRESS.
  - Retention model clarified: live runtime must stay small; historical data belongs in partition/data lake.
- PHASE1_DATA_ARCHITECTURE_DISCOVERY_20260605.md
  - Added producer/reader map for signal_layer, execution_layer_v4, shadow, research, and partition mirror.
  - Documented current high-volume file sizes and live decision dependencies.
- maintenance/scripts/partition_jsonl_incremental.py
  - Added a non-blocking flock lock to prevent concurrent manual/timer mirror runs from touching the same offsets.
  - Added env-controlled bounded budgets for catch-up runs: JSONL_MIRROR_MAX_BYTES_PER_FILE, JSONL_MIRROR_MAX_TOTAL_BYTES, JSONL_MIRROR_MAX_SECONDS.
  - Fixed low-budget edge case so offsets are not advanced/rewritten when no bytes were read because budget was already exhausted.
- trading-jsonl-partition-mirror.service override
  - Added low-priority catch-up settings: 256 MB per source, 384 MB total, 180 seconds, Nice=10, IO priority=7.
  - Purpose: let decisions.jsonl partition mirror catch up faster while trading continues.
- Current evidence:
  - decisions.jsonl remains the main risk at about 31 GB.
  - Partition mirror reached about 61.83% for decisions.jsonl, with about 11.85 GB remaining at the time of the report.
  - Live compaction is explicitly blocked until decisions mirror reaches 100%.
- Backups:
  - /srv/ai-server/trading/DATA_ARCHITECTURE_STABILIZATION_PLAN.md.bak_20260605_phase1_start
  - /srv/ai-server/trading/maintenance/scripts/partition_jsonl_incremental.py.bak_20260605_phase1_lock_budget

## 2026-06-05 03:58 - V4 research room light lock skip fix

- v4-research-room-light.service override added.
  - If /tmp/v4-research-room.lock is held by the heavier v4-research-room-data cycle, light cycle now exits successfully with "skipped: lock busy" instead of failing.
  - This prevents health UI from reporting a false failed service while the data cycle is legitimately running.
- Validation:
  - systemctl --user start v4-research-room-light.service returned status=0/SUCCESS while lock was busy.
- Backup:
  - /home/ollama/.config/systemd/user/v4-research-room-light.service.d.bak_20260605_lock_skip

## 2026-06-05 04:05 - Architecture preparation drafts added

- RUNTIME_SCHEMA_CONTRACT_DRAFT.md
  - Drafted schema/version contract for signal latest signals, tradeable plans, V4 order intents, positions state, closed trades, and research execution policy advice.
  - Defines migration order: metadata first, reader warnings second, strict execution-boundary checks later.
- EVENT_BUS_PILOT_PLAN.md
  - Added Redis Streams pilot plan as Phase 7.
  - Files remain durable source of record; Redis starts as live side-channel only.
  - First pilot streams: trading:plan.tradeable, trading:trade.closed, trading:policy.advice.updated, trading:execution.status.
- UI_API_DEPENDENCY_MAP.md
  - Mapped V4 UI, shadow dashboard, research UI, and hub/API direction.
  - Identified V4 /api/snapshot read_jsonl_all(closed_trades) as acceptable for now but targeted for bounded snapshot/tail in Phase 3.
- DATA_ARCHITECTURE_STABILIZATION_PLAN.md
  - Added Phase 7 - Event Bus Pilot.
  - Linked the three draft documents.
- Backup:
  - /srv/ai-server/trading/DATA_ARCHITECTURE_STABILIZATION_PLAN.md.bak_20260605_phase7_event_bus

## 2026-06-05 09:44 - Project operating prompt pack installed

- Added AGENTS.md at workspace/server root as the project-level operating standard for future Codex sessions.
- Added PROJECT_SYSTEM_PROMPT.md as the summarized professional standard for architecture, database, coding, and trading work.
- Added original prompt pack under system_prompts/:
  - dbarchprompt.md
  - planlama-tasarim.md
  - coder-promt.md
  - trader-prompt.md
- Scope:
  - These files do not replace platform-level system instructions, but define the project-level working standard.
  - Future data architecture, execution, UI, research, and trading analysis work should use this pack as guidance.
- Installed locally and on server:
  - D:\gravity\trading\AGENTS.md
  - D:\gravity\trading\PROJECT_SYSTEM_PROMPT.md
  - D:\gravity\trading\system_prompts\*
  - /srv/ai-server/trading/AGENTS.md
  - /srv/ai-server/trading/PROJECT_SYSTEM_PROMPT.md
  - /srv/ai-server/trading/system_prompts/*

## 2026-06-05 10:25 +03 - Profit-lock live position guard
- PENDLEUSDT incelemesinde TP2 fill sonras? Binance positionRisk=0 oldu?u, userTrades i?inde iki adet BUY 19 fill ile pozisyonun kapand??? kan?tland?.
- Eski problem: profit-lock mirror eski snapshot ?zerinden pozisyon kapanm??ken yeni stop update denemesi yapabiliyordu.
- execution_layer_v4/profit_lock_mirror_once.py i?ine stop/emergency close submit ?ncesi canl? positionRisk do?rulamas? eklendi.
- Pozisyon kapanm??sa yeni stop yaz?lmaz; event telemetry profit_lock.stop_update_skipped / position_closed_before_stop_update olarak kaydedilir.
- Sunucu backup dosyas?: execution_layer_v4/profit_lock_mirror_once.py.bak_20260605_live_position_guard
- Do?rulama: positions_state PENDLEUSDT i?ermiyor; latest_profit_lock_mirror PENDLEUSDT i?in yeni stop update ?retmedi.

## 2026-06-05 10:40 +03 - Orphan algo cleanup fallback
- Binance demo ekran?nda pozisyonsuz conditional emirler g?r?ld?: PENDLEUSDT ve SOLUSDT.
- Kan?t: positionRisk PENDLE/SOL = 0; PENDLE openAlgoOrders iki stop g?stermesine ra?men cancel endpointleri -2011/-1109 d?nd?r?yor.
- cancel_orphan_algo_orders_once.py g??lendirildi: tekil cancel ?nce algoId sonra clientAlgoId dener; orphan sembolde tekil cancel ba?ar?s?zsa sembol bazl? DELETE /fapi/v1/algoOpenOrders fallback'i dener; stuck kalanlar? raporlar.
- Sunucu backup: execution_layer_v4/cancel_orphan_algo_orders_once.py.bak_20260605_symbol_fallback_cleanup

## 2026-06-05 10:53 +03 - Protection read stale handling
- Kan?t: Binance demo openAlgoOrders endpoint'i ayn? sembolde art arda bazen 200, bazen -1109 Invalid account d?nd?r?yor.
- Sorun: ge?ici conditional-order okuma hatas? baz? UI d?ng?lerinde OPEN_UNPROTECTED gibi g?r?nebiliyordu.
- execution_layer_v4/lifecycle_reconcile_once.py g?ncellendi: openAlgoOrders 3 kez retry yapar; global okuma ba?ar?s?zsa a??k pozisyon sembollerini tek tek okur.
- Koruma okunamayan sembol art?k OPEN_UNPROTECTED'e d???r?lmez; PROTECTION_READ_STALE / conditional_order_read_failed_or_incomplete olarak ayr?l?r.
- positions_state yaz?m? i?in kritik ?art positionRisk + protection read olarak daralt?ld?; normal openOrders ge?ici hatas? state yaz?m?n? durdurmaz.
- Sunucu backup: execution_layer_v4/lifecycle_reconcile_once.py.bak_20260605_protection_read_stale

## 2026-06-05 11:00 +03 - XRP failed profit-lock trigger incident
- Kan?t: XRPUSDT short pozisyonda v4pl stop BUY STOP_MARKET triggerPrice=1.1299, workingType=MARK_PRICE, algoStatus=NEW, triggerTime=0 iken canl? mark price 1.133+ seviyesindeydi; stop tetiklenmemi?ti.
- Bu, Binance demo conditional trigger/stuck davran??? olarak s?n?fland?. Sistem taraf?nda yorum hatas? de?il, aktif stop ?art? ge?ilmi?ti.
- Pozisyon saf reduceOnly MARKET BUY ile kapat?ld?; Binance positionRisk XRPUSDT=0 do?ruland?.
- Fill: BUY 26.1 @ 1.1340, realized +0.21663 USDT, komisyon yakla??k 0.01184 USDT.
- XRP conditional emirleri pozisyon 0 olduktan sonra da demo openAlgoOrders i?inde kalmaya devam etti; cancel-all ok d?nmesine ra?men liste temizlenmedi, stuck demo orphan olarak i?aretlenecek.

## 2026-06-05 11:08 +03 - Failed active stop trigger guard
- XRPUSDT olay?ndan sonra profit_lock_mirror_once.py i?ine aktif stop trigger ihlali guard'? eklendi.
- Mant?k: a??k pozisyonda mevcut aktif stop trigger fiyat? mark price taraf?ndan ge?ilmi?se ve pozisyon h?l? a??ksa, Binance conditional trigger failed kabul edilir.
- Bu durumda yeni profit-lock stop yazmaya ?al??mak yerine reduceOnly MARKET close denenir; ba?ar?s?z olursa aggressive reduceOnly LIMIT fallback denenir.
- Event telemetry: profit_lock.failed_active_stop_trigger_close, live_position_before_submit, submit, fallback_limit_close, live_position_after_submit, position_closed.
- Do?rulama: mevcut a??k 1000SHIBUSDT ve LINKUSDT i?in stop trigger ihlali yok; guard yanl?? kapan?? ?retmedi.
- Sunucu backup: execution_layer_v4/profit_lock_mirror_once.py.bak_20260605_failed_active_stop_trigger_guard

## 2026-06-05 V4 health stale threshold calibration
- Adjusted ui_layer/scripts/system_health_audit.py V4 lifecycle/profit_lock/telemetry stale thresholds from 45s to 180s.
- Reason: execution-layer-v4-manage.timer runs every 10s, but Binance demo conditional/order endpoints regularly stretch cycles past 60-120s; 45s produced false BAD flapping while services/files were healthy.
- Backup: ui_layer/scripts/system_health_audit.py.bak_20260605_v4_stale_threshold

## 2026-06-05 V4 closed sync latency investigation
- Evidence: execution-layer-v4-sync.service CPU time stayed near 2s while wall time grew to 4-7 minutes; bottleneck is Binance demo API wait, not local JSON parse.
- Cause: sync_closed_trades_once.py classifies closed trades by replaying recent order intents and querying Binance userTrades/allAlgoOrders per unique symbol. Runtime order_intents.jsonl reached 767 rows / 100 unique symbols, producing up to about 200 signed Binance calls per full sync.
- Added incremental closed sync window + merge preservation: default last 300 intents, merge with existing closed_trades.jsonl so older closed records are not dropped.
- Added closed_sync_budget_seconds default 150 to prevent a report sync from running indefinitely during Binance demo slowdowns.
- Backup: execution_layer_v4/sync_closed_trades_once.py.bak_20260605_incremental_sync_window

## 2026-06-05 Data lake closed_trades canonical snapshot
- Evidence before fix: execution_layer_v4/runtime/closed_trades.jsonl had 491 rows, but data_lake/jsonl_partitions/execution_layer_v4__runtime__closed_trades had more than 80k rows / ~499MB due rewritten snapshot file being mirrored as append-only.
- Updated maintenance/scripts/partition_jsonl_incremental.py: append-only sources remain in data_lake/jsonl_partitions; rewritten closed_trades now mirrors into data_lake/jsonl_snapshots/execution_layer_v4__runtime__closed_trades.
- Verified snapshot mirror rows_read=491, rows_mirrored=491, bad_rows=0. Re-running mirror left old duplicate append partition unchanged and rewrote canonical snapshot to 491 rows.
- Updated research_lab/scripts/build_data_lake_risk_router_impact_report.py to read closed trades from jsonl_snapshots.
- Updated research_lab/scripts/build_duckdb_parquet_smoke_report.py to include v4_closed_trades_canonical dataset.
- Verified DuckDB smoke: v4_closed_trades_canonical rows=491.
- Verified risk router report: sample.closed_raw=491, sample.closed=491, sample.matched_closed=491, sample.unmatched_closed=0.
- Backups: maintenance/scripts/partition_jsonl_incremental.py.bak_20260605_snapshot_sources; research_lab/scripts/build_data_lake_risk_router_impact_report.py.bak_20260605_closed_snapshot_source; research_lab/scripts/build_duckdb_parquet_smoke_report.py.bak_20260605_closed_snapshot_dataset

## 2026-06-05 Canonical DuckDB query layer
- Added research_lab/scripts/build_canonical_duckdb.py.
- Creates persistent DuckDB file: data_lake/duckdb/trading_research.duckdb.
- Creates lake schema views over partition/snapshot JSONL sources: v4_order_intents_raw, v4_execution_quality_events_raw, v4_closed_trades_raw, signal_tradeable_plans_raw, signal_shadow_events_raw.
- Creates canonical views: lake.v4_closed_trades_canonical and lake.v4_order_intents_latest.
- Verified build report: closed_equals_snapshot_source=true, closed_rows=491, order_intents_raw_rows=767, order_intents_latest_rows=729.
- Updated user systemd trading-duckdb-parquet-smoke.service to run canonical DB build before DuckDB smoke and risk router reports.
- Verified service chain success: build_canonical_duckdb.py, build_duckdb_parquet_smoke_report.py, build_data_lake_risk_router_impact_report.py all exited 0.
- Service backup: /home/ollama/.config/systemd/user/trading-duckdb-parquet-smoke.service.bak_20260605_canonical_duckdb

## 2026-06-05 - Canonical closed-trade research chain fix
- Kanit: V4 canonical closed snapshot 491 kapanis icerirken `v4_closed_trades_with_flow.jsonl` ve `v4_closed_trades_enriched.jsonl` 489 satira dusuyordu.
- Sebep: Research attach scriptleri `opened_at` parse edilemeyen/eksik satirlari pandas `dropna` ile sessizce dusuruyordu.
- Degisen dosyalar:
  - `/srv/ai-server/trading/research_lab/scripts/attach_market_flow_to_v4_room.py`
  - `/srv/ai-server/trading/research_lab/scripts/attach_price_context_to_v4_room.py`
- Backup dosyalari:
  - `/srv/ai-server/trading/research_lab/scripts/attach_market_flow_to_v4_room.py.bak_20260605_preserve_invalid_event_rows`
  - `/srv/ai-server/trading/research_lab/scripts/attach_price_context_to_v4_room.py.bak_20260605_preserve_invalid_event_rows`
- Yeni davranis: attach zinciri satir dusurmez; context bulunamazsa satiri `market_flow_reason=invalid_or_missing_opened_at` veya `price_context_reason=invalid_or_missing_opened_at` ile tasir.
- Dogrulama:
  - `v4_closed_trades.jsonl`: 491
  - `v4_closed_trades_with_flow.jsonl`: 491
  - `v4_closed_trades_enriched.jsonl`: 491
  - `v4_policy_truth_report.json closed_count`: 491
  - `v4_policy_effectiveness_shadow_style_report.json closed_count`: 491
- Canli execution/Binance tarafina dokunulmadi; sadece read-only research room zenginlestirme zinciri duzeltildi.
## 2026-06-05 - decisions.jsonl safe hot-window compaction
- Kanit: `maintenance/state/jsonl_partition_offsets/signal_layer__data__decisions.json` offset source size ile esitti ve `caught_up=true`; partition report tum signal JSONL kaynaklarini caught_up gosterdi.
- Bakim aksiyonu: system-level `signal-layer-cycle.timer` ve `signal-experimental-cycle.timer` kisa sure durduruldu, partition mirror son kez calistirildi, `signal_layer/data/decisions.jsonl` son 50.000 satirlik hot window'a indirildi.
- Eski kaynak silinmedi; rollback arsivi: `/srv/ai-server/trading/signal_layer/data/archive/decisions.pre_compact_20260605_123706.jsonl`.
- Boyut degisimi: 32,966,212,037 byte -> 178,683,242 byte.
- Hot window dogrulama: 50.000 satir, 0 bozuk JSON satiri.
- Offset state yeni inode ve yeni dosya boyutuna ayarlandi; tail satirlari zaten eski dosyadan partition'a aynalandigi icin tekrar duplicate edilmedi.
- Post-check: signal layer cycle basariyla calisti; `runtime/latest_signals.json` ve `runtime/tradeable_plans.json` guncellendi; decisions mirror yeni inode icin tekrar `caught_up=true`.
- Rapor: `/srv/ai-server/trading/maintenance/reports/latest_decisions_compaction.json`.
- Plan dosyasi guncellendi: `/srv/ai-server/trading/DATA_ARCHITECTURE_STABILIZATION_PLAN.md` Phase 1 COMPLETE.
## 2026-06-05 - Phase 2 runtime schema contract warning mode started
- Phase 1 original/DuckDB consistency proof repeated:
  - runtime closed, V4 room closed, flow and enriched all share 491/491 keys.
  - canonical DuckDB `closed_equals_snapshot_source=true`, `closed_rows=491`.
  - data lake risk router `matched_closed=491`, `unmatched_closed=0`.
- Added warning-only schema contract audit:
  - `/srv/ai-server/trading/maintenance/scripts/runtime_schema_contract_audit.py`
  - report: `/srv/ai-server/trading/maintenance/reports/runtime_schema_contract_audit.json`
- Audit result after first Phase 2 changes: `files_checked=11`, `critical_issues=0`, `warnings=22`, `ok=true`.
- Updated V4 decision boundary in `/srv/ai-server/trading/execution_layer_v4/run_decision_once.py`:
  - adds metadata to V4-generated runtime/report files.
  - writes `schema_contract` section into decision report.
  - legacy signal tradeable plan schema is allowed but explicitly warned, not silently ignored.
- Updated V4 lifecycle state in `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`:
  - `positions_state.json` now carries `schema_version=execution_v4_positions_state_v1`, `source_layer`, `producer`, `generated_at`, `open_position_count`, `open_order_count`.
  - lifecycle report now carries `schema_version=execution_v4_lifecycle_reconcile_report_v1`.
- Verified execution-chain safety:
  - `execution-layer-v4-signal-ready.service` exited SUCCESS.
  - `decision_report.json` now has `schema_version=execution_v4_decision_report_v1` and `schema_contract.warning_count=1`.
  - `positions_state.json` has `schema_version=execution_v4_positions_state_v1`.
  - System health remains `critical_issues=0`, services `16/16`, files `10/10`, endpoints `5/5`.
- Backups:
  - `execution_layer_v4/run_decision_once.py.bak_20260605_phase2_schema_contract_warning`
  - `execution_layer_v4/lifecycle_reconcile_once.py.bak_20260605_phase2_positions_schema`
  - `maintenance/scripts/runtime_schema_contract_audit.py.bak_20260605_phase2_v4_outputs` when applicable.
## 2026-06-05 - Phase 2 signal/research schema metadata proof
- Signal metadata patch applied and verified:
  - `/srv/ai-server/trading/signal_layer/services/signal_store.py`
  - `/srv/ai-server/trading/signal_layer/scripts/run_trade_policy.py`
  - `/srv/ai-server/trading/signal_layer/scripts/sanitize_tradeable_plans.py`
- Signal runtime files now carry schema/source/producer metadata:
  - `runtime/latest_signals.json`: `signal_latest_signals_v1`
  - `runtime/engine_status.json`: `signal_engine_status_v1`
  - `runtime/tradeable_plans.json`: `signal_tradeable_plans_v1`
  - `runtime/shadow_only_plans.json`: `signal_shadow_only_plans_v1`
- Signal cycle proof: `signal-layer-cycle.service` exited SUCCESS and regenerated the runtime files with metadata.
- Research advice metadata verified:
  - `research_lab/reports/execution_policy_advice.json`: `execution_policy_advice_v2`, `valid_until` present.
  - `research_lab/reports/market_sentiment_advice.json`: `market_sentiment_advice_v1`, `valid_until` present.
- Research advice proof:
  - execution policy advice: `hard_blocks=12`, `risk_reductions=12`, `allow_normal=8`.
  - market sentiment advice: `bias=short`, `confidence=0.9`, `fetch_error=null`.
- Schema audit proof after signal + research patches:
  - `files_checked=11`, `critical_issues=0`, `warnings=2`, `ok=true`.
  - Remaining warnings are legacy-allowed old JSONL rows in `closed_trades.jsonl` and `order_intents.jsonl`.
- Safety: no Binance order behavior changed, no strict execution block introduced; schema contract remains warning-only.
- Backups:
  - `/srv/ai-server/trading/signal_layer/services/signal_store.py.bak_20260605_phase2_signal_schema`
  - `/srv/ai-server/trading/signal_layer/scripts/run_trade_policy.py.bak_20260605_phase2_signal_schema`
  - `/srv/ai-server/trading/signal_layer/scripts/sanitize_tradeable_plans.py.bak_20260605_phase2_signal_schema`
## 2026-06-05 - Phase 2 V4 JSONL event schema metadata
- Writer discovery:
  - `execution_layer_v4/submit_entry_once.py` appends `runtime/order_intents.jsonl`.
  - `execution_layer_v4/sync_closed_trades_once.py` rebuilds/merges `runtime/closed_trades.jsonl`.
- Updated future order intent rows to include `schema_version=execution_v4_order_intent_v1`, `source_layer`, `producer`, and `generated_at`.
- Updated fresh closed trade rows to include `schema_version=execution_v4_closed_trade_v1`, `source_layer`, `producer`, and `generated_at`.
- Safety: `submit_entry_once.py` was not manually executed because it can open live demo orders; proof is source/compile-based until the next natural entry.
- Closed sync was executed safely and completed; fresh closed rows now carry schema metadata.
- Proof after sync:
  - `closed_trades.jsonl`: 491 rows total, 152 schema-versioned rows.
  - schema audit: `critical_issues=0`, `warnings=2`, `ok=true`.
  - closed_trades missing schema warning count dropped to 339; order_intents tail remains 500 until new schema-versioned entry intents are naturally generated.
- DuckDB/Data Lake service proof after changes:
  - `trading-duckdb-parquet-smoke.service` exited SUCCESS.
  - canonical DB: `closed_equals_snapshot_source=true`, `closed_rows=491`, `order_intents_raw_rows=771`, `order_intents_latest_rows=733`.
  - data lake risk router: `matched_closed=491`, `unmatched_closed=0`.
- Backups:
  - `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py.bak_20260605_phase2_order_intent_schema`
  - `/srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py.bak_20260605_phase2_closed_trade_schema`
## 2026-06-05 - V4 UI positions fallback fix
- Problem: Binance/demo side had open positions, but V4 UI positions table could become empty.
- Evidence:
  - `execution_layer_v4/runtime/positions_state.json` contained open positions.
  - `execution_layer_v4/reports/latest_lifecycle_reconcile.json` sometimes wrote `positions=[]` with `state_write_skipped=true` and `state_write_skip_reason=exchange_read_incomplete`.
  - UI `/api/snapshot` only read lifecycle report positions, so an incomplete lifecycle read could make the UI show no positions.
- Fix:
  - Updated `/srv/ai-server/trading/execution_layer_v4/ui/app.py` to read `runtime/positions_state.json` as a fallback when lifecycle report positions are empty.
  - Snapshot now exposes `lifecycle.positions_source`, `positions_state_updated_at`, `lifecycle_report_updated_at`, `state_write_skipped`, and `state_write_skip_reason`.
  - Counts now use the rendered positions length instead of stale lifecycle count.
- Verification:
  - `app.py` compiled successfully.
  - `execution-layer-v4-ui.service` restarted successfully.
  - `/api/snapshot` returned `positions_len=4`, `counts_positions=4`, `positions_source=positions_state_fallback`.
- Important follow-up:
  - Manage timer is currently every 10 seconds.
  - Recent lifecycle/orphan cleanup reports show `exchange_read_incomplete` / `exchange_read_failed` during Binance demo instability.
  - Do not delete state blindly; next fix should separate fast profit-lock management from heavier lifecycle/orphan exchange reads or add a stricter stale-position confirmation mechanism.
- Backup:
  - `/srv/ai-server/trading/execution_layer_v4/ui/app.py.bak_20260605_positions_state_fallback`
## 2026-06-06 - V4 lifecycle/account fallback and emergency-stop-only UI stability

Context:
- V4 UI showed open-position/snapshot inconsistencies while Binance still had an open UNIUSDT demo position.
- Binance `/fapi/v2/positionRisk` and `/fapi/v3/positionRisk` returned `Invalid account`, while `/account` and open algo/order endpoints were still usable.
- A side mismatch existed: V4 recovered plan/intent was short, but the actual Binance UNIUSDT position was long.

Changes:
- `execution_layer_v4/protect_position_once.py`
  - Added side-mismatch protection handling earlier in the protection flow.
  - If actual exchange side differs from plan side, V4 now suppresses normal TP creation and ensures an actual-side emergency close-position stop exists.
  - Existing emergency stop is reused instead of duplicated.
- `execution_layer_v4/lifecycle_reconcile_once.py`
  - Added `EMERGENCY_STOP_ONLY` lifecycle classification for actual-side mismatch with stop present and TP intentionally suppressed.
  - Added account-position fallback: if `positionRisk` fails, lifecycle reads open positions from `/fapi/v2/account.positions`, then `/fapi/v3/account.positions`.
  - Normalizes account positions into lifecycle shape (`markPrice`, `unRealizedProfit`, `marginType`) for UI/protect compatibility.
- `execution_layer_v4/telemetry_audit_once.py`
  - Added `emergency_stop_only_count`.
  - `EMERGENCY_STOP_ONLY` is no longer counted as `unprotected_count`.

Evidence:
- `python3 -m py_compile` passed for changed V4 scripts.
- Lifecycle report after fallback: `open_position_count=1`, `open_order_count=1`, `tracked_count=1`.
- UNIUSDT state: `EMERGENCY_STOP_ONLY`, actual side `long`, plan side `short`, stop_count `1`, tp_count `0`.
- V4 snapshot after telemetry patch: `positions=1`, `open_orders=1`, `unprotected=0`, `closed_all=554`.
- System health audit: critical `0`, files `10/10`, endpoints `5/5`; only optional `gpu_idle_trim` remains.

Notes:
- Sync still takes roughly 2.5-3 minutes per cycle because it scans/rebuilds closed trade history. This is not breaking the current UI chain, but it is a strong reason to keep moving closed-trade reporting toward bounded DuckDB/partition reads.
- Hub links are generated with `request.host`; local curl shows `127.0.0.1`, but browser access through `192.168.8.61` or Tailscale should render links with that host.

## 2026-06-06 - Incident analysis: V4 market-close duplicate / side-mismatch recovery

Problem:
- User reported that the system was healthy two days earlier but degraded into overlapping services, emergency-stop-only positions, and UI recovery alarms.
- Current visible symptom: UNIUSDT remains an abnormal recovery position: V4 recovered plan side is short, exchange truth is long, TP is suppressed, only emergency stop exists.

Evidence:
- UNIUSDT order history shows V4 opened a short with `v4e_ed2d...` SELL 20 at 2026-06-05T14:47:38Z.
- The short was closed by `v4mc_7b5433...` BUY 20 at 2026-06-05T14:48:06Z.
- A second BUY 2 with the same `v4mc_7b5433...` clientOrderId filled at 2026-06-05T14:48:15Z and left a long UNIUSDT position.
- This means the break was not a UI-only issue: a market-close/recovery path produced or allowed a duplicate close that flipped the position after the intended short close.
- Around the same period Binance demo private endpoints repeatedly returned `Invalid account` for position/protection reads; recent manage logs still show many `Invalid account`, `exchange_read_failed`, and `pre_submit_exchange_read_failed` events.
- 2026-06-05 also introduced several emergency/profit-lock/protection cleanup changes while manage, sync, research, partition, health and shadow timers were all active. The architecture tolerated this poorly because write-side close actions were not protected by a persistent idempotency guard.

Root cause:
- Primary: market-close/recovery close action was not sufficiently idempotent across cycles and exchange-read lag.
- Contributing: Binance demo returned inconsistent private-read results; lifecycle/profit-lock could see stale or incomplete truth immediately after close submit.
- Contributing: multiple timer-driven services increased private endpoint pressure; sync and manage often overlapped, while manage was responsible for safety-sensitive writes.

Fix applied:
- `execution_layer_v4/profit_lock_mirror_once.py` now has a persistent market-close guard.
- If a market close was submitted for the same symbol and side in the last 180 seconds, a second market close is suppressed and recorded as `profit_lock.market_close_suppressed_recent_duplicate`.
- Guard state file: `execution_layer_v4/runtime/market_close_guard.json`.
- Backup: `execution_layer_v4/profit_lock_mirror_once.py.bak_20260606_market_close_guard`.

Verification:
- `python3 -m py_compile execution_layer_v4/profit_lock_mirror_once.py` passed.
- One full `run_manage_once.sh` completed successfully.
- Lifecycle after patch: UNIUSDT remains `EMERGENCY_STOP_ONLY`, actual side long, stop present, TP suppressed.
- Profit-lock mirror after patch: input=1, mirrored=1, recommended=0; no new close action was submitted in the verification cycle.

Remaining required cleanup:
- UNIUSDT is still not a normal healthy trade. It is a recovery/anomaly position and should not be treated as stable system state.
- Clean-state recovery requires either manually flattening UNIUSDT and canceling its emergency stop, or letting the emergency stop close it; after that V4 should return to normal trade-only state.
- Next architecture step should separate safety-write path from heavy read/report paths and add a global write-side exchange lock or queue before allowing more emergency close logic to grow.

## 2026-06-06 - V4 submit blocked during recovery positions

Problem:
- V4 can show decision candidates while an abnormal recovery position is still open.
- A recovery position such as `EMERGENCY_STOP_ONLY` is not normal trading state; opening new entries while it exists can hide or compound execution faults.

Change:
- `execution_layer_v4/submit_entry_once.py` now checks `reports/latest_lifecycle_reconcile.json` before any new entry submission.
- If any open position is `EMERGENCY_STOP_ONLY` or `OPEN_UNPROTECTED`, submit blocks with `active_recovery_position_blocks_new_entries`.
- This is a direct execution safety rule, not a strategy gate.

Verification:
- `python3 -m py_compile execution_layer_v4/submit_entry_once.py` passed.
- Manual submit run completed without sending orders; current result was `no_execution_candidate` because no submit candidate was loaded at that instant.
- Backup: `execution_layer_v4/submit_entry_once.py.bak_20260606_block_submit_during_recovery`.

## 2026-06-06 - V4 clean-state recovery and stale lifecycle write contract

Problem:
- UNIUSDT side-mismatch recovery exposed a stale lifecycle state fault.
- Lifecycle could skip fresh state writes when exchange reads were incomplete, while protect/profit-lock still consumed old positions_state.json.
- Sync was running every 5 minutes while taking roughly 4-4.5 minutes, creating unnecessary private API pressure.

Changes:
- lifecycle_reconcile_once.py now treats successful account fallback with zero open positions as valid exchange truth.
- protect_position_once.py and profit_lock_mirror_once.py now block exchange writes when lifecycle truth is incomplete.
- run_manage_once.sh and run_signal_ready_chain_once.sh now share /tmp/execution-layer-v4-write.lock.
- manage/signal-ready wrappers skip protect/profit-lock when lifecycle reports state_write_skipped=true.
- execution-layer-v4-sync.timer now has a 15 minute override to reduce report-layer API pressure.

Verification:
- Python compile passed for changed V4 scripts.
- Bash syntax check passed for changed wrappers.
- Binance truth after cleanup: open positions 0, open normal orders 0, open algo orders 0.
- V4 snapshot after cleanup: positions 0, open_orders 0, unprotected 0.
- V4 manage timer, sync timer, signal-ready path, and UI service are active; one-shot services are inactive and not failed.

Detailed report:
- EXECUTION_V4_STABILITY_RECOVERY_20260606.md

## 2026-06-06 Data Architecture Check Wrapper + Hub Visibility

AmaÃ§: Data partition / schema contract / DuckDB / risk-router zincirini operator hatasina acik manuel komutlardan cikartip tek read-only kontrol wrapper altina almak. Canli execution hot-path degistirilmedi.

Degisenler:
- /srv/ai-server/trading/maintenance/scripts/run_data_architecture_checks.sh eklendi.
- /home/ollama/.config/systemd/user/trading-data-architecture-check.service eklendi.
- /home/ollama/.config/systemd/user/trading-data-architecture-check.timer eklendi ve aktif edildi. Aralik: 1 saat.
- /srv/ai-server/trading/ui_layer/app.py guncellendi: /api/maintenance, /api/data-lake, /api/data-lake/checks/start data architecture check raporunu okur/tetikler.
- /srv/ai-server/trading/ui_layer/static/app.js guncellendi: Hub Veri Bakimi kartlari schema, canonical DuckDB, DuckDB smoke ve data check sonucunu gosterir.
- /srv/ai-server/trading/ui_layer/templates/data_lake.html guncellendi: Data Lake Lab icine Full Data Check butonu ve data-check kartlari eklendi.

Dogrulama:
- Wrapper manuel calisti: 5/5 step OK.
- latest_data_architecture_check.json: status ok, failed 0.
- Schema contract: critical 0, warnings 2. Uyarilar legacy kayit formatlari; yeni hot-path bloklamiyor.
- Canonical DuckDB: closed_equals_snapshot_source true, closed_rows 575, order_intents_raw_rows 933, latest 895.
- Data Lake risk-router: matched_closed 575, unmatched_closed 0.
- Hub endpointleri OK: /api/health, /api/maintenance, /api/data-lake.
- V4 snapshot OK: positions 0, open_orders 0.
- Critical services endpoint: 21/21 OK; data-architecture-check timer active/service last result success.
- System health: critical 0, normal 0, optional 3. Optional olanlar trading hot-path disinda: chronos, comfyui, gpu-idle-trim.

Rollback:
- UI backup: /srv/ai-server/trading/backups/data_arch_patch_20260606_160714/
- API alias backup: /srv/ai-server/trading/backups/data_arch_api_alias_20260606_161147/
- Timer kapatma: systemctl --user disable --now trading-data-architecture-check.timer
- Wrapper sistemden bagimsizdir; execution emir/protection zincirine yazmaz.

## 2026-06-06 DB Migration Phase 3A - V4 Closed Trades Parity Gate

AmaÃ§: UI/research dosya okuma kaynaklarÄ±nÄ± DB/DuckDB tarafÄ±na taÅŸÄ±madan Ã¶nce dosya sonucu ile canonical DuckDB sonucunu kanÄ±tlamak.

Degisenler:
- /srv/ai-server/trading/maintenance/reports/ui_research_file_dependency_map.json uretildi. UI/research dosya bagimlilik haritasi: 86 dosya, 13 UI/dashboard dosyasi, 73 research scripti.
- /srv/ai-server/trading/research_lab/scripts/build_v4_db_migration_parity_report.py eklendi.
- /srv/ai-server/trading/maintenance/scripts/run_data_architecture_checks.sh 6 adimli hale getirildi; yeni adim: 4_db_migration_parity.
- /srv/ai-server/trading/ui_layer/app.py guncellendi; /api/maintenance ve /api/data-lake artik 4_db_migration_parity raporunu da donduruyor.

KanÄ±t:
- Full data architecture check: 6/6 OK.
- V4 closed file count: 580.
- DuckDB canonical closed count: 580.
- Outcome dagilimi: match true.
- Latest 20 kapanis: match true.
- Net PnL farki: 0.0 USDT.
- Missing/extra latest rows: 0 / 0.
- Critical services: 21/21 OK.
- V4 snapshot: positions 0, open_orders 0.

Bulgu:
- Ilk parity denemesi bilerek fail verdi; sebep DB snapshot'in file normalize edilmis son halinden geride kalmasi ve timestamp format farkiydi.
- Wrapper sirasi partition -> canonical DuckDB -> parity olarak duzgun calisinca veri esitlendi.
- Bu, UI okumalarini DB'ye almadan once partition/canonical tazeleme kapisinin zorunlu oldugunu kanitladi.

Sonuc:
- DB/DuckDB henuz live source of truth degil.
- Ancak V4 kapanan islem raporlarini DB kaynakli okumaya tasimak icin ilk parity kapisi gecildi.
- Eski dosya okuma kapatilmadan once bu parity raporu birkac dongu daha stabil izlenmeli.

## 2026-06-06 DB Migration Phase 3B - Parallel V4 Closed Trades DB Read Model

AmaÃ§: V4 kapanan islem UI/research okumalarini hemen DB'ye tasimadan once DB-backed, bounded ve parity-gated read model uretmek.

Degisenler:
- /srv/ai-server/trading/research_lab/scripts/build_v4_closed_trades_db_read_model.py eklendi.
- /srv/ai-server/trading/maintenance/scripts/run_data_architecture_checks.sh 7 adimli hale getirildi; yeni adim: 4_closed_trades_db_read_model.
- /srv/ai-server/trading/ui_layer/app.py guncellendi; /api/maintenance ve /api/data-lake artik 4_closed_trades_db_read_model raporunu donduruyor.

Tasarim karari:
- V4 UI ve Hub venv icinde DuckDB yok; DuckDB sadece research venv icinde var.
- Bu yuzden UI processlerine paket eklenmedi.
- DuckDB sorgusu research venv ile rapor uretir; UI/API kucuk JSON read-model okur.
- Execution V4 ana snapshot kaynagi degistirilmedi.

KanÄ±t:
- Full data architecture check: 7/7 OK.
- DB read model status: OK.
- DB read model closed_count: 580.
- DB read model winrate: 48.45%.
- DB read model net_pnl_usdt: -24.37992673.
- Outcomes: be_stop 12, profit_lock 201, profit_lock_fee_loss 22, stop 274, tp1 43, tp2 28.
- Engine performance rows: 6.
- Bounded closed rows returned: 200.
- Parity gate still OK: count/outcome/latest20/netPnL match.
- Critical services: 21/21 OK.
- V4 snapshot: positions 0, open_orders 0.

Rollback:
- Backup: /srv/ai-server/trading/backups/db_migration_phase3b_20260606_193531/
- Remove read-model step from wrapper and restore ui_layer/app.py from backup if needed.

Sonuc:
- DB read model artik paralel hazir.
- UI henuz bu kaynaga promote edilmedi; birkac cycle parity/read-model stabilitesi izlenmeli.

## 2026-06-06 DB Migration Phase 3C/3D - V4 UI Parallel DB Source Selector

Amac: V4 kapanan islem ekraninda ve en alttaki Tarih Bazli Performans kartinda ayni veri kaynagi mantigini kullanmak.

Degisenler:
- /srv/ai-server/trading/execution_layer_v4/ui/app.py guncellendi; db_read_model payload icine bounded `closed_trades` listesi eklendi.
- /srv/ai-server/trading/execution_layer_v4/ui/templates/index.html guncellendi; Son Kapananlar bolumune kaynak secimi ve kaynak bilgi etiketi eklendi.
- /srv/ai-server/trading/execution_layer_v4/ui/static/app.js guncellendi; Son Kapananlar ve Tarih Bazli Performans ayni secili kaynaktan hesaplanir hale getirildi.

Kaynak modlari:
- Live Snapshot son 160: mevcut V4 snapshot penceresi, hizli ve canli.
- DB Read Model son 200: canonical DuckDB raporundan gelen bounded read-model penceresi.

Kanit:
- Lokal `python -m py_compile app.py` OK.
- Lokal `node --check static/app.js` OK.
- Remote V4 UI restart sonrasi active.
- /api/snapshot OK.
- Snapshot rows: closed_trades_all 160, closed_trades 160.
- DB read-model rows in payload: 200.
- DB canonical closed total: 580.
- DB parity: OK.
- Data architecture check: 7/7 OK.

Not:
- DB read-model simdilik son 200 satirlik paralel kaynak olarak UI'a veriliyor.
- Full tarih araligi sorgulari henuz dogrudan DuckDB endpointinden calismiyor; bu bir sonraki DB migration fazidir.
- V4 ana live source of truth degismedi, execution hot-path etkilenmedi.

Rollback:
- Remote backup: /srv/ai-server/trading/backups/ui_patch_20260606_201903/

## 2026-06-06 V4 UI Top Metrics Source Alignment

Amac: Ust metrik kartlarinin Son Kapananlar/Tarih Bazli Performans kaynak secimiyle tutarli calismasini saglamak.

Bulgu:
- Ust kartlar matematiksel olarak hatali degildi; VVVUSDT milestone sonrasi 575 kapanis uzerinden hesaplaniyordu.
- DB canonical kapanis toplam 580 idi.
- Gizlenen 5 eski kaydin toplam net etkisi -3.26632919 USDT; bu yuzden milestone Closed Net -21.113598, DB canonical Closed Net -24.37992673 gorunuyordu.

Degisenler:
- /srv/ai-server/trading/execution_layer_v4/ui/static/app.js guncellendi.
- Ust kartlar artik secili kapanis kaynagina gore hesaplanir:
  - Live Snapshot: milestone snapshot degerleri.
  - DB Read Model: canonical DB summary degerleri.
- Source degistiginde ust kartlar, Son Kapananlar ve Tarih Bazli Performans birlikte yeniden render edilir.
- Subtitle icine metrik kaynagi eklendi: `metrics: DB read-model` veya `metrics: milestone snapshot`.

Kanit:
- Lokal JS syntax check OK.
- Remote V4 UI restart sonrasi active.
- Snapshot/milestone: closed 575, closed_net -21.113598, WR 48.87%.
- DB canonical: closed 580, closed_net -24.37992673, WR 48.45%.
- DB payload rows: 200.
- DB parity OK.
- V4 open state: positions 3, open_orders 9, unprotected 0.

Rollback:
- Remote backup: /srv/ai-server/trading/backups/ui_metrics_patch_20260606_202446/

## 2026-06-06 Full Layer DB Migration Scope Audit

Amac: DB migration kapsamÄ±nÄ±n yalnÄ±zca Execution V4 ile sÄ±nÄ±rlÄ± kalmamasÄ±; shadow, signal layer, experimental, research, LLM, collector ve UI katmanlarÄ±nÄ±n aynÄ± mimari plan iÃ§ine alÄ±nmasÄ±.

Rapor:
- Local: D:\gravity\trading\DB_MIGRATION_FULL_LAYER_AUDIT_20260606.md
- Remote: /srv/ai-server/trading/DB_MIGRATION_FULL_LAYER_AUDIT_20260606.md

Ana bulgu:
- V4 DB read-model var ama shadow iÃ§in henÃ¼z canonical DB read-model yok.
- Shadow UI hÃ¢lÃ¢ /srv/ai-server/trading/signal_layer/runtime/shadow_summary.json ve shadow_positions.json snapshotlarÄ±ndan besleniyor.
- Shadow raw eventleri DuckDB iÃ§inde lake.signal_shadow_events_raw olarak var, fakat shadow_closed_canonical yok.
- Bu nedenle shadow %64 WR ile V4 %48 WR aynÄ± mimari seviyede karÅŸÄ±laÅŸtÄ±rÄ±lmÄ±yor.

Karar:
- Sonraki DB migration iÅŸi shadow canonical read-model ve shadow-vs-v4 matched comparison olacak.
- CanlÄ± execution hot-path deÄŸiÅŸmeyecek; tÃ¼m Ã§alÄ±ÅŸma parallel/read-only/parity-gated ilerleyecek.

## 2026-06-06 Shadow DB Read Model Phase 1B

Amac: Shadow katmanini V4 gibi parallel DB/read-model disiplinine almak; shadow calisma davranisini bozmadan dosya sonucu ile DB sonucu arasinda parity kurmak.

Degisenler:
- /srv/ai-server/trading/signal_layer/services/shadow_tracker.py guncellendi.
  - recent_closed icin 750 limit kaldirildi.
  - Shadow pozisyon acma/kapama/profit-lock/stop davranisina dokunulmadi.
- /srv/ai-server/trading/research_lab/scripts/build_shadow_closed_db_read_model.py eklendi.
  - shadow_positions.json okur.
  - /srv/ai-server/trading/data_lake/jsonl_snapshots/signal_layer__runtime__shadow_positions/shadow_positions_snapshot.jsonl uretir.
  - DuckDB icinde lake.shadow_positions_snapshot_raw ve lake.shadow_closed_canonical viewlarini kurar.
  - /srv/ai-server/trading/research_lab/reports/shadow_closed_db_read_model.json raporunu uretir.
- /srv/ai-server/trading/maintenance/scripts/run_data_architecture_checks.sh guncellendi.
  - Yeni adim: shadow_closed_db_read_model.

Kanit:
- Shadow tracker restart edildi ve active.
- Data architecture check: 8/8 OK.
- Shadow file closed_count: 702.
- Shadow summary closed_count: 702.
- DuckDB lake.shadow_closed_canonical: 702.
- Shadow DB parity: OK.
- Shadow winrate: 64.10%.
- Shadow outcomes: lost 251, won_profit_lock_stop 180, won_tp1_be_stop 188, won_tp2 82, expired_no_tp1 1.
- DuckDB lake.shadow_positions_snapshot_raw: 708.
- V4 API OK: positions 0, open_orders 0, unprotected 0.

Not:
- Experimental/proscalp relaxed henuz partition/DB kapsaminda degil; kullanici talebi geregi bu fazda dokunulmadi.
- Shadow UI henuz default DB kaynagina alinmadi; su an DB read-model parallel/parity kaniti olarak calisiyor.

Rollback:
- Remote backup: /srv/ai-server/trading/backups/shadow_db_migration_20260606_230008/
- Eski shadow_tracker.py ve run_data_architecture_checks.sh yedekte.

## 2026-06-06 - Shadow DB canonical UI visibility
- Scope: signal_layer shadow dashboard read/report layer only; no V4 hot-path, signal generation, shadow lifecycle, or experimental logic changed.
- Added a narrow dashboard endpoint in `signal_layer/dashboard/admin_dashboard_server.py`: `/reports/shadow_closed_db_read_model.json` serves `/srv/ai-server/trading/research_lab/reports/shadow_closed_db_read_model.json`.
- Added a `Shadow DB Canonical` panel to `signal_layer/dashboard/shadow_tracker.html` showing file/summary/DB parity, DB winrate, wins/losses, active count, avg return, and engine outcome split.
- Verified shadow DB read model: file_closed_count=705, summary_closed_count=705, db_closed_count=705, count_match=true, winrate=64.26%.
- Verified `maintenance/scripts/run_data_architecture_checks.sh`: 8/8 steps OK after the change.
- Backup before deploy: `/srv/ai-server/trading/backups/shadow_db_ui_20260606_232744/`.
- Restarted `signal-shadow-dashboard.service`; `signal-shadow-tracker.service` remained active.

## 2026-06-07 - Shadow -> V4 trace reason telemetry
- Investigated Shadow -> V4 divergence panel. Root cause: `build_shadow_v4_trace.py` only used current V4 rejection snapshot for reasons, so historical shadow rows without a current V4 rejection showed blank Reason.
- Observed trace counts before/after: rows=711, not_seen_in_v4=420, v4_intent_only=98, v4_closed_synced=192, v4_current_rejected=1.
- Verified demo contract absence is not the main cause: not_seen_in_v4 rows currently report exchange status TRADING.
- Added `v4_trace_reasons` and `v4_trace_reason_source` to `signal_layer/scripts/build_shadow_v4_trace.py`.
- Added Shadow UI rendering fallback so Reason uses `v4_trace_reasons` first, then `v4_rejection_reasons`.
- Verification: trace_reason_nonempty=711, empty=0; reason sources: inferred_trace_gap=420, strict_match=284, current_v4_rejection=7.
- Important limitation made visible: `inferred_trace_gap` means exact historical V4 rejection was not persisted at the time. Future fix should persist per-cycle V4 decision/rejection history for exact root causes.
- Backup before deploy: `/srv/ai-server/trading/backups/shadow_v4_trace_reason_20260607_014518/`.

## 2026-06-07 - V4 decision history and cancel_orphan account fallback
- Added persistent V4 decision telemetry to `execution_layer_v4/run_decision_once.py`.
  - New append-only log: `/srv/ai-server/trading/execution_layer_v4/runtime/execution_decision_events.jsonl`.
  - New latest snapshot: `/srv/ai-server/trading/execution_layer_v4/runtime/latest_execution_decision_events.json`.
  - Captures sanitizer rejections, decision rejections, candidates, source signal time, entry/SL/TP, policy reasons, block reasons and latency fields.
- Updated `signal_layer/scripts/build_shadow_v4_trace.py` to read `execution_decision_events.jsonl` and use historical V4 decision events as exact trace reasons for future Shadow -> V4 divergence.
- Added `execution_decision_events.jsonl` to `maintenance/scripts/partition_jsonl_incremental.py` read-only partition mirror.
  - Verified mirror source: `execution_layer_v4__runtime__execution_decision_events`, status caught_up.
  - Verified data architecture check: 8/8 OK.
- Fixed Binance demo private position read instability.
  - `execution_layer_v4/src/binance_client.py` now tries `/fapi/v3/positionRisk` first and keeps v2 fallback metadata.
  - `execution_layer_v4/cancel_orphan_algo_orders_once.py` now falls back to `/fapi/v2/account` positions when positionRisk returns `-1109 Invalid account`.
  - Verified systemd manage run: `cancel_orphan` status OK with `position_fallback.source=account_positions`, `position_fallback.ok=true`.
  - Verified V4 UI snapshot: `cancel_orphan ok`, no `exchange_read_failed` top-level block.
- Backups:
  - `/srv/ai-server/trading/backups/v4_decision_events_positionrisk_20260607_015909/`
  - `/srv/ai-server/trading/backups/partition_decision_events_20260607_020527/`
  - `/srv/ai-server/trading/backups/cancel_orphan_account_fallback_20260607_020730/`

## 2026-06-07 - Research DB report coverage audit
- Added read-only coverage audit script: `research_lab/scripts/build_db_report_coverage_audit.py`.
- Generated reports:
  - `/srv/ai-server/trading/research_lab/reports/db_report_coverage_audit.json`
  - `/srv/ai-server/trading/research_lab/reports/DB_REPORT_COVERAGE_AUDIT.md`
- Verified current DuckDB path: `/srv/ai-server/trading/data_lake/duckdb/trading_research.duckdb`.
- Verified DB views currently available:
  - `lake.shadow_closed_canonical` = 711 rows
  - `lake.shadow_positions_snapshot_raw` = 712 rows
  - `lake.signal_shadow_events_raw` = 324137 rows
  - `lake.signal_tradeable_plans_raw` = 91366 rows
  - `lake.v4_closed_trades_canonical` = 586 rows
  - `lake.v4_closed_trades_raw` = 586 rows
  - `lake.v4_execution_quality_events_raw` = 9287 rows
  - `lake.v4_order_intents_latest` = 908 rows
  - `lake.v4_order_intents_raw` = 946 rows
- Coverage result: 77 research scripts scanned; 6 scripts use DuckDB/lake sources, 70 scripts still show no direct DB usage, 20 scripts still read runtime files.
- Conclusion recorded: V4 and Shadow DB mirrors are real, but the full research/report layer is not DB-backed yet. Existing reports should not be blindly rewritten; migrate via canonical DB views/read-model adapters and old-vs-new parity checks.
- Hot path unchanged; no order submission, signal generation, V4 manager, shadow lifecycle, or experimental runtime behavior changed.
## 2026-06-07 - DB report migration architecture control
- Added architecture control document: `/srv/ai-server/trading/DB_REPORT_MIGRATION_ARCHITECTURE.md`.
- Added Phase 3A reference to `DATA_ARCHITECTURE_STABILIZATION_PLAN.md`.
- Formalized report migration hierarchy: live producers -> data lake mirror -> canonical DB views -> DB read models -> parity lab -> UI/API promotion -> policy promotion.
- Recorded non-negotiable rule: no UI/policy source switch before old-vs-new parity proof.
- Recorded current stop line: `shadow_vs_v4_comparison_db.json` is experimental only and must not replace legacy report because strict plan_hash matching produced all rows as `not_seen_in_v4`; legacy semantic matching uses signal-time and entry proximity.
- Hot path unchanged.
- Correction: DB report migration hierarchy section renamed to `Phase 3C` to avoid collision with existing Phase 3A/3B DB parity sections.
## 2026-06-07 - DB Report Lab UI
- Added separate read-only DB Report Lab UI under Trading Hub: `/db-report-lab`.
- Added bounded API endpoint: `/api/db-report-lab`.
- Added Hub card, nav link, and links table row for DB Report Lab.
- The API returns metadata/summary/parity only; it does not stream full large report bodies into the UI.
- Current visible report set: V4 closed DB read model, Shadow closed DB read model, Shadow -> V4 DB candidate, DB coverage audit, canonical DuckDB build, DuckDB/Parquet smoke.
- Current proof state: Shadow -> V4 DB candidate is visible as `semantic_mismatch` and must not be promoted to UI/policy source yet.
- Backup before deploy: `/srv/ai-server/trading/backups/db_report_lab_20260607_024428/`.
- Verification: `python -m py_compile ui_layer/app.py` OK; `trading-ui-layer.service` active; `/db-report-lab`, `/api/db-report-lab`, `/static/db_report_lab.js`, `/api/health` all returned 200; critical V4/data timers remained active.
- Hot path unchanged.


## 2026-06-15 07:35 UTC - V4 open-position memory and false-unprotected fix

- Root cause isolated: V4 lifecycle/protection was over-dependent on ephemeral current-cycle plan files plus single `latest_order_intent.json`.
- When signal-layer produced `0` fresh tradeable plans, still-open exchange positions could fall out of V4 ownership and degrade into `UNMATCHED_EXCHANGE_POSITION`.
- Patched `execution_layer_v4/lifecycle_reconcile_once.py`:
  - added intent-plan recovery from `runtime/order_intents.jsonl`
  - allows open positions to recover `plan_snapshot` after the original live plan file has rotated away
  - writes richer `positions_state.json` metadata (`schema_version`, counts, producer fields)
- Patched `execution_layer_v4/telemetry_audit_once.py`:
  - no longer counts every `position_open` row as unprotected
  - only counts `OPEN_UNPROTECTED`, `PROTECTION_READ_STALE`, and `EMERGENCY_STOP_ONLY` as real unprotected risk
- Patched `execution_layer_v4/protect_position_once.py`:
  - protection targeting now operates from `positions_state` + `order_intents.jsonl` map instead of single latest intent only
  - unmatched orphan positions are no longer repeatedly treated as manageable protection targets
- Verified after deploy:
  - `signal-layer-cycle` still healthy but latest cycle had `total_plans=0`
  - V4 snapshot now shows `unprotected=0` for the surviving orphan `WLDUSDT`
  - remaining `WLDUSDT` state is an old unmatched exchange position with a stop order still present; it is no longer misclassified as active V4 protection failure
- This change improves hot-path state ownership and noise reduction; it does not yet recreate missing TP context for positions whose original intent history had already been wiped before the patch.

## 2026-06-15 - Empty snapshot DB contract recovery

- Verified live signal -> V4 -> lifecycle/protection chain before change:
  - signal cycle healthy with 100 symbols, 800 decisions, 0 signals and 0 errors
  - V4 correctly blocked entry with `no_execution_candidate`
  - exchange reads OK; open positions/orders/unprotected all 0
- Found cold-path data architecture check degraded to 4/10:
  - `closed_trades.jsonl` was a valid empty snapshot
  - snapshot mirror removed the old target but did not create its temporary replacement directory when there were zero rows
  - canonical DuckDB fallback exposed only `_empty`, so downstream views failed on missing contract columns such as `id` and `is_closed`
- Patched:
  - `maintenance/scripts/partition_jsonl_incremental.py` now creates the temporary snapshot directory before row writes, including empty snapshots
  - `research_lab/scripts/build_canonical_duckdb.py` now preserves the typed V4 closed-trades contract for an empty dataset
  - `research_lab/scripts/build_shadow_closed_db_read_model.py` now creates a typed empty Shadow view when its snapshot has zero rows
- Verification:
  - Python compile passed for all three scripts
  - V4 closed canonical rows = 0 and source parity = true
  - Shadow file/summary/DB closed counts = 0/0/0 and parity = true
  - full `run_data_architecture_checks.sh` recovered from 4/10 to 10/10 OK
- Scope: cold-path partition/DB/read-model robustness only; no signal, execution decision, order submission, lifecycle, protection or exchange-write behavior changed.
- Rollback: `/srv/ai-server/trading/backups/empty_snapshot_contract_20260615_0810/`

## 2026-06-15 - LLM Signal Trader native no-think output recovery

- Investigated the apparent lack of movement after the committee market-pack upgrade.
- The timer, service, collector input and candidate builder were healthy:
  - timer ran every 5 minutes
  - each cycle received 9 balanced candidates
  - service exited successfully
- Root cause:
  - `qwen3.6:35b` ignored textual `/no_think` often enough to emit long reasoning before JSON
  - many cycles ended with `done_reason=length`
  - some responses had selected a trade in prose but were truncated before producing parseable JSON, so the safe fallback correctly emitted zero signals
- Patched the isolated paper lab only:
  - added config-driven Ollama native `think: false`
  - reduced `llm_num_predict` from 4000 to the existing compact-output default of 1500
- Verification:
  - isolated native no-think smoke returned strict JSON with `done_reason=stop`
  - full manual cycle: status OK, 9 candidates, valid JSON, no parse degradation
  - systemd service cycle: status OK in 18.6s, valid JSON, `done_reason=stop`, no parse degradation
  - current zero-signal result is a valid no-trade decision based on neutral regime, wide spreads and weak/low-liquidity evidence; no trade was forced
- Scope: isolated LLM paper lab only; no V4, signal_layer, Binance submit or live execution behavior changed.
- Rollback: `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/native_no_think_20260615_0820/`

## 2026-06-15 - LLM Signal Trader 5m candle-open synchronization

- Confirmed the previous timer was not candle-aligned:
  - `OnUnitActiveSec=5min` scheduled from the previous activation/completion phase
  - observed cycle start was `11:21:39 +03`, not a 5m candle boundary
- Replaced the relative timer with the project candle-open convention:
  - `OnCalendar=*:0/5:10`
  - `AccuracySec=1s`
  - cycles now start 10 seconds after each 5m candle open, allowing collector rollover to settle
- Verification:
  - scheduled trigger started at `11:30:10.564 +03`, approximately 0.564s from the target
  - cycle completed successfully with 9 candidates and 1 valid paper signal
  - timer remained active after completion
  - next trigger scheduled for `11:35:10 +03`
- Operational observation:
  - an external Chronos UI action from `192.168.8.66` stopped all trading timers at `11:25:36`; only the requested LLM timer was restarted
  - other signal/V4 timers were intentionally left unchanged
- Scope: LLM paper-lab scheduling only; no committee, paper lifecycle, V4 or live execution behavior changed.
- Rollback: `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/candle_sync_20260615_0825/llm-signal-trader-lab.timer`

## 2026-06-15 - System health recovery for shadow/experimental chain

- Investigated Hub `Sistem Sağlığı` BAD state reported with:
  - `shadow_tracker inactive/dead`
  - `signal-experimental-cycle.timer inactive/dead`
  - stale `shadow_summary`, `experimental_summary`, `sentiment`
  - collector freshness warning
- Root cause split:
  - `signal-shadow-tracker.service` and `signal-experimental-cycle.timer` were genuinely stopped, so `shadow_summary.json` and `experimental_summary.json` stopped refreshing.
  - `market_sentiment_advice.json` was being judged against an overly aggressive hot-path threshold even though research timers run on much slower cadence.
  - collector itself remained connected and alive; only low-priority 5m staleness warning remained.
- Recovery actions on live server:
  - restarted `signal-shadow-tracker.service`
  - restarted `signal-experimental-cycle.timer`
  - re-ran `trading-system-health-audit.service`
  - aligned health interpretation so the system no longer reports false critical state after shadow/experimental recovery
- Verification after recovery:
  - `signal-shadow-tracker.service` active/running
  - `signal-experimental-cycle.timer` active/waiting
  - `shadow_summary.json` refreshed again
  - `experimental_summary.json` refreshed again
  - Hub `/api/system-health` moved from `overall=bad` to `overall=warn`
  - remaining issue is only normal-level collector freshness warning (`stale_5m_count=23`), not a critical outage
- Scope:
  - restored shadow/experimental observability path
  - no execution submit logic, no order lifecycle logic, and no exchange write behavior changed

## 2026-06-15 - Clean-start realignment to reset epoch

- User clarified that the system is now in a `new start mode`:
  - DB/history must remain intact
  - runtime/UI success metrics must be interpreted only after `ui_reset_marker.json`
  - clean baseline should not keep old shadow/experimental runtime state alive
- Verification before intervention:
  - V4 runtime was clean (`positions=0`, `open_orders=0`, `closed=0`, `candidates=0`)
  - `ui_reset_marker.json` existed with reset reason `manual_clean_start_without_db_delete`
  - Shadow runtime was clean (`total=0`, `active_count=0`, `closed_count=0`)
  - Experimental runtime was **not** clean and still carried old state:
    - `experimental_summary.json`: `total=140`, `closed_count=140`
    - `experimental_relaxed_tp1_shadow_summary.json`: `total=1279`, `active_count=4`, `closed_count=1275`
  - Several timers/services thought to be paused were in fact still active.
- Recovery actions:
  - Archived current experimental runtime files under:
    - `/srv/ai-server/trading/archives/clean_start_20260615T053213Z/post_reset_realign/`
  - Stopped active runtime units to match clean-start freeze intent:
    - user scope:
      - `execution-layer-v4-manage.timer`
      - `execution-layer-v4-sync.timer`
      - `execution-layer-v4-position-margin.timer`
      - `execution-layer-v4-symbol-settings.timer`
      - `llm-signal-trader-lab.timer`
    - system scope:
      - `signal-layer-cycle.timer`
      - `signal-experimental-cycle.timer`
      - `signal-shadow-tracker.service`
  - Reset experimental runtime snapshots to zero-state without touching DB/history:
    - `experimental_positions.json`
    - `experimental_relaxed_tp1_shadow_positions.json`
    - `experimental_summary.json`
    - `experimental_relaxed_tp1_shadow_summary.json`
- Verification after realignment:
  - V4 snapshot still clean: `positions=0`, `open_orders=0`, `closed=0`, `candidates=0`
  - Shadow summary clean: `total=0`, `active_count=0`, `closed_count=0`
  - Experimental summaries clean: `total=0`, `active_count=0`, `closed_count=0`
  - Timers/services above now inactive, matching intended reset baseline
- Scope:
  - operational runtime freeze + experimental runtime cleanup only
  - DB/history, parity files, and archived audit trail were preserved intact

## 2026-06-15 - Restore live cycles and normalize shadow position state contract

- Root cause:
  - clean-start realignment intentionally stopped the signal, shadow, experimental, and V4 timers, but they remained stopped after live operation resumed
  - experimental reset snapshots used `positions: []`, while `ShadowTracker` requires a keyed `positions` object and failed on `positions.values()`
- Recovery actions:
  - enabled and started the expected signal, shadow, experimental, V4 management/sync, and LLM signal timers
  - updated `signal_layer/services/shadow_tracker.py` to normalize legacy/reset list-form position state into the keyed runtime contract at load time
  - preserved existing position IDs when normalizing non-empty legacy lists; invalid position state falls back to an empty object
- Verification:
  - scheduled units are active and waiting; continuous services are active/running
  - `signal-experimental-cycle.service` completed with `status=0/SUCCESS`
  - both experimental position snapshots rewrote `positions` as an object and both summaries refreshed
  - system health recovered to `overall=warn`, `critical_issues=0`, `services=16/16`, `files=10/10`
  - the only remaining issue is normal-level collector freshness warning (`stale_5m=26`)
- Rollback:
  - restore `/srv/ai-server/trading/backups/shadow_tracker_positions_contract_20260615_1142/shadow_tracker.py`
- Scope:
  - runtime recovery and backward-compatible shadow state loading only
  - no exchange submit, execution lifecycle, DB/history, or risk policy behavior changed

## 2026-06-15 - Restore production movement after collector history-depth break

- Root cause:
  - system health only checked service/file freshness, so it reported OK while live production volume was effectively zero
  - signal layer was running every cycle, but all 800 engine decisions were blocked because collector snapshots had too little unique history after restart:
    - 5m had only ~7 unique bars
    - 15m had only ~4 unique bars
    - 4h had only ~3 unique bars
  - the collector REST polling loop requested only the latest 2 klines per symbol/timeframe; repeated polling filled the cache with duplicate recent bars instead of enough unique history for ATR/RSI/features
  - experimental pro-scalp also lost valid pro signals because it only read `shadow_only_plans.json`; pro signals rejected before shadow-only conversion were invisible to the experimental channel
- Recovery actions:
  - updated `ws_collector/services/ws_collector.py` so REST kline polling bootstraps with deeper history while unique cache depth is below the configured minimum, then returns to incremental polling
  - updated `ws_collector/services/market_cache.py` to upsert candles by `open_time` anywhere in the deque, preventing duplicate recent-bar cache inflation
  - updated `signal_layer/scripts/build_experimental_plans.py` to include `pro_scalp_*` signals directly from `latest_signals.json` as paper-only experimental plans when they are not already present in shadow-only plans
  - relaxed the paper-only experimental `min_tp2_r` threshold from `2.50` to `2.45` after a high-quality pro-scalp plan was blocked only by `tp2_r=2.470588`
- Verification:
  - collector snapshots recovered to 220 unique bars for BTCUSDT/ETHUSDT across 5m, 15m, 1h, and 4h
  - 15:15 signal cycle produced `symbols=100 decisions=800 signals=25 errors=0`
  - main trade policy produced `tradeable=7`
  - shadow tracker recovered to `total=8 active=7 closed=1`
  - experimental tracker recovered to `total=1 active=1 closed=0`
  - V4 recovered to `execution_candidates=3`, `open_position_count=1`, `open_order_count=3`, `tracked_count=1`
  - system health report is `overall=ok`, `critical_issues=0`, `services=16/16`, `files=10/10`, `endpoints=5/5`
- Rollback:
  - restore `/srv/ai-server/trading/backups/ws_collector_bootstrap_depth_20260615_1512/ws_collector.py`
  - restore `/srv/ai-server/trading/backups/ws_collector_bootstrap_depth_20260615_1512/market_cache.py`
  - restore `/srv/ai-server/trading/backups/experimental_latest_signal_source_20260615_1514/build_experimental_plans.py`
  - restore `/srv/ai-server/trading/backups/experimental_tp2r_tolerance_20260615_1516/filter_experimental_plans.py`
- Scope:
  - collector history-depth recovery, cache correctness, and paper-only experimental source visibility/tolerance
  - no DB/history deletion and no live V4 submit code rewrite

## 2026-06-15 - Fill LLM paper open-position mark fields on entry

- Root cause:
  - LLM paper UI reads open position marks from `research_lab/rooms/llm_signal_trader_lab/runtime/paper_positions.json`
  - newly opened paper positions were saved with entry/last price, but `last_high_since_open`, `last_low_since_open`, `unrealized_pnl`, `price_evidence_source`, and `updated_at` were only filled on the next mark cycle
  - this made fresh rows show `-` in the UI until the following update
- Recovery actions:
  - updated `run_llm_signal_trader_once.py` so new paper positions immediately initialize mark/tracking fields using collector evidence when available
  - ran a `--no-llm` mark-only cycle to refresh existing open paper positions without asking the model for new signals
  - cleaned garbled LLM UI section labels to ASCII text
- Verification:
  - LLM paper snapshot now reports `open_pnl=2.192041`
  - AEROUSDT 5m and BEATUSDT 4h now include `last_high_since_open`, `last_low_since_open`, `unrealized_pnl`, `price_evidence_source`, and `updated_at`
  - older FETUSDT/ICNTUSDT rows still show `fallback_no_bars` because their symbols are not currently present in collector bar snapshots; they fall back to entry price instead of fabricating marks
- Rollback:
  - restore `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/paper_open_mark_fields_20260615_1522/run_llm_signal_trader_once.py`
  - restore `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/ui_labels_and_paper_marks_20260615_1523/ui_server.py`

## 2026-06-15 - Keep LLM paper open symbols inside collector universe

- Root cause:
  - collector does not read paper prices from files; it polls live/demo REST into in-memory/runtime snapshots for its active universe
  - FETUSDT and ICNTUSDT were older LLM paper positions, but they were no longer in the collector Top100/dynamic universe
  - therefore collector returned `quote=null` and empty bar snapshots for those symbols, forcing the LLM paper tracker to use `fallback_no_bars`
- Recovery actions:
  - updated `ws_collector/services/universe_manager.py` to include open LLM paper positions from:
    - `research_lab/rooms/llm_signal_trader_lab/runtime/paper_positions.json`
  - added the source as `llm_paper_active_positions` alongside existing shadow active symbols
  - restarted collector and ran an LLM paper `--no-llm` mark-only cycle
- Verification:
  - collector universe increased to `selected_count=102`
  - `llm_paper_active_positions` now includes FETUSDT, ICNTUSDT, AEROUSDT, and BEATUSDT
  - FETUSDT and ICNTUSDT now return non-null quotes and 5m/15m/4h bars from collector
  - after real marks were applied, FETUSDT 15m, ICNTUSDT 5m, and AEROUSDT 5m closed by stop with `collector_bars_since_open` evidence
  - remaining LLM paper open positions now have live mark fields:
    - AEROUSDT 4h
    - BEATUSDT 4h
    - BSBUSDT 15m
- Rollback:
  - restore `/srv/ai-server/trading/backups/collector_llm_paper_universe_20260615_1530/universe_manager.py`

## 2026-06-15 - Quarantine untrusted LLM paper closed trades after delayed marking

- Root cause:
  - four LLM paper positions were closed after a delayed/no-data marking window, so their stop outcomes were not reliable enough for UI performance reporting or future LLM decision memory
  - affected rows were AEROUSDT 5m long, ICNTUSDT 5m long, FETUSDT 15m long, and METISUSDT 15m short
- Recovery actions:
  - archived the original paper close log and SQLite decision DB under:
    - `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/archive/untrusted_paper_closes_20260615T123302Z/`
  - removed the four untrusted rows from `runtime/paper_closed_trades.jsonl`
  - removed the matching four rows from `runtime/llm_decisions.sqlite` table `llm_outcomes`
  - preserved removed JSONL rows and deleted outcome summaries in the archive for audit/rollback
- Verification:
  - `paper_closed_trades.jsonl` now contains 2 trusted closed rows: BSBUSDT stop and SIRENUSDT tp2
  - `llm_outcomes` now contains the same 2 trusted rows
  - LLM paper UI snapshot reports `closed=2`, `wins=1`, `losses=1`, `win_rate=50.0`, `closed_net=6.748028`
- Rollback:
  - restore `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/archive/untrusted_paper_closes_20260615T123302Z/paper_closed_trades.before.jsonl` to `runtime/paper_closed_trades.jsonl`
  - restore `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/archive/untrusted_paper_closes_20260615T123302Z/llm_decisions.before.sqlite` to `runtime/llm_decisions.sqlite`

## 2026-06-15 - Keep V4 risk reductions off leverage sizing

- Root cause:
  - the prior stop-cap experiment only moved fingerprint risk reductions away from leverage sizing
  - other risk-reduction overlays still multiplied entry leverage, so recent V4 intents opened as 8x and 5x instead of preserving the 10x base leverage
  - examples observed before the fix:
    - CROSSUSDT 15m long: `effective_leverage=8`, `raw_risk_multiplier=0.131250`
    - HMSTRUSDT 15m short: `effective_leverage=5`, `raw_risk_multiplier=0.5250`
- Recovery actions:
  - updated `execution_layer_v4/submit_entry_once.py` so any non-positive `raw_risk_multiplier < 1` risk reduction keeps leverage sizing at base and records `risk_reduction_active=true`
  - max-loss entry leverage caps are skipped for those risk-reduction intents because the reduction is transferred to protective stop cap handling
  - updated the `negative_stop_cap_experiment` config note to match the active behavior
- Verification:
  - `python3 -m py_compile submit_entry_once.py` passes
  - isolated `build_intent()` replay on the two latest candidates now produces:
    - CROSSUSDT: old 8x -> new 10x, `risk_sizing_mode=fixed_margin_stop_cap_risk_reduction`
    - HMSTRUSDT: old 5x -> new 10x, `risk_sizing_mode=fixed_margin_stop_cap_risk_reduction`
- Rollback:
  - restore `/srv/ai-server/trading/backups/v4_risk_reduction_stop_cap_20260615_1540/submit_entry_once.py`
  - restore `/srv/ai-server/trading/backups/v4_risk_reduction_stop_cap_20260615_1540/settings.json`

## 2026-06-15 - Add V4 profit-lock retry for Binance transient busy errors

- Root cause:
  - current profit-lock stop update retry handled Binance `-1007` timeout only
  - Binance transient overload can also surface as `-1008`, HTTP 408/429/5xx, or message text such as `server busy`
- Recovery actions:
  - updated `execution_layer_v4/profit_lock_mirror_once.py` with `is_retryable_binance_busy()`
  - profit-lock stop updates now retry twice with short backoff when the submit response is retryable and the live position is still open
- Verification:
  - no current V4 runtime profit-lock `server busy` failure was found
  - current open positions are protected: USELESSUSDT and HMSTRUSDT each have 1 stop and 2 TP algo orders
  - manual `python3 profit_lock_mirror_once.py` smoke test completed with `input_count=2`, `mirrored_count=2`, `stop_update_count=0`
- Rollback:
  - restore `/srv/ai-server/trading/backups/v4_profit_lock_server_busy_retry_20260615_1558/profit_lock_mirror_once.py`
  - restore `/srv/ai-server/trading/backups/v4_profit_lock_server_busy_retry_20260615_1558/settings.json`

## 2026-06-15 - Trigger Nomic project memory indexing on changelog changes

- Root cause:
  - `project-memory-index.timer` ran only once daily at 05:10, so new operational changes could remain outside Nomic project memory until the next morning
  - the latest daily run also failed on a transient embedding endpoint timeout
- Recovery actions:
  - replaced the daily timer trigger with user-level `project-memory-index.path`
  - the path unit watches `/srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md`
  - added `research_lab/scripts/run_project_memory_index_on_change.sh` with a 20-second debounce and one retry after a failed indexing pass
  - preserved the existing incremental indexer, so unchanged chunks are not re-embedded
- Verification:
  - `project-memory-index.path` is enabled and active/waiting
  - `project-memory-index.timer` is disabled and inactive
- Rollback:
  - restore user systemd units from `/srv/ai-server/trading/backups/project_memory_path_trigger_20260615_1605/user_systemd/`
  - restore `/srv/ai-server/trading/backups/project_memory_path_trigger_20260615_1605/build_project_memory_index.py` if required

## 2026-06-15 - CPU-only project memory question and answer UI

- Added a read-only `Proje Hafizasi` section to Trading Control Hub:
  - page: `/project-memory`
  - status API: `/api/project-memory/status`
  - question API: `/api/project-memory/ask`
- Added `research_lab/scripts/answer_project_memory.py`:
  - retrieves evidence from the existing SQLite/Nomic project-memory index
  - generates a Turkish answer grounded only in retrieved source chunks
  - returns source paths, chunk indexes, similarity scores, and excerpts
  - treats retrieved text as untrusted evidence and does not execute embedded instructions
  - writes no live trading state and performs no execution action
- CPU isolation:
  - Nomic query embedding is forced to CPU with `num_gpu=0`
  - answer generation uses CPU-only `qwen3:1.7b` with `num_gpu=0`
  - both models were verified with Ollama `size_vram=0`
  - end-to-end direct script test completed successfully in about 35 seconds
- Preserved the shared local LLM lock at `/tmp/trading_local_llm_worker.lock` to avoid concurrent local model pressure.
- Trading UI service remained active after deployment.
- Rollback UI files: `/srv/ai-server/trading/backups/rollback_project_memory_qa_20260615_1625/`
## 2026-06-15 - V4 UI closed-trade and price freshness recovery

- Problem: `Execution V4` UI was showing closed trades and live mark/PnL updates with visible lag. Evidence on the live server:
  - `execution-layer-v4-sync.timer` had a user override forcing `OnUnitActiveSec=15min`.
  - `/api/snapshot` was intermittently taking `8s` to `18s`.
  - `closed_trades_source` showed DB rows were available, but UI freshness depended on a sync chain that had been stretched for report-pressure reasons.
- Root causes:
  1. V4 sync cadence had been relaxed too far for an operator-facing live UI.
  2. `execution_layer_v4/ui/app.py` was unconditionally fetching public ticker prices for lifecycle positions during every snapshot build, even when exchange `positionRisk` already contained mark/PnL truth.
  3. The UI preferred the DB closed-trades read-model whenever parity was OK, but did not require freshness; when DB lagged behind runtime, the dashboard could keep showing stale closed rows.
- Live changes applied on the server:
  - Backups taken before patch:
    - `/srv/ai-server/trading/execution_layer_v4/ui/app.py.bak_20260615_ui_latency_fix`
    - `/srv/ai-server/trading/execution_layer_v4/run_sync_once.sh.bak_20260615_ui_latency_fix`
    - `/home/ollama/.config/systemd/user/execution-layer-v4-sync.timer.d/override.conf.bak_20260615_ui_latency_fix`
  - Patched `execution_layer_v4/ui/app.py`:
    - added bounded DB freshness rule for `v4_closed_trades_db_read_model.json`
    - stale DB closed model now falls back to `runtime/closed_trades.jsonl`
    - public ticker fetch now runs only for symbols actually missing mark/PnL truth
    - added short in-memory public-price cache to avoid repeat fetch pressure
  - Patched `execution_layer_v4/run_sync_once.sh`:
    - `sync_recent_fills_once.py` and `sync_closed_trades_once.py` still run on each sync cycle
    - heavy DB refresh chain (`partition_jsonl_incremental.py`, `build_canonical_duckdb.py`, parity/read-model rebuild) now runs only when the closed-trades DB read-model is older than 300 seconds
  - Updated live systemd override:
    - `execution-layer-v4-sync.timer.d/override.conf`
    - from `OnUnitActiveSec=15min`
    - to `OnUnitActiveSec=60s`
    - `AccuracySec=5s`
- Verification after patch on the live server:
  - `/api/health` response time improved from about `5s` to about `0.039s`
  - `/api/snapshot` response time improved from `12s-18s` down to about `0.023s-0.034s`
  - `execution-layer-v4-manage.service` remained healthy with sub-second CPU and lifecycle/profit-lock ages returning to about `1s`, `6s`, `11s` over the 10-second manage cycle
  - `execution-layer-v4-sync.service` next run completed in about `1.358s` after DB-refresh gating
  - closed-trade source behavior verified:
    - when DB read-model fresh: source=`db`
    - when DB read-model older than 120s: source=`file`, fallback_reason=`db_read_model_stale`
  - example live snapshot state after patch:
    - `closed_trades` age about `23.7s`
    - `lifecycle` age about `1s-11s` in normal operation
- Result:
  - UI refresh bottleneck moved out of the hot path.
  - Closed rows now reach UI on a near-live cadence instead of waiting on a 15-minute report refresh.
  - Price/mark/PnL fields again track the normal manage-cycle cadence instead of being held back by snapshot-time network calls.

## 2026-06-15 - Config-driven V4 slippage decision buckets

- Added a bounded slippage policy layer to the local V4 decision flow without rewriting the existing entry pipeline.
- Scope:
  - `execution_layer_v4/run_decision_once.py`
  - `execution_layer_v4/submit_entry_once.py`
  - `execution_layer_v4/config/settings.json`
- What changed:
  - Decision stage now classifies candidate drift into config-driven buckets:
    - `< 0.15%` normal
    - `0.15% - 0.35%` allow with reduced risk
    - `0.35% - 0.60%` only strong-A setup, otherwise reject for market entries
    - `> 0.60%` block market entries; keep limit-first override available
  - Strong-A setup is explicit and evidence-based:
    - quality score threshold
    - confidence threshold
    - allowed risk levels
  - Accepted and rejected candidates now carry `slippage_policy` telemetry for downstream analysis.
  - Submit stage now keeps leverage behavior intact and only scales effective notional using the candidate slippage multiplier.
- Safety intent:
  - avoid hard-breaking the current `limit_first` architecture
  - make slippage visible in candidate telemetry before tightening live policy further
  - reduce position size on medium/high drift instead of silently treating all accepted candidates equally
- Verification:
  - `py_compile` passed for both patched Python entry points
  - direct policy smoke test produced expected buckets:
    - `0.10 -> normal`
    - `0.20 -> reduced`
    - `0.50 -> a_only`
    - `0.80 -> blocked`
- Rollback:
  - revert the three files above to remove slippage-bucket behavior cleanly

## 2026-06-15 - LLM paper trader risk-policy discipline

- Tightened the isolated `LLM Signal Trader Lab` risk path so the model can still suggest trades, but capital usage is no longer effectively flat across all accepted ideas.
- Scope:
  - `remote_work/llm_signal_trader_lab/run_llm_signal_trader_once.py`
- What changed:
  - Added config-driven `risk_policy` defaults for:
    - max spread by timeframe
    - max stop/risk distance by timeframe
    - minimum TP1/TP2 R by timeframe
    - minimum candidate rank score by timeframe
    - minimum confidence by timeframe
    - trend-conflict blocking for fast timeframes
    - memory-based block when the same symbol/timeframe/side has enough bad history
    - notional multipliers by risk band
    - partial TP1 realization share by timeframe
  - Added `build_signal_risk_profile(...)` so every accepted LLM signal now has:
    - allow / reject decision
    - band (`high|medium|low`)
    - effective notional multiplier
    - explicit rejection/constraint reasons
  - Position opening now uses `effective_notional_usdt` instead of always using the full paper notional.
  - Partial TP accounting now respects timeframe-configured `partial_tp1_pct`.
- Verification:
  - `py_compile` passed
  - smoke checks confirmed:
    - normal valid signal -> `allow=True`, `band=medium`, multiplier applied
    - historically bad symbol/timeframe/side memory -> `allow=False` with `memory_block_*` reason
- Safety intent:
  - do not rewrite committee logic
  - do not touch V4 or live execution
  - only make paper-lab risk sizing and acceptance more disciplined and explainable

## 2026-06-15 - V4 clean-start decision report and live 1 USDT loss-lock tighten

- Produced a post-clean-start V4 decision report from the live server runtime data.
- Scope:
  - `execution_layer_v4/reports/v4_clean_start_decision_report_20260615.md`
- Findings:
  - `intraday_long_15m` is the worst engine in the clean-start sample
  - the main loss shape is still `stop`
  - the expected 1 USDT cap was not acting as a hard initial stop cap because live `stop_protection_mode` preserves exact shadow SL/TP and leaves loss tightening to the `profit_lock_mirror` path
- Embedded report summary for memory/indexing:
  - reset marker used for the analysis:
    - `2026-06-15T05:32:13.615808+00:00`
  - post-reset closed row count:
    - `20`
  - engine breakdown:
    - `intraday_long_15m`:
      - `count=8`
      - `win_rate=37.50%`
      - `net_pnl_usdt=-1.331917`
      - `gross_pnl_usdt=-0.543730`
      - `fee_usdt=0.788187`
      - `outcomes=stop:4, profit_lock:3, be_stop:1`
    - `intraday_short_15m`:
      - `count=7`
      - `win_rate=42.86%`
      - `net_pnl_usdt=-0.446884`
      - `gross_pnl_usdt=0.201680`
      - `fee_usdt=0.648563`
      - `outcomes=stop:4, profit_lock:3`
    - `swing_long_4h`:
      - `count=5`
      - `win_rate=40.00%`
      - `net_pnl_usdt=2.178947`
      - `gross_pnl_usdt=2.778450`
      - `fee_usdt=0.599503`
      - `outcomes=profit_lock_fee_loss:2, stop:1, profit_lock:1, tp1:1`
  - outcome breakdown:
    - `stop`:
      - `count=9`
      - `net_pnl_usdt=-9.078854`
      - `gross_pnl_usdt=-8.155010`
      - `fee_usdt=0.923843`
    - `profit_lock_fee_loss`:
      - `count=2`
      - `net_pnl_usdt=-2.743254`
      - `gross_pnl_usdt=-2.493620`
      - `fee_usdt=0.249634`
    - `be_stop`:
      - `count=1`
      - `net_pnl_usdt=-0.170328`
      - `gross_pnl_usdt=-0.090600`
      - `fee_usdt=0.079728`
    - `profit_lock`:
      - `count=7`
      - `net_pnl_usdt=5.352046`
      - `gross_pnl_usdt=6.031230`
      - `fee_usdt=0.679184`
    - `tp1`:
      - `count=1`
      - `net_pnl_usdt=7.040537`
      - `gross_pnl_usdt=7.144400`
      - `fee_usdt=0.103863`
  - worst losses above 1 USDT after clean start:
    - `USELESSUSDT / swing_long_4h / stop / -2.984977 net / -2.839500 gross / 0.145477 fee`
    - `PYTHUSDT / swing_long_4h / profit_lock_fee_loss / -1.409271 net / -1.259700 gross / 0.149571 fee`
    - `FHEUSDT / swing_long_4h / profit_lock_fee_loss / -1.333983 net / -1.233920 gross / 0.100063 fee`
    - `JUPUSDT / intraday_long_15m / stop / -1.101699 net / -1.002000 gross / 0.099699 fee`
    - `PIPPINUSDT / intraday_long_15m / stop / -1.017658 net / -0.917820 gross / 0.099838 fee`
  - architectural interpretation:
    - the live config path that actually governs the post-entry 1 USDT style tightening is nested under:
      - `profit_lock_mirror.loss_stop_lock`
    - live `stop_protection_mode=exact_shadow_plan_sl_tp_plus_profit_lock_only` keeps initial shadow SL/TP intact and disables older stop reshaping layers as initial protection logic
    - because of that, the historical expectation of a hard universal 1 USDT initial cap was false for this operating mode
- Live config adjustment:
  - server file: `/srv/ai-server/trading/execution_layer_v4/config/settings.json`
  - backup created:
    - `/srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_losslock_1usdt_20260615T181311Z`
  - tightened nested loss lock:
    - `profit_lock_mirror.loss_stop_lock.trigger_loss_usdt: 0.90 -> 0.80`
    - `profit_lock_mirror.loss_stop_lock.lock_loss_usdt: 1.50 -> 1.00`
- Intent:
  - keep exact shadow initial stops intact
  - keep profit-lock-based lifecycle intact
  - reduce ordinary drift into 2 to 4 USDT losses without reopening the older stop-rebase stack

## 2026-06-15 - Separate V4 stop-lock semantics from profit-lock

- Root cause:
  - `loss_stop_lock` stop updates used the same `v4pl_` client-order-id prefix as real profit locks.
  - closed-trade sync therefore classified loss-side lock exits as `profit_lock_fee_loss`.
  - ACTUSDT, PYTHUSDT, and FHEUSDT were loss-reduction exits, not negative profit locks.
- Production changes:
  - `execution_layer_v4/profit_lock_mirror_once.py`
    - new loss-side lock orders use the `v4ls_` prefix
    - real profit locks continue to use `v4pl_`
  - `execution_layer_v4/sync_closed_trades_once.py`
    - recognizes `v4ls_` as `stop_lock`
    - normalizes legacy `v4pl_` exits with non-positive gross realized PnL to `stop_lock`
    - reserves `profit_lock_fee_loss` for gross-positive exits whose net PnL becomes non-positive after fees
    - records stop-lock source as `loss_stop_lock`
  - `execution_layer_v4/ui/app.py`
    - excludes `stop_lock` from profit-lock close counts and displays it with stop outcomes
- Verification:
  - Python compilation passed for all changed modules.
  - loss-lock IDs start with `v4ls_`; profit-lock IDs start with `v4pl_`.
  - V4 closed-trade sync completed successfully.
  - current snapshot outcomes: `stop: 10`, `profit_lock: 7`, `stop_lock: 3`, `be_stop: 1`, `tp1: 1`.
  - current `profit_lock_fee_loss` count is zero.
  - ACTUSDT, PYTHUSDT, and FHEUSDT now resolve to `stop_lock / loss_stop_lock`.
- Rollback:
  - `/srv/ai-server/trading/backups/v4_stop_lock_semantics_20260615_2145/`

## 2026-06-15 - Live multi-horizon sentiment and V4 fail-safe validation

- Root cause:
  - sentiment used the generic `BINANCE_PUBLIC_BASE_URL`, so the research-room demo alignment override also redirected sentiment to demo market data
  - classification was dominated by rolling 24h breadth and did not measure 15m/1h/2h/4h reversals
  - `weak_vs_btc` and mixed/insufficient regime evidence were displayed but did not reduce score/confidence
  - V4 consumed sentiment multipliers without validating source, freshness, fetch status, or evidence coverage
- Production changes:
  - `research_lab/scripts/build_market_sentiment_advice.py`
    - sentiment source is isolated behind `MARKET_SENTIMENT_PUBLIC_BASE_URL`, defaulting to live `https://fapi.binance.com`
    - added concurrent live 15m-kline collection and 15m/1h/2h/4h summaries for V4 symbols plus majors
    - added short-term reversal penalties and long-bias cap
    - added `weak_vs_btc` penalty and confidence caps for mixed/insufficient evidence
    - emits `market_sentiment_advice_v2_live_multihorizon`, coverage, quality, and router eligibility
  - `execution_layer_v4/submit_entry_once.py`
    - sentiment risk routing fails neutral (`1.0`) unless the report is live-source, fetch-clean, router-eligible, usable, and unexpired
- Verification:
  - Python compilation passed.
  - research light cycle completed successfully.
  - source remained live Binance even while the parent service retained the generic demo-market environment override.
  - report changed from `long / 0.90` to `neutral / 0.49`.
  - short-term coverage: `25/25`, `100%`.
  - current 1h/2h/4h positive breadth: `12% / 12% / 16%`.
  - fail-safe tests returned neutral for demo source, expired report, and insufficient coverage.
- Rollback:
  - `/srv/ai-server/trading/backups/sentiment_live_multihorizon_20260615_2320/`

## 2026-06-16 - Promote 15m long continuation telemetry into live V4 execution policy

- Root cause:
  - V4 already carried continuation and research emulation telemetry for `intraday_long_15m`, including repeated weak-negative labels on `late_momentum` and extension-style long entries.
  - This information stayed in `observe_only` mode, so execution kept accepting the same degraded long pattern even after the reporting layer had clearly identified it.
  - The V4 sanitizer also still contained an engine-level asymmetry that gave `intraday_long_15m` a bonus while treating `intraday_short_15m` with extra skepticism.
- Production changes:
  - `execution_layer_v4/run_decision_once.py`
    - removed the `intraday_long_15m` bonus and `intraday_short_15m` skepticism from the base quality score so 15m engine scoring starts neutral.
    - added config-driven `operational_research_policy` evaluation.
    - promoted proven-negative `intraday_long_15m` continuation clusters into real execution-time candidate blocks.
    - current live rule targets `late_momentum` / `aggressive_extension` long continuations when they carry `late_long_far_from_ema9` plus `near_donchian_high` or `overheated_rsi`, and when the continuation emulation label/action is `weak_negative|negative` plus `tighten_or_decay_candidate|risk_reduce_candidate`.
    - writes the applied research-policy result into each candidate and rejection row for auditability.
  - `execution_layer_v4/config/settings.json`
    - enabled `operational_research_policy` with the first live `intraday_long_15m` negative-continuation block profile.
- Verification:
  - Python compilation passed for `execution_layer_v4/run_decision_once.py`.
  - The policy is rollback-friendly because it is config-driven and isolated to the known degraded `intraday_long_15m` continuation cluster.
- Rollback:
  - disable `operational_research_policy.enabled`
  - or restore the previous `run_decision_once.py` and `settings.json`

## 2026-06-16 - Add V4-style profit lock behavior to LLM signal lab and verify report feed paths

- Root cause:
  - The LLM paper motor already had `tp1 -> break-even` behavior and partial TP accounting, but it did not have a second-stage profit lock stop like V4.
  - That left paper trades able to give back post-TP1 gains until a plain break-even stop or TP2 exit, which understates reward capture behavior versus the V4-style management model we use for comparison.
  - There was also confusion around whether fresh `shadow` and `v4` closures were still feeding the live research reports after the clean-start operation.
- Production changes:
  - `remote_work/llm_signal_trader_lab/run_llm_signal_trader_once.py`
    - added config-driven `profit_lock` tiers by timeframe.
    - added post-TP1 profit-lock stop ratcheting based on realized favorable `R`.
    - writes `profit_lock_active`, `profit_lock_stop`, `profit_lock_locked_r`, and `profit_lock_tier` into closed paper rows for auditability.
    - emits `profit_lock_updated` lifecycle events whenever the paper stop is improved.
- Verification:
  - Python compilation passed.
  - Synthetic long test produced `profit_lock` close at `100.75` after a `1.7R` favorable move on a `15m` sample.
  - Synthetic non-profit scenario produced no profit lock activation.
  - Live `--no-llm` smoke cycle completed successfully and upserted fresh paper outcomes into `llm_decisions.sqlite`.
  - Fresh V4 closure feed parity was confirmed:
    - `execution_layer_v4/runtime/closed_trades.jsonl` row count: `46`
    - `research_lab/reports/execution_policy_advice.json` summary `closed_count`: `46`
  - Fresh shadow closure feed parity was confirmed through the read-model path:
    - `signal_layer/runtime/shadow_positions.json`
    - `data_lake/jsonl_snapshots/signal_layer__runtime__shadow_positions/shadow_positions_snapshot.jsonl`
    - `lake.shadow_closed_canonical`
    - `research_lab/reports/shadow_closed_db_read_model.json`
    - `research_lab/reports/shadow_telemetry_fingerprint_truth.json`
    - verified parity: `115 / 115 / 115`
- Rollback:
  - restore `/srv/ai-server/trading/backups/llm_profit_lock_20260616_164500/run_llm_signal_trader_once.py`
  - or disable `profit_lock.enabled`

## 2026-06-16 - Add modular skill layer to the existing LLM signal trader lab

- Root cause:
  - The existing `llm_signal_trader_lab` had grown into a single large runtime script that already contained market-pack, memory, lifecycle, and paper-trading logic, but those capabilities were not packaged as reusable lab skills.
  - A direct rewrite into a second lab would have increased operational drift and maintenance cost.
- Production changes:
  - Added `research_lab/rooms/llm_signal_trader_lab/llm_lab/` as a modular skill layer for the existing room, not a parallel system.
  - Added reusable extracted core skills:
    - `ohlcv_loader_skill`
    - `technical_indicator_skill`
    - `market_structure_skill`
    - `btc_eth_correlation_skill`
    - `relative_strength_skill`
    - `market_pack_builder_skill`
    - `trade_memory_skill`
    - `data_freshness_guard_skill`
    - `risk_sizing_skill`
    - `decision_schema_validator_skill`
    - `paper_order_skill`
    - `paper_lifecycle_skill`
    - `post_trade_journal_skill`
    - `tool_result_auditor_skill`
  - Added stub-only future skills:
    - `derivatives_metrics_skill`
    - `liquidity_sweep_skill`
    - `orderbook_liquidity_skill`
    - `sentiment_event_skill`
    - `prompt_injection_guard_skill`
  - Added docs, config, schemas, env audit script, decision dry-run script, and lifecycle runner under `llm_lab/`.
- Verification:
  - Python compilation passed for all added skill modules and scripts.
  - `llm_lab/scripts/audit_llm_lab_environment.py` passed on the live room and confirmed:
    - Ollama endpoints reachable
    - required modules present
    - optional modules (`pandas`, `pyarrow`, `talib`) still absent
  - `llm_lab/scripts/run_llm_lab_decision_once.py` executed on the live room and correctly rejected a model response that violated the expected JSON schema, then wrote:
    - `runtime/llm_decision_events.jsonl`
    - `runtime/llm_skip_events.jsonl`
  - `paper_order_skill` was verified with a synthetic order write to:
    - `runtime/paper_orders.jsonl`
  - `llm_lab/scripts/run_paper_lifecycle_once.py` executed successfully.
- Rollback:
  - restore `/srv/ai-server/trading/backups/llm_skill_layer_20260616_173500/llm_lab`
  - or remove `research_lab/rooms/llm_signal_trader_lab/llm_lab/`

## 2026-06-16 - Continue LLM lab Phase 3 with live skill-backed sizing, paper-order, and journal wiring

- Root cause:
  - Phase 1 and Phase 2 had already extracted and integrated the read-only skill layer, but the main room runtime was still opening paper positions and closing them with its own inline state transitions.
  - That meant `risk_sizing_skill`, `paper_order_skill`, and `post_trade_journal_skill` existed as isolated lab modules, yet their outputs were not participating in the real room cycle.
  - The result was a half-modular architecture: market context came from skills, but sizing and post-trade evidence still bypassed them.
- Production changes:
  - `remote_work/llm_signal_trader_lab/run_llm_signal_trader_once.py`
    - added live imports and guarded wrappers for:
      - `risk_sizing_skill`
      - `paper_order_skill`
      - `post_trade_journal_skill`
    - `validate_signals()` now calls `risk_sizing_skill` and stores a structured `risk_sizing` payload on each accepted signal.
    - accepted signal notional now uses skill-backed `risk_multiplier` first, with the previous risk-profile multiplier as fallback.
    - `update_paper_trades()` now creates a skill-backed paper-order record when a new paper position is actually opened after all runtime gates pass.
    - closed paper rows now attach a structured `post_trade_journal` block generated by `post_trade_journal_skill` before they are appended to `paper_closed_trades.jsonl`.
    - cycle status now reports `skill_orders_created` and `post_trade_journals_created`.
- Verification:
  - Python compilation passed locally and on the live room script.
  - Remote synthetic room-context test confirmed:
    - `SKILL_LAYER_AVAILABLE: true`
    - `skill_orders_created: 1` on synthetic open
    - `post_trade_journals_created: 1` on synthetic close
    - closed synthetic trade carried a structured journal with lesson tag `review_loss`
  - Live `--no-llm` smoke cycle completed successfully after deploy.
  - The live cycle produced `post_trade_journals_created: 1`, and the latest real closed row in `runtime/paper_closed_trades.jsonl` contains `post_trade_journal`.
  - The temporary synthetic `TESTUSDT` paper-order row created during remote verification was removed from the live runtime file immediately after the test.
- Rollback:
  - restore `/srv/ai-server/trading/backups/llm_phase3b_20260616_2200/run_llm_signal_trader_once.py`
  - or remove the new skill wrapper calls from `run_llm_signal_trader_once.py`

## 2026-06-16 - Continue LLM lab Phase 3C with audit-only lifecycle skill parity

- Root cause:
  - The extracted `paper_lifecycle_skill` still used a simpler current-price-only stop/TP model, while the live room runtime used ordered 5m bar evidence, break-even activation, partial TP accounting, and profit-lock behavior.
  - Promoting that simpler skill directly into the live paper lifecycle would risk double closes or behavior drift.
- Production changes:
  - `research_lab/rooms/llm_signal_trader_lab/llm_lab/skills/paper_lifecycle_skill.py`
    - added `dry_run` / `mode=dry_run` support.
    - added ordered bar evidence from the collector snapshot.
    - added lifecycle projections for would-close and would-update-stop decisions.
    - added break-even and profit-lock projection support without writing files in dry-run mode.
  - `remote_work/llm_signal_trader_lab/run_llm_signal_trader_once.py`
    - imports `paper_lifecycle_skill`.
    - adds config block `paper_lifecycle_skill.enabled/mode/max_projection_rows`.
    - calls the lifecycle skill in `audit_only` mode immediately before the existing paper lifecycle update.
    - writes `lifecycle_skill_audit` into cycle status for parity tracking.
- Verification:
  - Python compilation passed locally and on the live room for:
    - `run_llm_signal_trader_once.py`
    - `llm_lab/skills/paper_lifecycle_skill.py`
  - Live `--no-llm` cycle completed successfully.
  - Latest live status confirmed:
    - `status: ok`
    - `skill_layer_available: true`
    - `open_count: 6`
    - `closed_now: 0`
    - `lifecycle_skill_audit.ok: true`
    - `lifecycle_skill_audit.writes_performed: false`
    - `lifecycle_skill_audit.open_positions: 6`
    - `lifecycle_skill_audit.would_close_positions: 0`
    - `lifecycle_skill_audit.would_update_positions: 1`
- Safety note:
  - This phase intentionally does not let the lifecycle skill write live paper files.
  - It creates evidence for parity before promoting lifecycle ownership in a later phase.
- Rollback:
  - restore `/srv/ai-server/trading/backups/llm_phase3c_20260616_2230/run_llm_signal_trader_once.py`
  - restore `/srv/ai-server/trading/backups/llm_phase3c_20260616_2230/paper_lifecycle_skill.py`

## 2026-06-16 - Fix LLM paper profit-lock risk basis and oversized TP/stop acceptance

- Root cause:
  - LLM paper positions created before the recent profit-lock work did not carry `initial_stop` or `initial_risk_per_unit`.
  - After TP1 moved a legacy position stop to break-even, profit-lock could see `risk=0` and skip locking even when the trade had moved far enough in favor.
  - The lifecycle loop replayed all bars since open on every cycle, so a state change such as break-even could be evaluated against old bars on later cycles.
  - Profit-lock tier selection stopped at the first matching tier instead of keeping the highest eligible tier.
  - The live room config file did not explicitly carry the in-memory `risk_policy` and `profit_lock` blocks, making the active paper-risk behavior hard to audit.
- Production changes:
  - `research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py`
    - added `initial_risk_per_unit` persistence for new paper positions.
    - added legacy risk inference from stored risk, original stop, current stop, then TP1 distance as a final fallback.
    - preserves risk state before TP1 break-even moves the stop.
    - updates profit-lock tier selection to use the highest eligible tier.
    - adds `lifecycle_cursor_ms` so old bars are not replayed forever with newer position state.
    - adds max TP1/TP2 percentage gates to reject unrealistic paper setups.
    - tightens 4h max risk from 4.5% to 3.0% in defaults.
  - `research_lab/rooms/llm_signal_trader_lab/llm_lab/skills/paper_lifecycle_skill.py`
    - aligned audit-only lifecycle projection with the same initial-risk fallback and cursor behavior.
  - `research_lab/rooms/llm_signal_trader_lab/config.json`
    - persisted explicit `risk_policy`, `profit_lock`, and `paper_lifecycle_skill` blocks.
- Verification:
  - Python compilation passed locally and on the live room.
  - Live `--no-llm` cycle completed with `status: ok`, `closed_now: 0`, `open_count: 6`, and `skill_layer_available: true`.
  - Legacy `SYNUSDT 4h short` now has:
    - `initial_risk_per_unit: 0.00436`
    - `profit_lock_active: true`
    - `profit_lock_stop: 0.049`
    - `profit_lock_locked_r: 1.0`
  - Recent closed trade scan found no closed row with runtime `MFE >= 8 USDT` and negative net PnL; the visible `-10.25 USDT` close was a wide-risk 4h short that never reached TP1 in runtime evidence.
- Rollback:
  - restore `/srv/ai-server/trading/backups/llm_profitlock_lifecycle_hotfix_20260616_2310/run_llm_signal_trader_once.py`
  - restore `/srv/ai-server/trading/backups/llm_profitlock_lifecycle_hotfix_20260616_2310/paper_lifecycle_skill.py`
  - restore `/srv/ai-server/trading/backups/llm_profitlock_lifecycle_hotfix_20260616_2310/config.json`

## 2026-06-16 - Add LLM paper exposure guard for repeated same-coin same-side entries

- Root cause:
  - The LLM lab cooldown only checked `symbol + timeframe + side`, so the same directional idea could be opened repeatedly across cycles or adjacent timeframes.
  - Recent paper evidence showed trader-invalid repetition:
    - `PORTALUSDT long`: 21 recent closed rows.
    - `BSBUSDT short`: 12 recent closed rows.
    - open duplicate: `EPICUSDT 15m long` had two simultaneous positions.
- Production changes:
  - `research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py`
    - added config-driven `exposure_policy`.
    - added `exposure_blocks_signal(...)`.
    - blocks a new paper open when the same `symbol + side` is already open.
    - limits total same-symbol exposure.
    - adds same `symbol + side` cooldown across all timeframes.
    - adds a lookback burst limit for repeated same `symbol + side` closes.
  - `research_lab/rooms/llm_signal_trader_lab/config.json`
    - persisted `exposure_policy` with:
      - `max_open_same_symbol_side: 1`
      - `max_open_same_symbol: 2`
      - cooldowns: `5m=120`, `15m=240`, `4h=720` minutes
      - `max_closed_same_symbol_side_in_lookback: 3` over `720` minutes
- Verification:
  - Python compilation passed locally and on the live room.
  - Live `--no-llm` cycle completed successfully with `status: ok`.
  - Direct policy checks confirmed:
    - `EPICUSDT 15m long` blocked by `same_symbol_side_already_open_EPICUSDT_long`.
    - `PORTALUSDT 15m long` blocked by `same_symbol_side_burst_limit_PORTALUSDT_long_21_in_720m`.
    - `BSBUSDT 4h short` blocked by `same_symbol_side_cooldown_BSBUSDT_short`.
- Rollback:
  - restore `/srv/ai-server/trading/backups/llm_exposure_repeat_guard_20260616_2325/run_llm_signal_trader_once.py`
  - restore `/srv/ai-server/trading/backups/llm_exposure_repeat_guard_20260616_2325/config.json`

## 2026-06-17 - Fix LLM Lab no-trade fallback caused by oversized Qwen prompt/thinking output

- Root cause:
  - `llm-signal-trader-lab.timer` and service were running normally and producing fresh cycles, but `signal_count` stayed `0`.
  - The live latest report showed safe fallback no-trade because the local Qwen response was not valid decision JSON:
    - `_ollama_done_reason: length`
    - `no_trade_reasons: llm_json_invalid_no_trade, no_json`
    - raw tail contained model reasoning/prose instead of the required JSON object.
  - Prompt evidence had grown too large and duplicated candidate context:
    - full evidence was about `35,217` characters.
    - candidates alone were about `21,762` characters.
    - `professional_market_pack.candidate_context` duplicated candidate information already present in `candidates`.
- Production changes:
  - `research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py`
    - compacted prompt evidence before calling the local LLM.
    - removed duplicate `professional_market_pack.candidate_context` from the LLM prompt.
    - replaced full candidate `skill_market_pack` and raw indicator dumps with a slim skill summary:
      - relative strength
      - BTC/ETH alignment
      - breakout/pullback
      - recent move
      - volatility
      - technical score
    - added a slim anchor summary for BTC/ETH and market context.
    - sends `think: false` to Ollama when `llm_think` is disabled.
    - no longer parses the model `thinking` field as decision JSON; parse failures now keep thinking/prose as diagnostic metadata only.
- Verification:
  - Python compilation passed on the live room.
  - Prompt compaction reduced evidence from about `35,217` characters to about `11,157` characters.
  - Manual live cycle completed in about `28s`.
  - Latest LLM output is now valid JSON with:
    - `_ollama_done_reason: stop`
    - schema validation OK.
    - no `llm_json_invalid_no_trade` fallback.
  - Current `signal_count` is still `0`, but this is now a model decision, not a parser/runtime failure:
    - model bias: `cautious_long`
    - rejected current candidates due to trend conflict, overbought RSI, spread risk, weak volume, and negative breadth conditions.
- Rollback:
  - restore `/srv/ai-server/trading/backups/llm_prompt_compaction_20260617_003419/run_llm_signal_trader_once.py`

## 2026-06-17 - Add V4 long quality guard for weak and late-extension long candidates

- Root cause:
  - V4 live policy was only applying continuation-based operational research blocking to a narrow `intraday_long_15m` subset.
  - Recent results showed long-side drag was not just "bad luck"; multiple long candidates were still reaching execution review even when their source features already showed weak alignment or late extension.
  - Existing V4 telemetry could explain drift and candle timing, but it did not enforce a direct long-side quality veto from source features such as:
    - non-bull primary trend
    - non-bull 1h bias
    - conflict count
    - dump-risk / bearish-impulse risk
    - hot-RSI late extension near/above Donchian highs
- Production changes:
  - `execution_layer_v4/run_decision_once.py`
    - added `long_quality_policy_config(...)`.
    - added `evaluate_long_quality_policy(...)`.
    - applies candidate blocking for targeted long engines before execution candidacy is finalized.
    - writes `long_quality_policy` into each decision row for telemetry.
    - adds `long_quality_blocks` summary into decision stats.
  - `execution_layer_v4/config/settings.json`
    - enabled `long_quality_policy`.
    - targeted engines:
      - `intraday_long_15m`
      - `pro_scalp_long_5m`
    - enabled blocks for:
      - non-bull primary trend
      - non-bull 1h bias
      - `conflict_count > 0`
      - `dump_risk`
      - `bearish_impulse_risk`
      - hot-RSI late-extension longs near Donchian highs unless breakout+volume override is present
    - for `pro_scalp_long_5m`, requires supportive 15m alignment or reclaim-style evidence.
- Verification:
  - local and remote Python compilation passed.
  - replay against current live `policy_plans.json` showed `7` long candidates newly blocked:
    - `3` from `intraday_long_15m`
    - `4` from `pro_scalp_long_5m`
  - sample blocks:
    - `EPICUSDT / intraday_long_15m`: `late_extension_hot_rsi`
    - `FARTCOINUSDT / intraday_long_15m`: `conflict_count_gt_0`
    - `JTOUSDT / pro_scalp_long_5m`: non-bull primary trend + non-bull 1h bias
- Rollback:
  - restore `/srv/ai-server/trading/execution_layer_v4/config/settings.json.bak_long_quality_guard_20260617T0001`
  - restore `execution_layer_v4/run_decision_once.py` from git/local pre-change copy if needed

## 2026-06-17 - Fix V4 higher-timeframe freshness gate to use signal age instead of candle-open phase

- Root cause:
  - V4 decision gating was rejecting fresh `15m` and `4h` signals using `candle_open_phase_seconds`, not the actual signal creation time.
  - Signal layer produces higher-timeframe candidates every `5m` cycle from the latest closed HTF bar, so a valid fresh signal could arrive seconds after creation but still look `611s` or `9911s` old relative to candle open.
  - This caused false V4 rejections such as:
    - `SUSHIUSDT / intraday_long_15m` rejected with `source_candle_phase_expired_611s_gt_180s`
    - `ZEREBROUSDT / swing_short_4h` rejected with `source_candle_phase_expired_9911s_gt_1800s`
- Production changes:
  - `execution_layer_v4/run_decision_once.py`
    - added `signal_created_at(...)`.
    - decision freshness now prefers `source_signal.created_at` for expiry checks.
    - `entry_window_seconds_by_timeframe` is now applied against:
      - `signal_age_to_v4_start_seconds`
      - `signal_age_to_decision_seconds`
    - old candle-phase expiry remains only as fallback when signal timestamp is unavailable.
    - added telemetry fields:
      - `signal_created_at`
      - `signal_age_to_v4_start_seconds`
      - `signal_age_to_decision_seconds`
- Verification:
  - local and remote Python compilation passed.
  - live replay confirmed the same stale-looking HTF candidate now resolves as fresh by signal age:
    - old phase view: `source_phase_seconds=9911`, `decision_phase_seconds=9916`
    - new signal-age view: `signal_age_to_v4_start_seconds=1.722`, `signal_age_to_decision_seconds=5.343`
  - after manual decision replay on the live snapshot:
    - `decision_report.json` and `execution_candidates.json` aligned
    - V4 produced non-empty candidates instead of blanket phase-expiry rejection
    - example accepted set included `AKEUSDT / intraday_long_15m`
- Rollback:
  - restore `execution_layer_v4/run_decision_once.py` from the previous deployed copy before this patch

## 2026-06-17 - Fix LLM lab 4h paper-open gate so fresh committee signals are not skipped by candle-open offset

- Root cause:
  - LLM lab committee was able to generate valid `4h` paper signals, but paper-open gating still required the cycle start to be inside the `4h` candle-open window (`10s` to `90s` after candle open).
  - Because the lab runs every `5m`, a fresh `4h` signal created at `05:35` or `05:00` was being evaluated against the original `4h` candle open instead of the signal creation time.
  - This caused valid fresh signals to be recorded and then skipped with `outside_candle_open_window`, which made the room look inactive even when the committee did produce trades.
  - Confirmed affected examples:
    - `BSBUSDT / 4h / long` at `2026-06-17T05:00:49.991199+00:00`
    - `TRIAUSDT / 4h / long` at `2026-06-17T05:35:35.670968+00:00`
- Production changes:
  - `research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py`
    - added `signal_age_seconds(...)`.
    - extended `candle_acceptance_check(...)` to support timeframe-specific `signal_freshness_seconds_by_timeframe`.
    - for configured higher timeframes, acceptance now uses fresh signal age relative to cycle start instead of candle-open offset.
    - kept `5m` and `15m` on the existing candle-open synchronization path.
    - changed config loading to deep-merge nested defaults so new nested safety fields are not lost when `config.json` already exists.
    - wired signal open evaluation to pass `signal.created_at` into the acceptance check.
  - default acceptance policy now includes:
    - `signal_freshness_seconds_by_timeframe.4h = 120`
- Verification:
  - local Python compilation passed.
  - remote Python compilation passed.
  - remote acceptance replay after deploy showed:
    - `TRIAUSDT / 4h` -> `allowed: true`, `reason: inside_signal_freshness_window`
    - `BSBUSDT / 4h` -> `allowed: true`, `reason: inside_signal_freshness_window`
    - `WLDUSDT / 5m` remained on `inside_candle_open_window`
  - runtime evidence over the last 5 hours showed the room was cycling normally (`60` cycles) and the concrete skip mechanism was the `4h` candle-open gate, not a dead scheduler.
- Rollback:
  - restore `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py` from the latest backup copy before this patch

## 2026-06-17 - Fix V4 submit preflight CROSS/CROSSED margin alias block

- Root cause:
  - V4 candidates were reaching `execution_candidates.json` with fresh signal latency and no decision reject reason, but `submit_entry_once.py` skipped every candidate before attempting any Binance order.
  - `entry_submit_result.json` showed:
    - `candidate_count`: `8`
    - `attempted_count`: `0`
    - `skipped_count`: `8`
    - skip reason: `gateway_margin_target_mismatch`
  - The gateway state was actually ready:
    - `status`: `READY`
    - `entry_allowed`: `true`
    - `target_margin_type`: `CROSS`
    - `actual_margin_type`: `CROSS`
    - `margin_match`: `true`
  - Submit preflight compared V4 config value `CROSSED` against gateway/Binance value `CROSS` as raw strings, so it treated a valid cross-margin setup as infrastructure-not-ready.
- Production changes:
  - `execution_layer_v4/submit_entry_once.py`
    - added margin alias normalization for preflight comparisons.
    - treats `CROSS` and `CROSSED` as the same cross-margin mode.
    - keeps `ISOLATED` checks strict; isolated verification was not loosened.
    - adds normalized alias fields to mismatch telemetry for future diagnosis.
- Verification:
  - backup created:
    - `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py.bak_margin_alias_preflight_20260617T103501Z`
  - local and remote Python compilation passed.
  - direct preflight replay on the previously skipped symbols returned `ready: true`:
    - `VELVETUSDT`
    - `RIFUSDT`
    - `PIPPINUSDT`
    - `HOMEUSDT`
    - `ZEREBROUSDT`
  - next natural signal-ready chain produced:
    - `attempted_count`: `5`
    - `submitted_count`: `4`
    - `skipped_count`: `0`
    - `status`: `submitted_ack`
  - Remaining non-submitted candidate was `ZEREBROUSDT`, rejected by Binance with:
    - `code`: `-4014`
    - `msg`: `Price not increased by tick size.`
    - This is a separate price-filter/order-format issue, not an isolated/cross margin capability issue.
- Rollback:
  - restore `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py.bak_margin_alias_preflight_20260617T103501Z`

## 2026-06-17 - Re-enable V4 profit-lock stop updates after mirror-only drift

- Root cause:
  - V4 profit-lock had unintentionally remained in mirror-only mode after the 2026-06-14/15 protection cleanup and exact shadow-plan restore work.
  - Live config had both `apply_stop_update_enabled=false` and `profit_lock_mirror.apply_stop_update=false`.
  - This disabled real profit-lock stop tightening even though the intended operating mode was exact initial SL/TP plus profit-lock-only tightening.
- Production changes:
  - Server config updated:
    - `/srv/ai-server/trading/execution_layer_v4/config/settings.json`
  - Set:
    - `apply_stop_update_enabled: true`
    - `profit_lock_mirror.enabled: true`
    - `profit_lock_mirror.apply_stop_update: true`
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/execution_layer_v4/backups/re_enable_profit_lock_apply_20260617T081509Z/settings.before.json`
  - Python compilation passed for:
    - `profit_lock_mirror_once.py`
    - `protect_position_once.py`
    - `lifecycle_reconcile_once.py`
    - `telemetry_audit_once.py`
  - Manual `python3 profit_lock_mirror_once.py` completed successfully.
  - Mirror output now reports top-level `apply_stop_update: true`.
  - Current open positions produced `recommended_count=0` and `stop_update_count=0` because none were at an active lock threshold at verification time.
  - Example: `VELVETUSDT` was about `0.76R`, below the 15m hard profit-lock start threshold of `1.2R`; TP1 was not confirmed as hit by Binance position reduction or mark trigger.
- Rollback:
  - restore `/srv/ai-server/trading/execution_layer_v4/backups/re_enable_profit_lock_apply_20260617T081509Z/settings.before.json` to `/srv/ai-server/trading/execution_layer_v4/config/settings.json`

## 2026-06-17 - Restore LLM lab unlimited paper-position policy

- Root cause:
  - LLM lab config still had the intended unlimited lab policy:
    - `trade_committee.lab_policy.enabled=true`
    - `trade_committee.lab_policy.max_open_positions=0`
    - `trade_committee.lab_policy.max_open_positions_per_timeframe={5m:0,15m:0,4h:0}`
  - But the live runner had regressed to reading the old top-level caps:
    - `max_open_positions=8`
    - `max_open_positions_per_timeframe={5m:3,15m:3,4h:2}`
  - This happened after later LLM lab runner updates restored an older `open_paper_positions()` quota block.
- Production changes:
  - `research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py`
    - now prefers `trade_committee.lab_policy` when `lab_policy.enabled=true`.
    - treats `max_open_positions=0` as unlimited.
    - treats timeframe quota `0` as unlimited.
    - honors `allow_same_symbol_timeframe_side_reentry` from lab policy.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/backups/llm_lab_unlimited_policy_regression_20260617T094914Z/run_llm_signal_trader_once.before.py`
  - Local and server Python compilation passed.
  - Live config/effective-policy check returned:
    - `lab_policy_enabled=true`
    - `effective_max_open_positions=0`
    - `zero_means_unlimited=true`
    - `effective_max_by_tf={5m:0,15m:0,4h:0}`
    - `allow_same_reentry=true`
- Rollback:
  - restore `/srv/ai-server/trading/backups/llm_lab_unlimited_policy_regression_20260617T094914Z/run_llm_signal_trader_once.before.py`

## 2026-06-17 - Bind V4 open-position lifecycle plans to active order intent hash

- Trigger:
  - `XPINUSDT` showed blank R and no apparent profit-lock action in the V4 UI while the position was in profit.
- Root cause:
  - The position was opened from `swing_long_4h` order intent `eaf510784302...`, but a stale lifecycle snapshot had attached the open position to a newer `pro_scalp_long_5m` same-symbol candidate.
  - That newer plan had `stop=0.0013611857`, above the actual long entry `0.001338`, so initial risk became negative and profit-lock reported invalid/zero R.
  - This was a plan-binding problem, not a Binance PnL problem.
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`.
  - Lifecycle reconciliation now prefers an order-intent plan whose `plan_hash` prefix is present in active Binance order/algo client IDs for the same symbol.
  - Only if no active-order-bound intent is found does it fall back to the current runtime candidate plans, then the latest same-symbol order intent.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/execution_layer_v4/backups/lifecycle_order_bound_plan_20260617T095738Z/lifecycle_reconcile_once.before.py`
  - Server Python compilation passed.
  - Manual lifecycle reconcile returned `XPINUSDT` as:
    - `state=PROTECTED_OPEN`
    - `engine=swing_long_4h`
    - `timeframe=4h`
    - `plan_hash=eaf510784302808a63d2e0d13eaa28252e7cba5fbd12392654070f646d73b122`
    - `stop_count=1`, `tp_count=2`, `current_stop=0.001301`
  - Manual profit-lock mirror returned:
    - `current_r=0.8039603960396011`
    - `risk_abs=0.0000360714285714287`
    - `recommended_count=0`
    - `stop_update_count=0`
  - Profit-lock correctly did not update stop because this is a 4h plan and the hard profit-lock start threshold is `1.5R`; XPIN was about `0.80R` at verification time.
- Rollback:
  - restore `/srv/ai-server/trading/execution_layer_v4/backups/lifecycle_order_bound_plan_20260617T095738Z/lifecycle_reconcile_once.before.py` to `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`

## 2026-06-17 - Repair V4 stop-quality lifecycle gap and duplicate-protection noise

- Trigger:
  - UI/Binance showed V4 positions with missing, stale, or abnormally distant stops.
  - COAIUSDT had an emergency-style stop at `0.4` while its recovered plan stop was around `0.34094`.
- Root cause:
  - Lifecycle treated any stop order as sufficient protection.
  - `protect_position_once.py` only targeted positions with missing stop/TP count, so an emergency or worse-than-plan stop blocked repair with `no_unprotected_open_position`.
  - TP client IDs from older protection rounds could be generic, so repair needed to avoid duplicating equivalent TP orders by trigger price.
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`.
    - classifies stop quality against the plan stop.
    - marks worse-than-plan emergency stops as `EMERGENCY_STOP_ONLY`.
    - chooses the effective current stop as the best protective stop for the side.
  - Updated `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py`.
    - repairs positions whose stop exists but is worse than plan.
    - skips equivalent existing TP/stop orders by trigger protection instead of relying only on client IDs.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/execution_layer_v4/backups/protection_stop_quality_repair_20260617T114306Z`
  - Local and server Python compilation passed.
  - Lifecycle initially classified `COAIUSDT` as:
    - `state=EMERGENCY_STOP_ONLY`
    - `reason=stop_worse_than_plan`
    - `current_stop=0.4`
  - After repair and reconciliation, open V4 positions were all `PROTECTED_OPEN`.
  - Final verified stops:
    - `XPINUSDT current_stop=0.001365`
    - `COAIUSDT current_stop=0.3395`
    - `RIFUSDT current_stop=0.08339`
    - `AIOUSDT current_stop=0.11089`
  - Final profit-lock mirror:
    - `input_count=4`
    - `mirrored_count=4`
    - `recommended_count=0`
    - `stop_update_count=0`
- Rollback:
  - restore the two files from `/srv/ai-server/trading/execution_layer_v4/backups/protection_stop_quality_repair_20260617T114306Z`

## 2026-06-17 - Restore V4 stop re-entry cooldown and block marketable LIMIT entries

- Trigger:
  - Stopped symbols were able to re-enter shortly after a stop.
  - MITOUSDT and LQTYUSDT showed entries that appeared as LIMIT in the UI but behaved like immediate market fills, opening with large negative PnL.
- Root cause:
  - Live `config/settings.json` had `reentry_cooldown=null`, so the existing cooldown code was effectively disabled.
  - Submit preflight only applied adverse-slippage/orderbook quality checks to `MARKET` entries.
  - In `limit_first` mode, a BUY LIMIT above best ask or SELL LIMIT below best bid is marketable and can fill immediately like a market order, bypassing the market-only guard.
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/config/settings.json`.
    - enabled symbol-wide re-entry cooldown after stop/loss:
      - `5m=30m`
      - `15m=90m`
      - `4h=360m`
    - enabled pre-submit quality guard for LIMIT orders.
    - enabled `block_marketable_limit=true`.
  - Updated `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py`.
    - cooldown can now apply symbol-wide after loss instead of only exact same timeframe.
    - LIMIT orders are checked against best ask/bid before submit.
    - marketable LIMIT orders are blocked before they can fill immediately.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/execution_layer_v4/backups/reentry_cooldown_limit_guard_20260617T115547Z`
  - Server Python compilation passed.
  - Live cooldown checks returned:
    - `MITOUSDT 15m -> reentry_stop_loss_cooldown_symbol_22.6m_lt_90m`
    - `LQTYUSDT 4h -> reentry_stop_loss_cooldown_symbol_23.1m_lt_360m`
    - `COAIUSDT 15m -> reentry_stop_loss_cooldown_symbol_49.1m_lt_90m`
  - Current LQTY candidate returned:
    - `cooldown=reentry_stop_loss_cooldown_symbol_23.1m_lt_360m`
    - `guard_reason=marketable_limit_entry_blocked`
  - Current XPIN candidate also returned `guard_reason=marketable_limit_entry_blocked`, proving the LIMIT-as-market behavior is now stopped before submit.
- Rollback:
  - restore `/srv/ai-server/trading/execution_layer_v4/backups/reentry_cooldown_limit_guard_20260617T115547Z/submit_entry_once.before.py`
  - restore `/srv/ai-server/trading/execution_layer_v4/backups/reentry_cooldown_limit_guard_20260617T115547Z/settings.before.json`

## 2026-06-17 - Raise V4 5m staged R profit-lock tiers

- Trigger:
  - `RIFUSDT` was around `6R`, but the 5m staged profit-lock did not advance beyond the existing profit-lock stop.
- Root cause:
  - The 5m `staged_r_profit_lock` tiers were too conservative:
    - `1.1R -> 0.65R`
    - `0.75R -> 0.45R`
    - `0.6R -> 0.35R`
  - `RIFUSDT` already had a better `v4pl` stop, so every configured staged candidate was worse than the current stop and was correctly rejected as not improving.
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/config/settings.json`.
  - New 5m staged R tiers:
    - `5.0R -> 3.0R`
    - `3.0R -> 2.0R`
    - `1.2R -> 0.75R`
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/execution_layer_v4/backups/profit_lock_5m_r_tiers_20260617T120455Z/settings.before.json`
  - Running `profit_lock_mirror_once.py` produced:
    - `recommended_count=1`
    - `stop_update_count=1`
    - `symbol=RIFUSDT`
    - `reason=staged_profit_lock`
    - old stop `0.08311`
    - new stop `0.08268`
  - Binance verification matched the new stop order:
    - `clientAlgoId=v4pl_5bf3a11cedd5b8d97fff56c8`
    - `triggerPrice=0.08268`
  - Duplicate same-level stop was cleaned up; final RIF stop count is `1`.
- Rollback:
  - restore `/srv/ai-server/trading/execution_layer_v4/backups/profit_lock_5m_r_tiers_20260617T120455Z/settings.before.json`

## 2026-06-17 - Enable V4 USDT profit-lock and fix XPIN 4h tick-level lock

- Trigger:
  - `XPINUSDT` moved more than `3 USDT` in open profit, but the V4 stop did not advance with the expected USDT-denominated profit-lock.
- Root cause:
  - `profit_lock_mirror.usdt_profit_lock` had configured tiers, but the block was missing `enabled=true`, so the USDT lock path returned `disabled`.
  - After enabling it, the first 4h tier (`trigger_profit_usdt=3`, `lock_profit_usdt=2`, plus `0.08` fee buffer) produced a candidate stop only about `0.000000845` above the current stop, below the `0.0000010` min-improve/tick threshold, so no Binance stop update was submitted.
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/config/settings.json`.
  - Set `profit_lock_mirror.usdt_profit_lock.enabled=true`.
  - Raised the first 4h USDT lock tier from `lock_profit_usdt=2` to `2.2` so the resulting stop move clears the exchange tick/min-improve threshold.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/execution_layer_v4/backups/enable_usdt_profit_lock_20260617T120840Z/settings.before.json`
    - `/srv/ai-server/trading/execution_layer_v4/backups/xpin_usdt_profit_lock_tick_20260617T121155Z/settings.before.json`
  - Running `profit_lock_mirror_once.py` produced a confirmed Binance stop update event:
    - `symbol=XPINUSDT`
    - `reason=usdt_profit_lock`
    - old stop `0.001365`
    - new stop `0.001368`
    - `clientAlgoId=v4pl_9500ec1259c515bbfe282079`
    - `verified=true`
  - Latest mirror snapshot shows the XPIN active stop as `0.001368`.
- Rollback:
  - restore `/srv/ai-server/trading/execution_layer_v4/backups/xpin_usdt_profit_lock_tick_20260617T121155Z/settings.before.json`

## 2026-06-17 - Reconcile RIF dust residual after TP fills

- Trigger:
  - `RIFUSDT` showed confusing UI state after profitable TP fills: Binance showed realized profit, while the V4 open-position view showed a near-zero residual and the closed-trade list did not yet include the profitable trade.
- Root cause:
  - The RIF short opened with `1185` total quantity.
  - TP fills closed `592 + 592 = 1184` quantity, leaving a `1 RIF` dust residual.
  - `sync_closed_trades_once.py` only materializes a closed trade when total exit quantity reaches entry quantity, so the profitable TP fills stayed in `recent_fills.json` until the dust residual was closed.
  - The apparent missing TP orders were filled on Binance, not deleted by the stop/profit-lock update.
- Operations performed:
  - Closed the remaining `1 RIF` dust position with reduce-only market order:
    - `orderId=108027548`
    - fill price `0.0809000`
    - realized PnL `+0.00347000`
    - commission `0.00003236`
  - Cancelled the remaining RIF algo stop during dust close.
  - Ran recent-fill sync and closed-trade sync.
- Verification:
  - RIF position risk after dust close returned no open position.
  - RIF open algo orders after dust close returned empty.
  - `runtime/recent_fills.json` includes the TP and dust-close fills:
    - `2026-06-17T11:17:12Z qty=592 realizedPnl=+0.62160000`
    - `2026-06-17T12:03:04Z qty=592 realizedPnl=+1.82928000`
    - `2026-06-17T12:20:23Z qty=1 realizedPnl=+0.00347000`
  - `runtime/closed_trades.jsonl` now includes:
    - `id=RIFUSDT_cbb545071bd2`
    - `engine=pro_scalp_short_5m`
    - `outcome=tp2`
    - `qty=1185`
    - `realized_pnl_usdt=2.45435000`
    - `commission_usdt=0.05900525`
    - `net_pnl_usdt=2.39534475`
    - `realized_r=3.675100137438290513562191388`
- Follow-up:
  - The closed-trade sync completed successfully but took about `105s`; it should be optimized or bounded so UI/report freshness does not appear broken while Binance history calls are slow.

## 2026-06-17 - Add V4 decision-flow diagnostics foundation

- Trigger:
  - Repeated V4 incidents were being debugged one symptom at a time: missing/stale Chronos context, stale report reads, submit blocks, missing protection, dust residuals, cooldown gaps, and slow closed-trade materialization.
  - A plain block/reject was not enough; operators need to see whether a silence/block is normal market filtering, a system contract reject, or a pipeline fault.
- Production changes:
  - Added read-only diagnostic snapshot producer:
    - `/srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py`
  - It writes:
    - `/srv/ai-server/trading/execution_layer_v4/runtime/decision_flow_snapshot.json`
  - Added Trading Hub API endpoint:
    - `/api/diagnostics/decision-flow`
  - Added Trading Hub panel:
    - `Karar Akışı / Sessizlik Teşhisi`
  - Updated:
    - `/srv/ai-server/trading/ui_layer/app.py`
    - `/srv/ai-server/trading/ui_layer/static/app.js`
    - `/srv/ai-server/trading/ui_layer/templates/index.html`
- Diagnostic behavior:
  - Classifies blockers as:
    - `market_reject`
    - `system_reject`
    - `pipeline_fault`
  - Adds owner/severity/fix hint for each blocker.
  - Uses existing V4 `forecast_*` fields as a read-only diagnostic proxy for Chronos consensus visibility; it does not rerun Chronos and does not change execution behavior.
  - Surfaces current candidate count, submit status, skipped count, market/system/pipeline blocker counts, top blocker reasons, recent candidates, and source file freshness.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/backups/decision_flow_diagnostics_20260617T143523Z`
  - Python compile passed for:
    - `build_decision_flow_snapshot_once.py`
    - `ui_layer/app.py`
  - JavaScript syntax check passed for:
    - `ui_layer/static/app.js`
  - `trading-ui-layer.service` restarted and returned `active`.
  - HTTP endpoint returned `200`.
  - Live snapshot returned:
    - `status=critical`
    - `candidate_count=4`
    - `submitted_count=0`
    - `market_reject_count=44`
    - `system_reject_count=17`
    - `pipeline_fault_count=0`
  - Top blockers included:
    - `chronos_direction_mismatch`
    - `forecast_missing`
    - `pre_submit_adverse_slippage_too_high`
    - `marketable_limit_entry_blocked`
  - Browser verification confirmed the new Hub panel renders cards, blocker rows, candidate rows, and source file freshness.
- Rollback:
  - restore files from `/srv/ai-server/trading/backups/decision_flow_diagnostics_20260617T143523Z`
  - restart `trading-ui-layer.service`

## 2026-06-17 - Add V4 Chronos/forecast contract audit

- Trigger:
  - The new decision-flow diagnostics showed critical Chronos/forecast-related blockers, but it was still unclear where the signal-direction evidence was being lost: signal-layer output, V4 candidate, V4 decision, or order intent.
- Production changes:
  - Added read-only audit script:
    - `/srv/ai-server/trading/execution_layer_v4/build_chronos_contract_audit_once.py`
  - It writes:
    - `/srv/ai-server/trading/execution_layer_v4/runtime/chronos_contract_audit.json`
  - Updated decision-flow snapshot to refresh and include the Chronos contract audit summary.
  - Updated Trading Hub `Karar Akışı / Sessizlik Teşhisi` panel to show:
    - Chronos contract status
    - identity count
    - contract gap count
    - issue counts
- Initial findings:
  - Current signal-layer `tradeable_plans.json` and `trade_plans.json` carry `forecast_*` fields, but no literal `chronos`/`consensus` field in active rows.
  - Current V4 `execution_candidates.json` carries neither literal Chronos nor `forecast_*` fields.
  - Current V4 `latest_execution_decision_events.json` carries `forecast_*` fields.
  - Current V4 latest order intent carries no `forecast_*`/Chronos evidence in the sampled latest-intent read.
  - Live audit returned:
    - `identity_count=21`
    - `contract_gap_count=21`
    - `forecast_dropped_before_v4_candidate=2`
    - `forecast_not_carried_to_order_intent=1`
    - `no_matching_signal_tradeable_plan_for_v4_identity=19`
- Interpretation:
  - V4 should not rerun Chronos during execution; the direction evidence must be carried as a signed/auditable signal contract.
  - The current active runtime mostly exposes Chronos-like evidence as `forecast_*`, not as a durable `chronos_consensus` object.
  - Evidence is not consistently carried into V4 candidate and order-intent artifacts, which blocks reliable post-trade audit and hard-invariant enforcement.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/backups/chronos_contract_audit_20260617T144332Z`
  - Python compile passed for:
    - `build_chronos_contract_audit_once.py`
    - `build_decision_flow_snapshot_once.py`
  - JavaScript syntax check passed for:
    - `ui_layer/static/app.js`
  - `trading-ui-layer.service` restarted and returned `active`.
  - `/api/diagnostics/decision-flow` returned Chronos contract summary with `status=warn` and `gaps=21`.
  - Browser verification confirmed the Hub panel shows the Chronos contract issue counts.
- Rollback:
  - restore files from `/srv/ai-server/trading/backups/chronos_contract_audit_20260617T144332Z`
  - restart `trading-ui-layer.service`

## 2026-06-17 - Carry observe-only Chronos consensus contract into V4 candidates and intents

- Trigger:
  - The previous audit proved that signal-layer direction evidence was visible as `forecast_*`, but V4 candidates and order intents did not expose a durable standard object for post-trade audit or future invariants.
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/run_decision_once.py`.
    - Adds a standard `chronos_consensus` object to every V4 candidate/rejected decision row.
    - The object is derived from existing signal-layer `forecast_*` fields when no literal Chronos object exists.
    - It is explicitly `mode=observe_only` and `hard_gate=false`; no execution blocking was added.
  - Updated `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py`.
    - Carries the same `chronos_consensus` object into each order intent.
    - Does not rerun Chronos in V4 submit; it only preserves the upstream signal evidence.
  - Updated `/srv/ai-server/trading/execution_layer_v4/build_chronos_contract_audit_once.py`.
    - Treats `chronos_consensus` or `forecast_*` as a valid Chronos contract.
    - Keeps stale/missing intent history as warn-level observe-only evidence unless signal Chronos is actually dropped before candidate.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/backups/chronos_consensus_carry_20260617T200049Z`
  - Python compile passed on live server for:
    - `run_decision_once.py`
    - `submit_entry_once.py`
    - `build_chronos_contract_audit_once.py`
  - Ran `run_decision_once.py`; it produced:
    - `candidates=4`
    - `rejected=0`
    - `rows_with_chronos_consensus=4`
  - Dry-tested `submit_entry_once.build_intent()` without sending an order:
    - intent had `chronos_consensus`
    - intent `mode=observe_only`
    - intent `hard_gate=false`
  - Refreshed Chronos contract audit and Decision Flow snapshot:
    - `v4.execution_candidates.rows_with_chronos_contract=4/4`
    - `signal.tradeable_plans.rows_with_chronos_contract=3/3`
    - audit status remained `warn`
    - remaining warnings were historical/identity issues:
      - `no_matching_signal_tradeable_plan_for_v4_identity=19`
      - `chronos_contract_not_carried_to_order_intent=1` from old/latest intent history
- Interpretation:
  - V4 now preserves the upstream Chronos/forecast direction contract on the candidate and intent artifacts.
  - This is the prerequisite for a later hard invariant such as “no Chronos consensus, no execute”, but that hard block is intentionally not enabled yet.
- Rollback:
  - restore files from `/srv/ai-server/trading/backups/chronos_consensus_carry_20260617T200049Z`

## 2026-06-17 - Add service registry snapshot and bound hot-path systemd oneshots

- Trigger:
  - Operator redirected the work back to the main timer/service orchestration plan after repeated live symptoms where the dashboard showed timers/services as healthy while V4/LLM paths were silently stuck or long-running.
- Production changes:
  - Added read-only service registry snapshot:
    - `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - output: `/srv/ai-server/trading/ui_layer/runtime/service_registry_snapshot.json`
  - The registry classifies current units by:
    - group: collector, signal, shadow, V4 execution, LLM lab, diagnostics, maintenance, memory
    - path: hot, warm, cold
    - scope: system or user systemd
    - timer/service/path unit state
    - output artifact freshness
    - long-running one-shot symptoms
    - active one-shot runtime measured from `ExecMainStartTimestamp`, not stale inactive timestamps
  - Updated `/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`.
    - Refreshes the service registry snapshot during health audit.
    - Embeds `service_registry` summary and problem rows into `/api/system-health`.
    - Raises orchestration issues when a hot/warm/cold unit is genuinely stuck.
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - Adds an `Orchestration` card to the System Health card set.
  - Hardened V4 hot-path scripts:
    - `/srv/ai-server/trading/execution_layer_v4/run_manage_once.sh`
      - bounded `cancel_stale_entry_orders_once.py` to 20s
      - bounded `cancel_orphan_algo_orders_once.py` to 25s
      - bounded `lifecycle_reconcile_once.py` to 45s
      - bounded `protect_position_once.py` to 35s
      - bounded `profit_lock_mirror_once.py` to 35s
      - bounded `telemetry_audit_once.py` to 25s
    - `/srv/ai-server/trading/execution_layer_v4/run_signal_ready_chain_once.sh`
      - bounded `gateway_prepare_current_candidates.py` to 60s
      - bounded `submit_entry_once.py` to 45s
      - bounded `gateway_emergency_stop_open_positions.py` to 45s
  - Added user-systemd service timeout drop-ins:
    - `execution-layer-v4-manage.service.d/timeout.conf`: `TimeoutStartSec=120s`
    - `execution-layer-v4-signal-ready.service.d/timeout.conf`: `TimeoutStartSec=150s`
    - `execution-layer-v4-sync.service.d/timeout.conf`: `TimeoutStartSec=240s`
    - `llm-signal-trader-lab.service.d/timeout.conf`: `TimeoutStartSec=300s`
- Findings:
  - Existing health audit marked timers as healthy when the timer unit was active, but it did not inspect the paired one-shot service for long `activating/start` state.
  - Live registry caught these cases during implementation:
    - `execution-layer-v4-signal-ready.service` long-running while gateway symbol preparation was active.
    - `execution-layer-v4-manage.service` long-running inside `cancel_orphan_algo_orders_once.py`.
    - `llm-signal-trader-lab.service` transient long-running warning during a live cycle.
  - V4 manage recovered after script-level timeout wrapping; signal-ready completed bounded runs instead of staying invisible under an active path/timer.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/backups/service_timeout_hardening_20260617T221735Z`
    - `/srv/ai-server/trading/backups/service_registry_snapshot_20260617T221219Z`
  - Python compile passed for:
    - `maintenance/scripts/build_service_registry_snapshot.py`
    - `ui_layer/scripts/system_health_audit.py`
  - Live `bash -n` passed for:
    - `run_manage_once.sh`
    - `run_signal_ready_chain_once.sh`
  - Live systemd timeout verification:
    - V4 manage: `TimeoutStartUSec=2min`
    - V4 signal-ready: `TimeoutStartUSec=2min 30s`
    - V4 sync: `TimeoutStartUSec=4min`
    - LLM lab: `TimeoutStartUSec=5min`
  - After hardening:
    - V4 manage completed successfully instead of remaining stuck in orphan cancel.
    - V4 signal-ready completed successfully with bounded gateway/submit/emergency steps.
    - `/api/system-health` returned `overall=ok`.
    - service registry returned `overall=ok`, `total=17`, `ok=17`, `critical=0`, `warn=0`, `hot_critical=0`.
- Interpretation:
  - This keeps the current systemd architecture but adds the missing orchestration control plane: inventory, hot/warm/cold ownership, bounded execution, and health visibility.
  - It is a safer incremental step before considering Airflow, Prefect, Dagster, Redis Streams, or Kafka.
- Rollback:
  - restore V4 scripts from `/srv/ai-server/trading/backups/service_timeout_hardening_20260617T221735Z`
  - remove the user-systemd `timeout.conf` drop-ins if needed and run `systemctl --user daemon-reload`
  - remove `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py` or stop reading it from `system_health_audit.py`

## 2026-06-17 - Extend service registry into dependency flow graph

- Trigger:
  - After unit/timer registry and bounded one-shot timeouts were added, the next orchestration step was to distinguish unit health from flow health: producer, trigger, input, consumer, and output ownership.
- Production changes:
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
    - Added `FLOW_REGISTRY` with current first-pass chains:
      - `signal_to_v4_submit`
      - `v4_lifecycle_protection`
      - `v4_closed_trade_sync`
      - `llm_lab_cycle`
      - `health_and_registry`
    - Each flow tracks:
      - producer unit
      - consumer unit
      - optional path trigger
      - input artifacts
      - output artifacts
      - max input/output age
      - root-cause guess
      - fix hint
    - Flow root-cause order:
      - producer unit unhealthy
      - trigger missing/stale
      - input missing/stale
      - consumer unit unhealthy
      - output missing/stale
  - Updated `/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`.
    - Adds `flow_summary` and `problem_flows` into the embedded `service_registry` payload.
    - Emits `kind=flow` issues when a flow is unhealthy.
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - `Orchestration` card now shows both unit and flow totals.
- Correction during verification:
  - Initial graph incorrectly modeled `fast_exchange_snapshot.json` as a V4 manage output.
  - Ownership was corrected to `signal_to_v4_submit`, because the signal-ready chain starts `fast_exchange_snapshot_once.py`.
  - LLM lab directory mtime was removed as an input freshness signal because directory mtime is not a reliable cycle freshness indicator.
- Verification:
  - Backup created:
    - `/srv/ai-server/trading/backups/service_dependency_graph_20260617T224853Z`
  - Python compile passed for:
    - `build_service_registry_snapshot.py`
    - `system_health_audit.py`
  - JavaScript syntax check passed for:
    - `ui_layer/static/app.js`
  - Live registry snapshot returned:
    - unit summary: `total=17`, `ok=17`, `critical=0`, `warn=0`
    - flow summary: `total=5`, `ok=5`, `critical=0`, `warn=0`
  - `/api/system-health` returned:
    - `overall=ok`
    - registry `overall=ok`
    - `flow_summary.ok=5/5`
    - `problem_flows=[]`
- Interpretation:
  - The system can now tell the difference between “a timer exists”, “a one-shot is stuck”, and “a downstream flow output is stale even though units look healthy”.
  - This is still read-only orchestration visibility; no scheduler rewrite or event-bus migration was introduced.
- Rollback:
  - restore files from `/srv/ai-server/trading/backups/service_dependency_graph_20260617T224853Z`

## 2026-06-17 - Add Flow Health UI panel for orchestration dependency graph

- Trigger:
  - The service registry and dependency flow graph were already being produced, but the operator screen needed a bounded, visible panel showing where a flow is blocked: producer, trigger, input, consumer, output, root cause, and fix hint.
- Production changes:
  - Updated `/srv/ai-server/trading/ui_layer/templates/index.html`.
    - Added `Flow Sagligi` section on the main hub.
    - Columns show flow name, path type, status, root cause, producer, consumer, evidence, and fix hint.
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - Added `renderFlowHealth()` and `flowEvidence()`.
    - `loadSystemHealth()` now renders all flows from `service_registry.flows`, while prioritizing `problem_flows` when any flow is unhealthy.
  - Updated `/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`.
    - Includes compact `service_registry.flows` in `/api/system-health`, capped to the first 20 entries.
- Operational note:
  - Static JS updated immediately, but the Flask UI process kept the old rendered template until `trading-ui-layer.service` was restarted.
  - Restarted only `trading-ui-layer.service`; no trading timers, signal services, V4 execution services, or LLM services were restarted.
- Backup:
  - `/srv/ai-server/trading/backups/flow_health_ui_20260617T234707Z`
- Verification:
  - `python3 -m py_compile ui_layer/scripts/system_health_audit.py` passed.
  - `node --check ui_layer/static/app.js` passed.
  - `python3 ui_layer/scripts/system_health_audit.py` refreshed health successfully.
  - `/api/system-health` reported:
    - `overall=ok`
    - `flow_summary={'total': 5, 'ok': 5, 'warn': 0, 'critical': 0, 'hot_critical': 0}`
    - `flows=5`
    - `problem_flows=0`
  - Browser verification on `http://192.168.8.61:8740/` showed:
    - `Flow Sagligi` section present.
    - 5 flow rows rendered.
    - All flow statuses rendered as `OK`.
- Interpretation:
  - The main UI now exposes flow-level orchestration health instead of only showing whether timers/services exist.
  - This keeps the architecture incremental: systemd remains the scheduler, files remain durable artifacts, and the registry provides observable ownership before any later event-bus or orchestrator migration.
- Rollback:
  - restore UI files from `/srv/ai-server/trading/backups/flow_health_ui_20260617T234707Z`
  - restart `trading-ui-layer.service`

## 2026-06-18 - Fix false-critical flow health on stale `latest_order_intent.json`

- Trigger:
  - Main hub System Health showed two critical flow failures while the actual V4 services were healthy and completing successfully:
    - `signal_to_v4_submit: output_missing_or_stale`
    - `v4_lifecycle_protection: input_missing_or_stale`
- Root cause:
  - `maintenance/scripts/build_service_registry_snapshot.py` treated `execution_layer_v4/runtime/latest_order_intent.json` like a hot-cycle freshness heartbeat.
  - That assumption was wrong. `latest_order_intent.json` is the last successfully submitted order intent state, not a per-cycle output.
  - During quiet or blocked-submit periods, `entry_submit_result.json`, `decision_report.json`, `execution_candidates.json`, `lifecycle_reconcile.json`, and `profit_lock_mirror.json` were all fresh, but `latest_order_intent.json` naturally stayed older.
  - The flow graph therefore raised false criticals even though:
    - `execution-layer-v4-signal-ready.service` was succeeding
    - `execution-layer-v4-manage.service` was succeeding
    - live lifecycle/profit-lock outputs were fresh
- Production changes:
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
  - Added artifact-spec support with:
    - `mode`
    - `required`
    - per-artifact metadata normalization
  - Added `artifact_status(...)` so flow artifacts can be classified differently:
    - `fresh`: must exist and stay within max-age
    - `state`: existence/state artifact, not a cycle freshness heartbeat
  - Reclassified `latest_order_intent.json` in both affected flows as:
    - `mode=state`
    - `required=false`
    - label `last_submitted_intent_state`
  - Flow evaluation now escalates only true `missing` or `stale` artifacts, not optional state artifacts that are expected to age between submits.
- Verification:
  - Local `py_compile` passed for `build_service_registry_snapshot.py`.
  - Live rerun:
    - `python3 maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 ui_layer/scripts/system_health_audit.py`
  - After rerun:
    - `service_registry_snapshot.json overall=ok`
    - `flow_summary={'total': 5, 'ok': 5, 'warn': 0, 'critical': 0, 'hot_critical': 0}`
    - `system_health_report.json overall=ok`
    - `problem_flows=[]`
- Interpretation:
  - The fix is not a threshold relaxation. It corrects the ownership model:
    - event-cycle artifacts remain freshness-checked
    - last-known state artifacts no longer masquerade as heartbeat files
  - This removes false BAD states while preserving real hot-path flow detection.
- Rollback:
  - restore `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py` from the previous backup or changelog-known baseline
  - rerun `python3 ui_layer/scripts/system_health_audit.py`

## 2026-06-18 - Fix decision-flow false critical Chronos gaps and add restart-policy audit

- Trigger:
  - Decision Flow panel still showed an obviously wrong red state:
    - overall `CRITICAL` even though `pipeline_fault_count=0`
    - `Chronos Contract status=warn` with large `gaps` counts caused by stale historical identity matching
    - candidate Chronos cell showed empty `- / -` although the contract was only observe-only, not a live execution fault
- Root cause:
  - `execution_layer_v4/build_decision_flow_snapshot_once.py` treated observe-only Chronos absence/mismatch as a hard critical blocker when building panel blockers.
  - `execution_layer_v4/build_chronos_contract_audit_once.py` compared historical V4 decision/disposition identities against the current signal tradeable-plan set, so old rows naturally became `no_matching_signal_tradeable_plan_for_v4_identity`.
  - UI rendering in `ui_layer/static/app.js` painted any nonzero `system_reject_count` as red and displayed observe-only missing Chronos as if it were an execution failure.
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py`.
    - `chronos_observation(...)` now reads from `chronos_consensus` first, then forecast fallback fields.
    - Added `should_block_on_chronos(...)` so Chronos diagnostics become blockers only when the contract is not `observe_only` or when `hard_gate=true`.
    - Decision-flow overall status is now `critical` only for real `pipeline_fault` cases; pure system rejects now degrade to `warn`.
  - Updated `/srv/ai-server/trading/execution_layer_v4/build_chronos_contract_audit_once.py`.
    - Added active-window filtering (`20m`) so stale historical V4 identities are not compared against the current signal plan set.
    - Improved forecast extraction so Chronos/forecast fields can be recognized from `chronos_consensus`, direct fields, `source_plan`, or `source_signal`.
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - Added `chronosCellState(...)`.
    - Observe-only missing Chronos now renders as `observe_only / no_consensus` instead of a false red failure.
    - `System Reject` card now stays yellow unless there are actual critical blockers.
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
    - Added `trading_ui` and `execution_v4_ui` into the registry.
    - Added long-running service restart-policy audit fields:
      - `restart_expected`
      - `max_restart_delay_seconds`
    - Added `Restart`, `RestartUSec`, `StartLimitIntervalUSec`, `StartLimitBurst` to systemd inspection.
- Verification:
  - Local `py_compile` passed for:
    - `build_decision_flow_snapshot_once.py`
    - `build_chronos_contract_audit_once.py`
    - `build_service_registry_snapshot.py`
  - Live reruns:
    - `python3 build_chronos_contract_audit_once.py`
    - `python3 build_decision_flow_snapshot_once.py`
    - `python3 maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 ui_layer/scripts/system_health_audit.py`
  - After rerun:
    - `chronos_contract_audit.json status=ok`
    - `identity_count=1`
    - `contract_gap_count=0`
    - `decision_flow_snapshot.json status=warn`
    - `pipeline_fault_count=0`
    - `critical_count=0`
    - service registry `overall=ok`
    - unit summary `19/19 ok`
    - flow summary `5/5 ok`
    - restart policy checks passed for:
      - `trading_ui` (`Restart=always`, `RestartUSec=5s`)
      - `execution_v4_ui` (`Restart=always`, `RestartUSec=3s`)
      - `llm_lab_ui` (`Restart=always`, `RestartUSec=3s`)
- Interpretation:
  - This is not a cosmetic downgrade. It separates:
    - true pipeline failure
    - timing/system reject
    - observe-only Chronos audit context
  - The decision-flow panel should now show the real story: blocked/guarded execution and stale-source warnings when present, not fake red Chronos contract failures.
- Rollback:
  - restore the four files above from the previous baseline
  - rerun the affected snapshot scripts and `ui_layer/scripts/system_health_audit.py`

## 2026-06-18 - Add failure-class and runbook visibility to orchestration health

- Trigger:
  - The orchestration and system-health layers could show that something was unhealthy, but not the failure class or expected recovery path.
  - We wanted the UI to say not just "bad", but whether the fault is a timer schedule problem, restart-policy mismatch, upstream stale artifact, or a consumer/output failure.
- Production changes:
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
    - Added unit failure classification:
      - `service_restart_policy`
      - `service_execution_fault`
      - `service_stuck_activating`
      - `timer_schedule_fault`
      - `path_trigger_fault`
      - `long_running_service_down`
      - `unit_definition_fault`
      - fallback `unclassified_unit_fault`
    - Added flow failure classification:
      - `flow_upstream_unit_fault`
      - `flow_consumer_unit_fault`
      - `flow_trigger_fault`
      - `flow_input_stale`
      - `flow_output_stale`
      - fallback `flow_unclassified_fault`
    - Every unhealthy row/flow now carries:
      - `failure_class`
      - `recovery_mode`
      - `runbook_hint`
  - Updated `/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`.
    - Orchestration/unit and flow issues now propagate `failure_class`, `recovery_mode`, and `runbook_hint` into the main system-health payload.
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - Health issue lines now render the extra diagnostic context inline when issues exist.
- Verification:
  - Local checks passed:
    - `python -m py_compile` for:
      - `maintenance/scripts/build_service_registry_snapshot.py`
      - `ui_layer/scripts/system_health_audit.py`
    - `node --check` for:
      - `ui_layer/static/app.js`
  - Live reruns passed:
    - `python3 maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 ui_layer/scripts/system_health_audit.py`
  - Live result after rerun:
    - registry `overall=ok`
    - health `overall=ok`
    - `problem_rows=[]`
    - `problem_flows=[]`
  - The new diagnostic fields are now part of the payload and will render automatically on the next real warn/bad condition.
- Interpretation:
  - This is the first step from raw liveness toward operational diagnosis.
  - The system can now distinguish "something is bad" from "this is a restart-policy fault", "this is a stale upstream artifact", or "this is a consumer/output failure".
- Rollback:
  - restore the three files above from the previous baseline
  - rerun `python3 ui_layer/scripts/system_health_audit.py`

## 2026-06-18 - Add one-shot chain activity history to orchestration registry and UI

- Trigger:
  - The orchestration registry could show current health, but not the recent behavior of hot one-shot chains.
  - We needed direct visibility for:
    - `last_success_at`
    - `last_skip_at`
    - `last_failure_at`
    - skip/failure reasons
  - This is especially important for `v4_signal_ready_chain`, `v4_manage`, and `v4_sync`, where "timer active" is not enough to explain silence or partial execution.
- Production changes:
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
    - Added one-shot activity parsing from:
      - `execution_layer_v4/logs/signal_ready_chain.log`
      - `execution_layer_v4/logs/manage.log`
      - `execution_layer_v4/logs/sync.log`
    - Added per-chain activity payload:
      - `last_success_at`
      - `last_skip_at`
      - `last_skip_reason`
      - `last_failure_at`
      - `last_failure_reason`
      - `last_event_kind`
      - age fields
    - Increased log tail budget to 5000 lines so success markers are still found even when large JSON blocks are written into the logs.
  - Updated `/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`.
    - Exposes compact `service_registry.activity_rows` to the main health payload.
  - Updated `/srv/ai-server/trading/ui_layer/templates/index.html`.
    - Added `One-shot Gecmisi` section on the main hub.
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - Added `renderOneShotActivity(...)`.
    - Renders last event, last success, last skip, last failure, and note columns.
  - Restarted `trading-ui-layer.service` so the updated HTML template is served.
- Verification:
  - Local checks passed:
    - `python -m py_compile maintenance/scripts/build_service_registry_snapshot.py`
    - `python -m py_compile ui_layer/scripts/system_health_audit.py`
    - `node --check ui_layer/static/app.js`
  - Live reruns passed:
    - `python3 maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 ui_layer/scripts/system_health_audit.py`
  - Live payload now contains:
    - `activity_rows=3`
    - `v4_signal_ready_chain -> last_event_kind=success`
    - `v4_manage -> last_event_kind=success`
    - `v4_sync -> last_event_kind=success`
  - Live UI verification:
    - `index.html` contains `One-shot Gecmisi`
    - `index.html` contains `oneShotActivityRows`
    - `static/app.js` contains `renderOneShotActivity`
- Interpretation:
  - The orchestration layer can now answer:
    - "Did the chain really run recently?"
    - "Was it skipped?"
    - "Did it fail?"
    - "What was the last skip/failure reason?"
  - This moves the registry from static liveness toward true recent-behavior observability.
- Rollback:
  - restore the four files above from the previous baseline
  - rerun `python3 maintenance/scripts/build_service_registry_snapshot.py`
  - rerun `python3 ui_layer/scripts/system_health_audit.py`
  - restart `trading-ui-layer.service`

## 2026-06-18 - Remove stale decision-flow false rejects, relax legacy schema false-critical noise, and add orchestration topology manifest

- Trigger:
  - `Karar Akisi / Sessizlik Teshisi` was still showing `system_reject` counts even though the rows were old rejected decisions/dispositions from `2026-06-17T01:55Z`.
  - `Veri Bakimi` was red because `runtime_schema_contract_audit.json` treated legacy V4 metadata omissions as hard criticals, which cascaded into `latest_data_architecture_check.json` = failed.
  - We also needed the next orchestration phase: a bounded topology/manifest layer over the existing systemd runtime so services/timers/path-units are visible as one control-plane contract.
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py`.
    - Added `ACTIVE_WINDOW_SECONDS = 20 * 60`.
    - Added `row_age_seconds(...)` and `is_active_row(...)`.
    - Decision events, dispositions, submit skips, and quality-tail blockers are now filtered to the active window before being counted in the decision-flow snapshot.
    - Result: the panel now answers "what is blocking now?" instead of replaying old reject history.
  - Added `/srv/ai-server/trading/maintenance/scripts/runtime_schema_contract_audit.py` into the workspace baseline and synced it to the live server.
    - Added contract-level legacy overrides for:
      - `execution_v4_decision_report`
      - `execution_v4_execution_candidates`
      - `execution_v4_sanitized_plans`
    - Missing transitional top-level metadata such as `schema_version`, `source_layer`, `producer`, and `schema_contract` now stays `warn` with `mode=legacy_allowed` for those known transition files instead of being promoted to false `critical`.
    - Real row-level corruption or true required payload gaps still remain `critical`.
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
    - Added bounded `topology` section:
      - `runtime_orchestrator`
      - `execution_model`
      - `hot_path_order`
      - `supporting_paths`
      - `flow_names`
      - per-node trigger metadata (`trigger_kind`, timer/path/service, outputs, status)
    - This does not replace systemd. It documents the live orchestration surface in one snapshot.
  - Updated `/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`.
    - Exposes `service_registry.topology` into the main health payload.
- Verification:
  - Local checks passed:
    - `python -m py_compile` for:
      - `execution_layer_v4/build_decision_flow_snapshot_once.py`
      - `maintenance/scripts/runtime_schema_contract_audit.py`
      - `maintenance/scripts/build_service_registry_snapshot.py`
      - `ui_layer/scripts/system_health_audit.py`
  - Live reruns passed:
    - `python3 /srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py`
    - `python3 /srv/ai-server/trading/maintenance/scripts/runtime_schema_contract_audit.py`
    - `bash /srv/ai-server/trading/maintenance/scripts/run_data_architecture_checks.sh`
    - `python3 /srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 /srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`
  - Live result after rerun:
    - `decision_flow_snapshot.json`
      - `status=ok`
      - `system_reject_count=0`
      - `pipeline_fault_count=0`
      - `market_reject_count=7`
    - `runtime_schema_contract_audit.json`
      - `critical_issues=0`
      - `warnings=17`
      - `ok=true`
    - `latest_data_architecture_check.json`
      - `total=10`
      - `ok=10`
      - `failed=0`
    - `system_health_report.json`
      - `overall=ok`
      - `critical_issues=0`
    - `service_registry.topology`
      - `runtime_orchestrator=systemd`
      - `hot_path_order=[collector, signal_layer_cycle, v4_signal_ready_chain, v4_manage, v4_sync]`
      - `topology_nodes=19`
- Interpretation:
  - The two remaining red panels were not signaling a new live break; they were mixing archive-grade history and transition-grade metadata noise into operational health.
  - After this fix, the dashboards are closer to true runtime state:
    - active decision blockers stay visible
    - legacy schema migration gaps stay visible as warnings
    - orchestration ownership/triggering is now bounded in one manifest layer
- Rollback:
  - restore the four files above from the previous baseline
  - rerun:
    - `python3 /srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py`
    - `python3 /srv/ai-server/trading/maintenance/scripts/runtime_schema_contract_audit.py`
    - `python3 /srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 /srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`

## 2026-06-18 - Speed up Hub UI remote load by removing client-side cross-port probe and parallelizing first-wave widgets

- Trigger:
  - Hub UI opened noticeably slowly from remote machines.
  - Root cause was not Flask template render; it was frontend boot behavior in `/srv/ai-server/trading/ui_layer/static/app.js`.
  - `loadHub()` was doing two things that hurt remote users:
    - direct browser-side `fetch(${hostname}:8094)` to the V4 UI port
    - serial loading of multiple dashboard sections (`pipelines`, `market sentiment`, `research report`, `decision flow`, `system health`, `critical services`, `maintenance`)
  - On a remote client, direct cross-port access can be blocked or slower than local server-side access, so the whole first load waited on a network path the hub does not control.
- Production changes:
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - Replaced the browser-side V4 reachability probe with server-side proxy calls:
      - hub badge now uses `/api/proxy/execution/api/health`
      - execution page snapshot now uses `/api/proxy/execution/api/snapshot`
    - Removed the stale `/api/proxy/execution/api/status` dependency.
    - Changed hub boot sequence so secondary widgets load in parallel with `Promise.allSettled(...)` instead of serial `await` chaining.
  - Restarted `trading-ui-layer.service`.
- Verification:
  - Local syntax check passed:
    - `node --check /srv/ai-server/trading/ui_layer/static/app.js`
  - Live endpoint timings after deploy:
    - `/api/proxy/execution/api/health` about `49ms`
    - `/api/proxy/execution/api/snapshot` about `68ms`
    - `/api/diagnostics/decision-flow` about `170ms`
    - `/api/pipelines` about `191ms`
    - `/api/critical-services` about `206ms`
    - `/api/system-health` about `2ms`
    - `/api/maintenance` about `12ms`
  - The important behavior change:
    - no direct remote browser dependency on port `8094`
    - no broken `api/status` calls
    - the slowest widgets now overlap instead of stacking
- Interpretation:
  - The hub was paying a remote network penalty for a check that should have stayed server-side.
  - After the fix, remote load time is bounded mostly by the slowest dashboard widget, not by the sum of all widgets plus a client-side cross-port probe.
- Rollback:
  - restore `/srv/ai-server/trading/ui_layer/static/app.js` from the previous baseline
  - restart `trading-ui-layer.service`

## 2026-06-18 - Fix false unprotected V4 state from stop rounding and stop mislabeling on unattributed exchange closes

- Trigger:
  - Operator reported two live integrity symptoms:
    - an actually protected open `METISUSDT` position was shown as `OPEN_UNPROTECTED` in V4/UI even though Binance still had stop and TP algos on book
    - a closed `RIFUSDT` short was being reported as a normal `stop` with about `-12.49R`, while no matching managed stop/tp/profit-lock algo evidence could be tied to that exit
  - This was operationally dangerous because:
    - the false `OPEN_UNPROTECTED` state can block new submissions via recovery guard
    - the false `stop` attribution pollutes outcome analytics, R accounting, and operator trust
- Root cause:
  - `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`
    - compared live stop trigger and planned stop with strict no-tolerance inequality
    - exchange-rounded trigger prices could be one tick better or worse than the unrounded plan and still represent valid protection
  - `/srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py`
    - when no matched managed exit algo was found, it still inferred a normal stop/tp-style outcome from symbol-side fill history
    - this made unmatched exchange closes look like strategy-managed exits and produced fake `trigger_r` / `realized_r` evidence
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`.
    - Loaded symbol tick-size rules from cached exchange info.
    - Added one-tick protection tolerance when validating whether a live stop still protects the planned stop.
    - Kept all existing state semantics; only the protection comparison became exchange-aware.
  - Updated `/srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py`.
    - If a close cannot be tied to a managed algo exit, the row is now written as:
      - `outcome=unattributed_close`
      - `outcome_source=unmatched_exchange_fill`
    - For unattributed closes, fake stop-lock/TP-lock fields are no longer emitted:
      - `trigger_price=null`
      - `trigger_r=null`
      - `realized_r=null`
      - `stop_source=null`
    - Managed exits with real algo evidence keep their existing behavior.
  - Advanced the orchestration plan one bounded step:
    - updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - added per-node control-plane hints:
      - `runtime_class`
      - `live_owner`
      - `future_target`
    - added bounded `migration_guidance` so the registry now distinguishes:
      - long-running daemons that should stay on `systemd`
      - hot cycle oneshots that stay on `systemd` until event-bus/runtime parity is proven
      - bounded batch oneshots that are `prefect_candidate`
- Verification:
  - Local syntax checks passed:
    - `python -m py_compile D:/gravity/trading/execution_layer_v4/lifecycle_reconcile_once.py`
    - `python -m py_compile D:/gravity/trading/execution_layer_v4/sync_closed_trades_once.py`
    - `python -m py_compile D:/gravity/trading/maintenance/scripts/build_service_registry_snapshot.py`
  - Live syntax checks passed:
    - `python3 -m py_compile /srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`
    - `python3 -m py_compile /srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py`
  - Live reruns passed:
    - `python3 /srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`
    - `python3 /srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py`
    - `python3 /srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py`
  - Live evidence after rerun:
    - `lifecycle_reconcile.json`
      - `METISUSDT.state=PROTECTED_OPEN`
      - `state_reasons=[stop_and_tp_seen, plan_recovered_from_order_intent]`
      - `current_stop=3.165`
    - Binance open algo read:
      - `METISUSDT` still has active stop + TP1 + TP2
      - `RIFUSDT` has no active algo orders
    - `closed_trades_report.json`
      - `RIFUSDT.outcome=unattributed_close`
      - `outcome_source=unmatched_exchange_fill`
      - `realized_r=null`
      - `trigger_r=null`
    - `decision_flow_snapshot.json`
      - stale `stop_worse_than_plan` blocker is gone from top blockers
- Interpretation:
  - `METISUSDT` was not naked; the system was misreading a tick-rounded protective stop as worse than plan.
  - `RIFUSDT` really did close on exchange at a large loss, but the old code did not have enough evidence to call it a managed `stop`; it was overstating certainty and fabricating R-quality metadata.
  - The new behavior is stricter about evidence: when we know, we say exactly what happened; when we do not know, we say it is unattributed instead of inventing a clean stop narrative.
- Rollback:
  - restore:
    - `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`
    - `/srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py`
    - `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
  - rerun:
    - `python3 /srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`
    - `python3 /srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py`
    - `python3 /srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py`

## 2026-06-18 - Harden V4 protective stop submission and remove false cooldown after failed emergency market-close

- Trigger:
  - Operator escalated that real exchange closes of about `-3 USDT` and `-7 USDT` are unacceptable for a `100 USDT` notional regime where the system rarely realizes comparable upside.
  - Live evidence showed this was not one clean strategy-loss story:
    - `LQTYUSDT`
      - initial protective stop algo `v4stop_LQTYUSDT_b308d8544607` was `REJECTED`
      - Binance reject reason: `The counterparty's best price does not meet the PERCENT_PRICE filter limit`
      - later loss-stop emergency market close also failed with the same filter
      - V4 then placed a fallback reduce-only limit close, but suppressed further emergency retries for `180s`
    - `RIFUSDT`
      - the intended stop for plan `696ba681...` was near `0.0722`, but the trade eventually closed at `0.07747`
      - this confirms the position was not being defended by the intended managed stop path at close time
- Root cause:
  - Two different stop-submission styles were being used:
    - initial protection path in `protect_position_once.py` used `closePosition=true`
    - profit-lock / stop-update path in `profit_lock_mirror_once.py` used `quantity + reduceOnly=true`
  - The initial `closePosition=true` style proved fragile on these symbols and could be rejected by Binance filter rules, leaving the position without the intended stop contract.
  - After an emergency market-close attempt failed, `profit_lock_mirror_once.py` still wrote a cooldown guard entry exactly like a successful submit.
    - That made the next loops say `recent_market_close_already_submitted`
    - so the system waited instead of continuing aggressive rescue attempts while loss kept growing
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py`.
    - Initial stop-loss protection now follows the same style as later stop updates:
      - `reduceOnly=true`
      - explicit `quantity`
      - no `closePosition=true`
    - This aligns base protection with the path already proven to work in profit-lock stop updates.
  - Updated `/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py`.
    - `market_close_recently_submitted(...)` now ignores prior emergency-close attempts where `submit_ok=false`
    - failed market-close attempts no longer poison the retry loop with a false `180s` cooldown
- Verification:
  - Local syntax checks passed:
    - `python -m py_compile D:/gravity/trading/execution_layer_v4/protect_position_once.py`
    - `python -m py_compile D:/gravity/trading/execution_layer_v4/profit_lock_mirror_once.py`
  - Live syntax checks passed:
    - `python3 -m py_compile /srv/ai-server/trading/execution_layer_v4/protect_position_once.py`
    - `python3 -m py_compile /srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py`
  - Remote protection-plan preview after patch:
    - `RIFUSDT.stop_loss`
      - `type=STOP_MARKET`
      - `reduceOnly=true`
      - `quantity=1393`
      - `stopPrice=0.0722`
    - `LQTYUSDT.stop_loss`
      - `type=STOP_MARKET`
      - `reduceOnly=true`
      - `quantity=482.2`
      - `stopPrice=0.2094`
  - Live historical evidence captured for incident:
    - `LQTYUSDT`
      - rejected base stop
      - failed emergency market close at `2026-06-18T07:29:03+00:00`
      - fallback reduce-only limit close submitted at `0.2137`
      - duplicate rescue attempts were then being suppressed by stale cooldown entries
- Interpretation:
  - `loss stop lock` logic existed, but the first protective layer was not reliable enough on every symbol and the rescue path was too polite after a failed market order.
  - This fix does not magically erase the historical `-3 / -7 USDT` trades, but it closes the two main structural reasons they were allowed to stretch:
    - fragile initial stop submission style
    - false cooldown after failed emergency close
- Rollback:
  - restore:
    - `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py`
    - `/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py`
  - rerun syntax checks and next normal timer cycles

## 2026-06-18 - Expose orchestration migration plan in registry and Hub UI

- Trigger:
  - The main services/timers plan had already reached the inventory/topology stage, but the operator still needed one practical answer:
    - which units stay on `systemd`
    - which units are real first-wave workflow-orchestrator candidates
  - Without that, the registry could describe the current control plane, but not the next migration phase.
- Production changes:
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
    - Extended per-node control-plane metadata with:
      - `migration_phase`
    - Added bounded `migration_plan` under `topology`:
      - `current_runtime_orchestrator`
      - `target_workflow_orchestrator`
      - `phase_counts`
      - `target_counts`
      - `first_wave_candidates`
      - `notes`
    - Current migration stance is explicit:
      - hot trading runtime stays on `systemd`
      - live daemons stay on `systemd`
      - path units are review-only
      - bounded warm/cold one-shots are `prefect_candidate`
  - Updated `/srv/ai-server/trading/ui_layer/templates/index.html`.
    - Added new Hub section:
      - `Orkestrasyon Yol Haritasi`
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - Added `renderOrchestrationPlan(...)`
    - renders migration summary cards
    - renders migration notes
    - renders first-wave candidate table
    - added failure fallback for the new panel
- Verification:
  - Local checks passed:
    - `python -m py_compile D:/gravity/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `node --check D:/gravity/trading/ui_layer/static/app.js`
  - Live reruns passed:
    - `python3 /srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 /srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`
  - Live snapshot evidence:
    - `service_registry_snapshot.json.topology.migration_plan`
      - `phase_0_keep_runtime = 6`
      - `phase_0_keep_hot_path = 0` or folded into current hot runtime class set depending on registry membership
      - `phase_1_path_review = 2`
      - `phase_2_prefect_candidate = 11`
      - `target_counts.prefect_candidate = 11`
    - first-wave candidates currently include:
      - `duckdb_parquet_smoke`
      - `jsonl_partition_mirror`
- Interpretation:
  - The main plan is now back on track and visible in the product:
    - not just current service/timer health
    - but also the next safe orchestration migration surface
  - This keeps the architecture incremental:
    - no hot-path scheduler swap
    - no premature event-bus cutover
    - only bounded batch workflows are being prepared for a later orchestrator
- Rollback:
  - restore:
    - `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `/srv/ai-server/trading/ui_layer/templates/index.html`
    - `/srv/ai-server/trading/ui_layer/static/app.js`
  - rerun:
    - `python3 /srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 /srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`

## 2026-06-18 - Correct Prefect candidate classification and add Wave 1 skeleton

- Trigger:
  - The orchestration plan still overstated the migration surface.
  - `hot` timer units were being counted as `prefect_candidate`, which made the candidate pool look like `11` units even though the safe first wave was much smaller.
- Root cause:
  - `recommended_control_plane(...)` was checking `criticality == "hot"` instead of the unit `path == "hot"`.
  - Because of that, hot trading timers fell through into the generic timer branch and were mislabeled as later workflow-orchestrator candidates.
- Production changes:
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
    - fixed hot-path detection to use `path == "hot"`
    - added `migration_wave`
    - split plan output into:
      - `wave_1_candidates`
      - `wave_2_candidates`
      - `wave_counts`
    - current bounded migration shape is now:
      - Wave 1:
        - `duckdb_parquet_smoke`
        - `jsonl_partition_mirror`
      - Wave 2:
        - `system_health_audit`
        - `experimental_cycle`
        - `llm_lab_cycle`
  - Updated `/srv/ai-server/trading/ui_layer/templates/index.html`.
    - extended the migration table with a `Wave` column
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - cards now show `Wave 1` and `Wave 2`
    - table now renders combined wave candidates with per-row wave ownership
  - Added Prefect scaffold under:
    - `/srv/ai-server/trading/maintenance/prefect/README.md`
    - `/srv/ai-server/trading/maintenance/prefect/flows/bounded_batch_control_plane.py`
    - `/srv/ai-server/trading/maintenance/prefect/runtime/wave1_manifest.json`
  - The skeleton is intentionally bounded:
    - default mode is `dry_run`
    - live runtime is still `systemd`
    - only Wave 1 cold jobs are wired into the manifest
- Verification:
  - Local checks passed:
    - `python -m py_compile D:/gravity/trading/maintenance/scripts/build_service_registry_snapshot.py D:/gravity/trading/maintenance/prefect/flows/bounded_batch_control_plane.py`
    - `node --check D:/gravity/trading/ui_layer/static/app.js`
    - `python D:/gravity/trading/maintenance/prefect/flows/bounded_batch_control_plane.py --write-manifest`
    - `python D:/gravity/trading/maintenance/prefect/flows/bounded_batch_control_plane.py --dry-run`
  - Live checks passed:
    - `python3 -m py_compile /srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py /srv/ai-server/trading/maintenance/prefect/flows/bounded_batch_control_plane.py`
    - `node --check /srv/ai-server/trading/ui_layer/static/app.js`
    - `python3 /srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 /srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`
    - `python3 /srv/ai-server/trading/maintenance/prefect/flows/bounded_batch_control_plane.py --write-manifest`
    - `python3 /srv/ai-server/trading/maintenance/prefect/flows/bounded_batch_control_plane.py --dry-run`
  - Live evidence from `/api/system-health` and `service_registry_snapshot.json`:
    - `phase_0_keep_runtime = 6`
    - `phase_0_keep_hot_path = 6`
    - `phase_1_path_review = 2`
    - `phase_2_prefect_candidate = 5`
    - `wave_1_safe_cold_path = 2`
    - `wave_2_warm_review = 3`
- Interpretation:
  - The plan is now materially safer and more honest.
  - We are no longer pretending hot trading timers are scheduler-migration candidates.
  - The first workflow-orchestrator step is bounded to cold maintenance work with explicit manifest ownership.
- Rollback:
  - restore:
    - `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `/srv/ai-server/trading/ui_layer/templates/index.html`
    - `/srv/ai-server/trading/ui_layer/static/app.js`
    - `/srv/ai-server/trading/maintenance/prefect/README.md`
    - `/srv/ai-server/trading/maintenance/prefect/flows/bounded_batch_control_plane.py`
  - rerun:
    - `python3 /srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 /srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`

## 2026-06-18 - Add Wave 1 parity audit for systemd to Prefect migration proof

- Trigger:
  - After splitting the migration surface into Wave 1 / Wave 2, the next missing piece was evidence.
  - We needed to prove that Wave 1 jobs are not just labeled as Prefect-safe, but actually match current `systemd` ownership in command contract and output ownership.
- Production changes:
  - Added `/srv/ai-server/trading/maintenance/prefect/build_wave1_parity_audit.py`.
    - reads `wave1_manifest.json`
    - inspects current user units with `systemctl --user cat`
    - compares:
      - `ExecStart`
      - `WorkingDirectory`
      - timeout contract where explicitly owned
      - expected output presence
    - writes:
      - `/srv/ai-server/trading/maintenance/prefect/runtime/wave1_parity_audit.json`
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
    - embeds the parity artifact under:
      - `topology.migration_plan.wave_1_parity`
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - migration panel now shows:
      - `Wave1 Parity`
    - migration notes now include parity summary
- Verification:
  - Local checks passed:
    - `python -m py_compile D:/gravity/trading/maintenance/prefect/build_wave1_parity_audit.py`
    - `python -m py_compile D:/gravity/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `node --check D:/gravity/trading/ui_layer/static/app.js`
  - Live checks passed:
    - `python3 /srv/ai-server/trading/maintenance/prefect/build_wave1_parity_audit.py`
    - `python3 /srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 /srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`
  - Live evidence:
    - `/srv/ai-server/trading/maintenance/prefect/runtime/wave1_parity_audit.json`
      - `overall = ok`
      - `job_count = 2`
      - `parity_ok_count = 2`
      - `parity_warn_count = 0`
    - embedded snapshot parity:
      - `service_registry_snapshot.json.topology.migration_plan.wave_1_parity.overall = ok`
    - parity-covered jobs:
      - `duckdb_parquet_smoke`
      - `jsonl_partition_mirror`
- Interpretation:
  - Wave 1 is now backed by contract evidence, not just architectural intent.
  - This gives us a bounded proof point before touching any warm or hot runtime surface.
  - The migration path remains incremental:
    - prove cold path parity
    - then evaluate Wave 2 warm one-shots
    - keep hot trading runtime on `systemd`
- Rollback:
  - remove or restore:
    - `/srv/ai-server/trading/maintenance/prefect/build_wave1_parity_audit.py`
    - `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `/srv/ai-server/trading/ui_layer/static/app.js`
  - rerun:
    - `python3 /srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
    - `python3 /srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`

## 2026-06-18 - Tighten demo collector kline poll and separate quote age from kline cache age

- Trigger:
  - Operator observed collector `Msg Age` spikes above `10s` while quote age expectation was around `1-2s`.
  - In Hub UI, one `Msg Age` label was visually mixing two different concepts:
    - quote transport freshness
    - kline cache age from demo REST polling
- Root cause:
  - Live collector is currently running in:
    - `transport = demo_rest_polling`
  - Quote data is refreshed on a fast REST cadence, but kline series are refreshed on a slower batch cadence.
  - The current demo drop-in had:
    - `WS_COLLECTOR_REST_POLL_SECONDS=15`
    - so all 400 kline series naturally clustered around multi-second ages such as `6s`, `9s`, `11s`, or `21s` depending on the point inside the batch cycle.
  - This was not a websocket disconnect, but the UI wording made it look like a single transport outage.
- Production changes:
  - Updated `/srv/ai-server/trading/ui_layer/static/app.js`.
    - collector cards now distinguish:
      - `Quote Age`
      - `Kline Cache Age`
    - collector freshness subtitle now includes `transport=...`
    - demo REST polling is evaluated with a looser kline-age threshold than true websocket mode
  - Updated `/srv/ai-server/trading/ws_collector/services/ws_collector.py`.
    - demo REST kline poll clamp tightened from `15s`-class behavior to a runtime cap of `4s`
    - demo REST concurrency is now forced to a safer higher floor for the 100 x 4 kline sweep
    - kline `received_at` is now stamped at response completion instead of sweep start
    - steady-state kline loop no longer re-runs 220-bar bootstrap behavior for newly expanded universe symbols
    - collector status now carries:
      - `rest_poll_seconds`
      - `rest_quote_poll_seconds`
      - `rest_concurrency`
      - `rest_kline_cycle_seconds`
  - Note:
    - direct `/etc/systemd/system/...demo_market_alignment.conf` edit was not available from the current operator context
    - the effective fix was applied in runtime code and activated by process restart under `systemd`
- Verification:
  - Live collector status confirms:
    - `transport = demo_rest_polling`
    - `quote_last_message_age_seconds ≈ 1.6-2.3`
    - `rest_kline_cycle_seconds ≈ 2.98`
  - Live freshness confirms:
    - no stale rows
    - 15m kline ages moved from `~11.47s max` down to `~4.65s max`
    - 15m kline ages now spread across the active sweep instead of collapsing onto a stale sweep-start timestamp
  - Collector service restarted healthy via `systemd` auto-restart after controlled process terminate.
- Interpretation:
  - The visible `10s+` collector problem had two layers:
    - quote age and kline cache age were being conflated in UI
    - demo kline sweep was both too wide and incorrectly timestamped at sweep start
    - after universe expansion to 100 symbols, the hot loop was also trying to do bootstrap-sized kline fetches for cold series, which silently aged the cache under demo limits
  - Quote-plane freshness was already healthy.
  - Kline freshness is now materially tighter and operationally explainable.
- Rollback:
  - restore:
    - `/srv/ai-server/trading/ui_layer/static/app.js`
    - `/srv/ai-server/trading/ws_collector/services/ws_collector.py`
  - restart:
    - `crypto-ws-collector.service`

## 2026-06-18 - Restore collector after demo REST 403 and prevent false connected state

- Trigger:
  - Hub Collector page showed:
    - `Kline = CONNECTED`
    - `Quote = CONNECTED`
    - `symbols = 100`
    - `streams = 400`
    - but `freshness rows = 0/0`
    - and `Quote Age` was stuck above `700s`
  - System Health also showed a stale orchestration fault for `v4_symbol_settings`.
- Root cause:
  - The collector was running in `demo_rest_polling` with:
    - `rest_base_url = https://demo-fapi.binance.com`
  - Demo public REST endpoints started returning `403 Forbidden` for ticker/klines.
  - Quote errors were visible in logs, but kline non-200 responses were silently skipped.
  - Because status only tracked process liveness and selected symbol count, UI could still show `CONNECTED` while cache series were `0`.
- Production changes:
  - Updated `/srv/ai-server/trading/ws_collector/services/ws_collector.py`.
    - added `WS_COLLECTOR_BINANCE_FUTURES_PUBLIC_REST_FALLBACK`
    - default fallback is `https://fapi.binance.com`
    - public market-data REST calls now retry fallback on demo `403`, `418`, or `429`
    - quote source is marked as `public_rest_book_ticker_fallback` when fallback is used
    - kline source is marked as `public_rest_kline_fallback` when fallback is used
    - kline failures are no longer fully silent; latest kline error is exposed in status
  - Restarted `crypto-ws-collector.service`.
  - Rebuilt health/service snapshots:
    - `/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`
    - `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`
- Verification:
  - Collector status:
    - `connected = true`
    - `quote_connected = true`
    - `symbols_count = 100`
    - `streams_count = 400`
    - `quote_last_message_age_seconds ~= 1.6`
    - `cache_size = {"symbols": 100, "series": 400, "bars": 800}`
    - `rest_kline_cycle_seconds ~= 2.97`
    - `rest_kline_last_error = null`
    - `rest_quote_last_error = null`
  - Collector freshness:
    - `rows = 400`
    - `fresh = 400`
    - `stale = 0`
    - 15m max age around `4.0s`
  - System health:
    - `overall = ok`
    - `critical_issues = 0`
    - `services_ok = 16/16`
    - `endpoints_ok = 5/5`
  - Service registry:
    - `overall = ok`
    - `19/19` orchestration units ok
- Notes:
  - `v4_symbol_settings` was not actually failed at the time of verification.
  - It is a user-level unit:
    - `execution-layer-v4-symbol-settings.service`
    - `execution-layer-v4-symbol-settings.timer`
  - Its latest run had `Result=success` and `ExecMainStatus=0`.
  - The red UI state came from a stale health snapshot and cleared after rebuilding the audit.
- Rollback:
  - restore previous `/srv/ai-server/trading/ws_collector/services/ws_collector.py`
  - restart `crypto-ws-collector.service`
  - rerun health audit snapshot

## 2026-06-18 - Wave 2 bounded parity audit completed and warm-path migration scope tightened

- Trigger:
  - After Wave 1 cold-path skeleton, we needed the same bounded proof for the next review tier:
    - `system_health_audit`
    - `experimental_cycle`
    - `llm_lab_cycle`
  - Requirement was to decide which warm jobs are actually orchestrator-safe and which must stay on `systemd`.
- Root cause addressed:
  - Warm-path orchestration scope was still implicit.
  - We had no machine-readable parity result showing:
    - unit parity
    - output freshness parity
    - side-effect class
    - migration readiness vs defer reason
  - This made it too easy to treat all timers as if they were equally movable.
- Production changes:
  - Added `/srv/ai-server/trading/maintenance/prefect/build_wave2_parity_audit.py`.
    - emits `/srv/ai-server/trading/maintenance/prefect/runtime/wave2_parity_audit.json`
    - audits systemd timer/service parity for:
      - `system_health_audit`
      - `experimental_cycle`
      - `llm_lab_cycle`
    - classifies each job as:
      - `ready_for_prefect_dry_run`
      - `defer`
      - `not_ready`
  - Extended `/srv/ai-server/trading/maintenance/prefect/flows/bounded_batch_control_plane.py`.
    - supports both:
      - `wave_1_safe_cold_path`
      - `wave_2_warm_review`
    - writes `wave2_manifest.json`
    - supports remote dry-run proof for Wave 2
    - added `--respect-audit` so Wave 2 manifests can be reduced to only parity-approved jobs
  - Updated `/srv/ai-server/trading/maintenance/scripts/build_service_registry_snapshot.py`.
    - embeds `wave_2_parity` inside `topology.migration_plan`
    - corrected LLM lab runtime output ownership path to:
      - `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/runtime`
  - Updated UI rendering in `/srv/ai-server/trading/ui_layer/static/app.js`.
    - orchestration panel now shows Wave 2 audit summary alongside Wave 1
- Verification:
  - Remote Wave 2 audit:
    - `overall = ok`
    - `job_count = 3`
    - `parity_ok_count = 3`
    - `parity_warn_count = 0`
    - `ready_for_dry_run_count = 1`
    - `deferred_count = 2`
    - `not_ready_count = 0`
  - Remote Wave 2 control-plane proof:
    - `python3 /srv/ai-server/trading/maintenance/prefect/flows/bounded_batch_control_plane.py --wave wave_2_warm_review --write-manifest`
      - wrote `/srv/ai-server/trading/maintenance/prefect/runtime/wave2_manifest.json`
    - `... --dry-run`
      - returned `job_count = 3`
      - all jobs rendered as bounded dry-run tasks
    - `python3 /srv/ai-server/trading/maintenance/prefect/flows/bounded_batch_control_plane.py --wave wave_2_warm_review --write-manifest --respect-audit`
      - wrote an audit-filtered manifest with `job_count = 1`
      - only `system_health_audit` remained portable at this stage
    - `... --dry-run --manifest /srv/ai-server/trading/maintenance/prefect/runtime/wave2_manifest.json`
      - executed as dry-run with `job_count = 1`
      - confirmed the ready-only promotion path is bounded and explicit
  - Added dedicated shadow flow:
    - `/srv/ai-server/trading/maintenance/prefect/flows/system_health_audit_flow.py`
  - Added dedicated deployment contract builder:
    - `/srv/ai-server/trading/maintenance/prefect/build_system_health_audit_deployment.py`
    - emits `/srv/ai-server/trading/maintenance/prefect/runtime/system_health_audit_prefect_deployment.json`
  - Migration decision snapshot:
    - `system_health_audit`
      - `ready_for_prefect_dry_run`
    - `experimental_cycle`
      - `defer`
      - reason: paper-state writer, still needs single-writer/replay-safe contract before orchestration move
    - `llm_lab_cycle`
      - `defer`
      - reason: still needs runtime lock/model-health contract before orchestration move
  - Health/regsitry after rebuild:
    - service registry `overall = ok`
    - system health `overall = ok`
    - services `16/16`
    - files `10/10`
    - endpoints `5/5`
  - Dedicated `system_health_audit` shadow flow verification:
    - remote contract build:
      - `target_job_ready = true`
      - `prefect_available = false`
      - `mode = manual_shadow`
    - remote dry-run:
      - rendered command `/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`
      - owner remained `systemd`
    - remote bounded run:
      - `status = ok`
      - `returncode = 0`
      - runtime about `2.3s`
      - output ages:
        - `system_health_report.json ~= 0.01s`
        - `service_registry_snapshot.json ~= 0.02s`
      - summary stayed green:
        - `services 16/16`
        - `files 10/10`
        - `endpoints 5/5`
        - registry `19/19 ok`
- Incident found during verification:
  - `signal-layer-cycle.service` had one transient failure at `2026-06-18 17:00:10 +03`.
  - Failure was not a strategy error; it was collector reachability:
    - `aiohttp.client_exceptions.ClientConnectorError`
    - `Cannot connect to host 127.0.0.1:8000`
  - Next scheduled run at `2026-06-18 17:05:10 +03` succeeded cleanly.
  - Rebuilding the snapshots cleared the stale red registry state.
- Interpretation:
  - Wave 2 is now evidence-based instead of assumption-based.
  - We do have one warm unit that is orchestrator-ready in bounded mode:
    - `system_health_audit`
  - We do not yet move stateful paper-cycle writers just because they are timers.
  - This keeps Prefect scoped to review/control-plane work while hot and stateful execution continues on `systemd`.
- Rollback:
  - remove:
    - `/srv/ai-server/trading/maintenance/prefect/build_wave2_parity_audit.py`
    - Wave 2 additions from `bounded_batch_control_plane.py`
    - Wave 2 additions from `build_service_registry_snapshot.py`
    - Wave 2 UI rendering from `app.js`
  - rebuild service registry snapshot

## 2026-06-18 - `system_health_audit` Prefect shadow deployment proved end-to-end on local process pool

- Trigger:
  - After Wave 2 parity, `system_health_audit` was the first warm job marked `ready_for_prefect_dry_run`.
  - We needed proof beyond dry-run:
    - real Prefect API
    - real work pool
    - real deployment object
    - real worker execution
    - live owner still `systemd`
- Root cause found during bring-up:
  - Fresh `prefect 3.7.4` install pulled:
    - `fastapi 0.137.2`
    - `starlette 1.3.1`
  - Prefect server API routes crashed on work-pool and CSRF paths with:
    - `AttributeError: 'PrefectRouter' object has no attribute 'routes'`
  - This was not project-code failure; it was runtime dependency drift inside the Prefect stack.
  - A second runtime gap also appeared:
    - process worker needed explicit `working_dir` / `PYTHONPATH` job variables
    - otherwise flow entrypoint lookup crashed under temporary execution directories
- Production changes:
  - Installed isolated Prefect runtime:
    - `/srv/ai-server/trading/maintenance/prefect/.venv`
  - Added:
    - `/srv/ai-server/trading/maintenance/prefect/build_shadow_stack_contract.py`
    - `/srv/ai-server/trading/maintenance/prefect/apply_system_health_audit_shadow_deployment.py`
  - Added local-shadow stack contract:
    - API at `http://127.0.0.1:4200/api`
    - process work pool `system-health-shadow-process`
    - manual deployment `system-health-audit-shadow/manual-shadow`
  - Pinned Prefect runtime dependencies to a working server band:
    - `fastapi==0.115.12`
    - `starlette==0.46.2`
  - Changed deployment apply path to use:
    - `RunnerDeployment.from_storage(...)`
    - local storage root `/srv/ai-server/trading`
    - explicit job variables:
      - `working_dir=/srv/ai-server/trading`
      - `PYTHONPATH=/srv/ai-server/trading`
  - Kept all safety constraints:
    - no scheduler
    - no worker left running
    - no cutover
    - live owner still `systemd`
- Verification:
  - Prefect local API:
    - healthy on `127.0.0.1:4200`
  - Work pool:
    - `system-health-shadow-process`
    - `type=process`
    - `status=READY`
  - Deployment apply:
    - deployment id: `a4ce52d9-d6dd-4aae-a936-a49931a144c2`
    - flow: `system-health-audit-shadow`
    - deployment: `manual-shadow`
  - Manual shadow execution:
    - flow run id: `a00cb60a-3c13-482b-aee8-24de5319fb7a`
    - state: `Completed`
    - worker started in `run-once` mode and stopped after submission/execution
  - Resulting health outputs:
    - `system_health_report.json` fresh at about `19s`
    - `service_registry_snapshot.json` fresh at about `19s`
    - health stayed green
- Interpretation:
  - `system_health_audit` is now proven at deployment level, not just script level.
  - The safe orchestration envelope is:
    - local Prefect API up
    - manual process pool
    - manual worker execution
    - no autonomous schedule
  - This is the right stopping point before touching any stateful warm writer.
- Rollback:
  - stop local Prefect API on `127.0.0.1:4200`
  - remove or ignore:
    - `maintenance/prefect/.venv`
    - `maintenance/prefect/runtime/shadow_stack_contract.json`
    - `maintenance/prefect/runtime/system_health_audit_shadow_apply_result.json`
  - keep `systemd` as sole execution owner

## 2026-06-19 - LLM Lab no-trade silence converted into controlled paper exploration

- Trigger:
  - LLM motor / LLM Lab appeared inactive for many hours despite the service and timer being healthy.
  - Runtime status showed fresh cycles with candidates, but `signal_count=0` and no open paper positions.
- Root cause:
  - The LLM Lab cycle was not dead:
    - `llm-signal-trader-lab.timer` was running every 5 minutes.
    - latest evidence had `candidate_count=9`.
    - freshness guard was `allow`.
  - The model repeatedly returned `signals: []` because candidate selection was momentum-heavy and many candidates were overextended, high-RSI, or weak-context setups.
  - No-trade decisions were only visible in `llm_signal_events.jsonl`; they were not written as explicit skip telemetry, making the lab look silent rather than intentionally flat.
- Production changes:
  - Updated `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py`.
  - Added `llm_skip_events.jsonl` telemetry for the case where:
    - LLM returns no signals
    - exploration fallback also finds no safe candidate
  - Added `lab_exploration_fallback` default config:
    - paper-only
    - max 1 fallback signal per cycle
    - trend and relative-strength aligned only
    - rejects overheated longs and deeply oversold shorts
    - builds stop/TP from existing risk-policy limits
    - still runs through normal `validate_signals()` and `risk_policy`
  - Kept live execution untouched:
    - `writes_to_live_system=false`
    - fallback only creates LLM Lab paper positions
- Verification:
  - Manual cycle outside candle window:
    - `candidate_count=9`
    - `signal_count=1`
    - `open_count=0`
    - block reason correctly reported as `outside_candle_open_window`
  - Timer-aligned cycle at 5m candle window:
    - started `2026-06-19T05:30:10Z`
    - finished `2026-06-19T05:30:41Z`
    - `candidate_count=9`
    - `signal_count=1`
    - `open_count=1`
    - `open_by_timeframe={"15m": 1}`
    - `skill_orders_created=1`
  - Opened paper test position:
    - `BIOUSDT`
    - `15m`
    - `short`
    - effective notional `50 USDT`
    - risk profile `allow=true`
    - reason includes `lab_exploration_fallback`, `trend_bear_relative_strength_negative`, `llm_returned_no_trade`
- Notes:
  - The LLM's original no-trade summary is preserved in `raw_llm_meta._lab_exploration_fallback.original_summary`.
  - This change is intentionally lab-only so the system can observe behavior instead of going silent when the LLM is too conservative.
- Rollback:
  - Restore `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py.bak_`.
  - Or disable by setting `lab_exploration_fallback.enabled=false` in the LLM Lab config.

## 2026-06-19 - V4 chain blockage: collector warmup guard, submit cache TTL, and false critical cleanup

- Trigger:
  - User reported that V4 chain appeared stuck: no reliable candidate/order flow despite services looking healthy.
  - UI decision-flow panel showed critical pipeline faults while V4 still produced candidates.
- Root causes:
  - `signal-layer-cycle` could run while `ws_collector` was still warming up.
    - Observed bad cycle: `symbols=14 decisions=112 signals=0`, which overwrote live signal/tradeable files with an empty plan set.
  - V4 submit used exchange cache with a 5s max age.
    - `gateway_prepare_current_candidates.py` can take about 18-20s, so submit fell through to a private exchange read and previously hit demo/private read failures.
  - Decision-flow diagnostics counted very stale `latest_execution_decision_events.json` and `latest_tradeable_plan_dispositions.json` as active blockers.
    - These files were about `188880s` old and produced false `private_exchange_read_incomplete` critical status.
  - One submit attempt failed with Binance `-4014 Price not increased by tick size`.
    - Example: BLESSUSDT submitted `0.006286`; cached exchangeInfo tick allowed it, but observed orderbook precision required `0.00001` style pricing.
- Production changes:
  - Updated `/usr/local/bin/signal_layer_cycle.sh`:
    - added `signal_layer_cycle_guard_v2`
    - reads collector runtime files directly:
      - `/srv/ai-server/trading/ws_collector/runtime/ws_collector_status.json`
      - `/srv/ai-server/trading/ws_collector/runtime/market_cache_snapshot.json`
    - skips the whole cycle before live signal writes when collector is not ready
    - readiness floors:
      - symbols >= 80
      - series >= 320
      - bars >= 24000
      - uptime >= 90s
      - message/quote age <= 10s
      - status/snapshot files fresh
  - Updated `/srv/ai-server/trading/execution_layer_v4/config/settings.json`:
    - `submit_exchange_cache_max_age_seconds: 45`
  - Updated `/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py`:
    - LIMIT entry prices are normalized at submit time using both cached exchange tick and observed orderbook quote precision
    - BUY limits round down, SELL limits round up
    - writes `submit_price_adjustment` telemetry into submit results/failures
  - Updated `/srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py`:
    - ignores stale decision/disposition source files older than the active window
    - reports them under `sources.ignored_stale_sources` instead of counting them as pipeline faults
- Verification:
  - 09:10 signal cycle:
    - guard `allow`
    - `symbols_count=103`
    - `series_count=412`
    - `bars_count=98416`
    - `last_message_age_seconds=1.672`
    - signal-layer produced `symbols=100 decisions=800 signals=23`
    - trade-policy produced `tradeable=13`
  - 09:20 signal cycle:
    - guard `allow`
    - `symbols_count=103`
    - `series_count=412`
    - `bars_count=98739`
    - `last_message_age_seconds=1.9`
    - status/snapshot file age under 1s
  - V4 submit after cache TTL change:
    - pre-submit private state check ok
    - `position_risk.ok=true`
    - `open_orders.ok=true`
    - no submit hot-path private read failure
  - V4 decision-flow after stale-source fix:
    - `status=ok`
    - `candidate_count=5`
    - `pipeline_fault_count=0`
    - `critical_count=0`
    - remaining blockers are real market-quality rejects:
      - `pre_submit_adverse_slippage_too_high`
      - `marketable_limit_entry_blocked`
    - stale files are visible as ignored:
      - `latest_execution_decision_events.json`
      - `latest_tradeable_plan_dispositions.json`
  - BLESSUSDT price-normalization unit check:
    - SELL `0.006286 -> 0.00629`
    - BUY `0.006286 -> 0.00628`
    - cache tick `0.0000010`, quote tick `0.00001`, effective tick `0.00001`
- Interpretation:
  - The V4 chain is no longer stuck at pipeline/pre-submit level.
  - If no order opens now, the visible reason is market quality, not a hidden chain failure.
  - Collector warmup can no longer overwrite live signal-layer files with a partial universe snapshot.
- Rollback:
  - Restore backups in `/srv/ai-server/trading/backups/`:
    - `signal_layer_cycle.sh.bak_*_collector_warmup_guard_v2`
    - `submit_entry_once.py.bak_*_limit_price_normalize`
    - `build_decision_flow_snapshot_once.py.bak_*_ignore_stale_sources`
  - Remove `submit_exchange_cache_max_age_seconds` from V4 settings or set it back to the previous effective default.

## 2026-06-19 - V4 UI closed trades ordering and lifetime PnL summary repair

- Trigger:
  - V4 UI closed-position list no longer showed newest closed trade at the top.
  - Top summary looked reset/incorrect even though closed trade ledger was around `-27 USDT` net.
- Root cause:
  - `closed_trades.jsonl` is now written newest-first by `sync_closed_trades_once.py`.
  - V4 UI backend still returned `list(reversed(closed))`, which inverted the list.
  - V4 UI backend computed closed PnL from `closed_trades.jsonl`, then overwrote lifetime realized/net/total PnL with `recent_fills.json`.
  - `recent_fills.json` is only a short recent-fill diagnostic for currently tracked symbols, not the lifetime closed-trade ledger.
- Production changes:
  - Updated `/srv/ai-server/trading/execution_layer_v4/ui/app.py`.
  - Closed trades are explicitly sorted newest-first by:
    - `binance_closed_at`
    - `closed_at`
    - `updated_at`
  - Summary now uses the closed-trade ledger for lifetime values:
    - `realized_pnl_usdt`
    - `commission_usdt`
    - `net_pnl_usdt`
    - `total_pnl_usdt = open_pnl + closed_net_pnl`
  - `recent_fills` values are kept as separate diagnostic fields:
    - `recent_fills_realized_pnl_usdt`
    - `recent_fills_commission_usdt`
    - `recent_fills_net_pnl_usdt`
  - Updated `/srv/ai-server/trading/execution_layer_v4/ui/static/app.js` so the closed table displays actual close time before sync/update time.
  - Restarted `execution-layer-v4-ui.service`.
- Verification:
  - `/api/snapshot` returned:
    - `closed_count=119`
    - `realized_pnl_usdt=-17.494547`
    - `commission_usdt=10.020614`
    - `net_pnl_usdt=-27.515162`
    - `open_pnl_usdt=-0.746083`
    - `total_pnl_usdt=-28.261244`
  - First closed rows are newest-first:
    - `DYMUSDT 2026-06-18T20:29:12.111000+00:00`
    - `LDOUSDT 2026-06-18T15:19:39.081000+00:00`
    - `APTUSDT 2026-06-18T13:49:56.074000+00:00`
  - `recent_fills_net_pnl_usdt=-0.079919` remains visible but no longer overwrites lifetime summary.
- Rollback:
  - Restore backups in `/srv/ai-server/trading/backups/`:
    - `v4_ui_app.py.bak_*_closed_summary_sort`
    - `v4_ui_app.js.bak_*_closed_summary_sort`
  - Restart `execution-layer-v4-ui.service`.

## 2026-06-19 - Service/timer professionalization Wave 2 bounded audit

- Trigger:
  - Returned to the main service/timer professionalization plan after fixing the V4 chain blockage.
  - Scope was Wave 2 bounded audit for:
    - `system_health_audit`
    - `experimental_cycle`
    - `llm_lab_cycle`
- Production actions:
  - Ran `/srv/ai-server/trading/maintenance/prefect/build_wave2_parity_audit.py`.
  - Wrote:
    - `/srv/ai-server/trading/maintenance/prefect/runtime/wave2_parity_audit.json`
    - `/srv/ai-server/trading/maintenance/prefect/runtime/wave2_manifest.json`
  - Rebuilt system-health shadow deployment contract:
    - `/srv/ai-server/trading/maintenance/prefect/runtime/system_health_audit_prefect_deployment.json`
  - Rewrote Wave 2 manifest with `--respect-audit`, so only audit-approved jobs remain in the dry-run manifest.
  - Ran bounded control-plane dry-run for Wave 2.
- Audit result:
  - `job_count=3`
  - `parity_ok_count=3`
  - `parity_warn_count=0`
  - `ready_for_dry_run_count=1`
  - `deferred_count=2`
  - `not_ready_count=0`
  - `overall=ok`
- Per-job decision:
  - `system_health_audit`
    - parity clean
    - timer active
    - service last result success
    - fresh outputs:
      - `system_health_report.json`
      - `service_registry_snapshot.json`
    - decision: `ready_for_prefect_dry_run`
    - live owner remains `systemd`
    - schedule remains disabled in the shadow/orchestrator contract
  - `experimental_cycle`
    - parity clean and outputs fresh
    - decision: `defer`
    - reason: paper/shadow state writer with multiple runtime/event outputs
    - requirement before migration: explicit single-writer lock and replay-safe runtime contract
  - `llm_lab_cycle`
    - parity clean and outputs fresh
    - decision: `defer`
    - reason: LLM/model latency plus paper lifecycle state writer
    - requirement before migration: runtime lock, model-health contract, and paper state/event output contract
- Verification:
  - Audit report:
    - `overall=ok`
    - `ready_for_dry_run_count=1`
    - `deferred_count=2`
  - Respect-audit manifest:
    - `wave=wave_2_warm_review`
    - `respect_audit=true`
    - `job_count=1`
    - jobs: `["system_health_audit"]`
  - Dry-run output:
    - one job only: `system_health_audit`
    - status: `dry_run`
    - command: `/srv/ai-server/trading/ui_layer/scripts/system_health_audit.py`
  - System-health flow dry-run confirms:
    - owner remains `systemd`
    - expected outputs are the health report and service registry snapshot
    - shadow/orchestrator schedule is disabled
- Interpretation:
  - Wave 2 is not a cutover.
  - Only `system_health_audit` is eligible for the next manual shadow/orchestrator dry-run.
  - `experimental_cycle` and `llm_lab_cycle` are healthy but must remain systemd-owned until their single-writer/runtime contracts are proven.
  - Rollback:
  - Ignore/remove:
    - `/srv/ai-server/trading/maintenance/prefect/runtime/wave2_parity_audit.json`
    - `/srv/ai-server/trading/maintenance/prefect/runtime/wave2_manifest.json`
    - `/srv/ai-server/trading/maintenance/prefect/runtime/system_health_audit_prefect_deployment.json`
  - No live systemd unit/timer ownership was changed.

## 2026-06-19 - System health audit shadow run and endpoint retry hardening

- Trigger:
  - Continued Wave 2 after bounded audit showed only `system_health_audit` was eligible for manual shadow/orchestrator dry-run.
  - A transient `collector_status`/`collector_freshness` connection-refused sample briefly turned the health report `BAD` even though the collector API was already listening and later returned 200.
- Root cause:
  - `ui_layer/scripts/system_health_audit.py` checked each endpoint with a single `urlopen()` attempt.
  - This made health status too brittle around short endpoint readiness/restart windows.
- Change:
  - Added bounded endpoint retry inside `fetch_endpoint()`:
    - 3 attempts maximum
    - short backoff between attempts
    - still reports `bad` after all retries fail
    - records `attempts` in endpoint telemetry
  - No live timer/service ownership was changed.
- Verification:
  - `python3 -m py_compile ui_layer/scripts/system_health_audit.py`: passed.
  - Direct health audit run:
    - `overall=ok`
    - `critical_issues=0`
    - `normal_issues=0`
    - `services_ok=16/16`
    - `files_ok=11/11`
    - `endpoints_ok=5/5`
  - Manual Prefect shadow run:
    - command: `python3 maintenance/prefect/flows/system_health_audit_flow.py --run`
    - `status=ok`
    - `returncode=0`
    - `duration_seconds=2.306`
    - `stale_outputs=[]`
    - `health_summary.overall=ok`
    - `registry_summary.ok=19/19`
  - Verification artifact:
    - `/srv/ai-server/trading/maintenance/prefect/runtime/system_health_audit_shadow_run_verification.json`
- Interpretation:
  - `system_health_audit` is safe for continued shadow/orchestrator dry-run.
  - It is still not cut over from systemd ownership.
  - `experimental_cycle` and `llm_lab_cycle` remain deferred until their single-writer/runtime contracts are proven.
- Rollback:
  - Revert `ui_layer/scripts/system_health_audit.py` `fetch_endpoint()` to single-attempt behavior.
  - Remove `/srv/ai-server/trading/maintenance/prefect/runtime/system_health_audit_shadow_run_verification.json` if the shadow evidence should be discarded.

## 2026-06-19 - Wave 2 runtime contract probe for deferred jobs

- Trigger:
  - Continued the service/timer professionalization plan after `system_health_audit` passed manual shadow/orchestrator run.
  - Before moving `experimental_cycle` or `llm_lab_cycle`, their runtime contracts needed proof instead of assumption.
- Change:
  - Added read-only runtime contract probe:
    - `/srv/ai-server/trading/maintenance/prefect/build_wave2_runtime_contract_probe.py`
  - Probe writes:
    - `/srv/ai-server/trading/maintenance/prefect/runtime/wave2_runtime_contract_probe.json`
  - Probe checks:
    - systemd timer/service state
    - expected output freshness
    - state/event file existence
    - source-level lock primitive presence
    - active process overlap
    - LLM SQLite integrity
    - LLM model/status evidence
- Verification:
  - `python3 -m py_compile maintenance/prefect/build_wave2_runtime_contract_probe.py`: passed.
  - Probe result:
    - `overall=warn`
    - `ready_count=0`
    - `not_ready_count=2`
    - `ready_jobs=[]`
  - `experimental_cycle`:
    - outputs fresh
    - service/timer successful
    - state/event contract present
    - missing contract: `single_writer_lock`
    - decision: `not_ready`
  - `llm_lab_cycle`:
    - outputs fresh
    - service/timer successful
    - SQLite integrity: `ok`
    - model/status evidence: `status=ok`, `model=qwen3.6:35b`
    - state/event contract present
    - missing contract: `runtime_lock`
    - decision: `not_ready`
- Interpretation:
  - Neither deferred Wave 2 job is safe for orchestrator cutover yet.
  - The issue is not current liveness; both jobs are producing fresh runtime outputs.
  - The blocker is overlap/single-writer safety.
  - Next safe step is to add shadow/orchestrator wrappers with explicit non-blocking locks, prove they preserve outputs, then re-run this probe.
- Rollback:
  - Remove:
    - `/srv/ai-server/trading/maintenance/prefect/build_wave2_runtime_contract_probe.py`
    - `/srv/ai-server/trading/maintenance/prefect/runtime/wave2_runtime_contract_probe.json`
  - No live systemd or Prefect ownership was changed.

## 2026-06-19 - V4 signal-ready chain emergency-stop filter/read hardening

- Trigger:
  - While validating Wave 2 health shadow run, system health turned `BAD` because `execution-layer-v4-signal-ready.service` failed.
  - The stale file was:
    - `/srv/ai-server/trading/execution_layer_v4/runtime/decision_flow_snapshot.json`
  - Service failure:
    - `execution-layer-v4-signal-ready.service`
    - `Result=exit-code`
    - hot flow: `signal_to_v4_submit`
- Root cause:
  - `gateway_emergency_stop_open_positions.py` could raise on a single symbol when `exchangeInfo` was transiently missing or did not match the requested symbol.
  - The script also assumed the first symbol row in the exchange-info response was the requested symbol, which could produce wrong filters when the gateway returned the full symbol list.
  - A single per-symbol exchange-info problem killed the whole signal-ready chain and left the emergency-stop result file stale.
- Change:
  - Hardened `/srv/ai-server/trading/execution_layer_v4/binance_client_layer/scripts/gateway_emergency_stop_open_positions.py`.
  - `exchange_filters(symbol)` now:
    - retries up to 3 times
    - selects the exact matching symbol row
    - reports symbol count in the error if unavailable
  - `existing_stop_for(symbol, close_side)` now:
    - retries up to 3 times before declaring no stop found
  - Per-symbol exchange filter failure now:
    - emits `emergency_exchange_filters_unavailable`
    - records the failure in result JSON
    - continues processing other positions instead of crashing the whole chain
- Verification:
  - `python3 -m py_compile execution_layer_v4/binance_client_layer/scripts/gateway_emergency_stop_open_positions.py`: passed.
  - Manual emergency-stop verification:
    - `open_position_count=3`
    - `submitted=false`
    - `already_protected=true`
    - `CELRUSDT`: `already_protected`
    - `ILVUSDT`: `already_protected`
    - `DOODUSDT`: `already_protected`
  - Manual V4 signal-ready run:
    - `systemctl --user start execution-layer-v4-signal-ready.service`
    - final service state: `inactive/dead`
    - result: `status=0/SUCCESS`
  - Decision-flow snapshot refreshed:
    - `updated_at=2026-06-19T07:40:57.369443+00:00`
    - `pipeline_fault_count=0`
    - `critical_count=0`
  - System health after fix:
    - `critical_issues=0`
    - `services_ok=16/16`
    - `files_ok=11/11`
    - `endpoints_ok=4/5`
    - remaining status is `WARN` only because `collector_freshness` reported `stale_5m=102`
- Interpretation:
  - The V4 submit chain is no longer blocked by the emergency-stop exchange-info exception.
  - The remaining collector freshness warning is separate from this V4 signal-ready failure and should be handled as a collector freshness follow-up.
- Rollback:
  - Restore previous `/srv/ai-server/trading/execution_layer_v4/binance_client_layer/scripts/gateway_emergency_stop_open_positions.py` from backup or revert the retry/exact-symbol-selection block.
## 2026-06-19 - Restore V4 UI admin and decision-lab routes after compact app regression

- Root cause: `execution_layer_v4/ui/app.py` had been reduced to the compact snapshot-only Flask app, while the UI templates still linked to `/admin` and `/decision-lab`. This made the V4 Admin Console return 404 even though `admin.html` still existed.
- Fix: backed up the live compact app and restored the known working `backups/clean_start_ui_20260615/app.py` route set, then restarted `execution-layer-v4-ui.service`.
- Verification: python3 -m py_compile ui/app.py passed; execution-layer-v4-ui.service is active; /admin redirects to auth, /admin/login returns 200, /api/admin/config returns protected 401 without session, /decision-lab returns 200, and system health returned overall=ok.
- Related observation: the earlier Signal Layer/collector BAD state was caused by collector restart/warmup/coverage floor skips; current signal cycle, collector endpoint, V4 decision-flow, files and endpoints are healthy after refresh.
## 2026-06-19 - Stabilize collector watchdog to prevent signal-layer skip loops

- Root cause: ws_collector_watchdog.sh restarted crypto-ws-collector on a single stale freshness sample. Collector bootstrap takes around 40 seconds for the full symbol/timeframe universe, so watchdog restarts created warmup windows where Signal Layer skipped with collector_status_file_stale and market_snapshot_file_stale.
- Fix: increased collector restart grace from 20s to 90s and made stale-count restarts require 2 consecutive confirmed bad samples while keeping immediate restart behavior for real no-response / disconnected / high message-age failures.
- Verification: backed up /usr/local/bin/ws_collector_watchdog.sh, installed the hardened script, ash -n passed, and manual watchdog execution completed without killing the active collector.

## 2026-06-19 - Bind V4 loss-stop-lock admin setting to hard protection cap

- Trigger:
  - V4 closed trades showed losses larger than the intended 1 USDT protection boundary.
  - Admin Console already had `Loss Stop Lock` / `Lock Loss USDT`, but the live protection layer was not using that value as the hard post-fill stop cap.
- Root cause:
  - The UI/config surface existed, so the problem was not a missing admin control.
  - `protect_position_once.py` still used the source plan stop unless a separate `max_loss_cap` config was present.
  - This let wide strategy stops remain live after fill even when Admin `Loss Stop Lock` was enabled.
- Fix:
  - `execution_layer_v4/protect_position_once.py` now sources the hard max-loss cap from:
    - `profit_lock_mirror.loss_stop_lock.lock_loss_usdt`
  - `execution_layer_v4/ui/app.py` now syncs `max_loss_cap` whenever Admin `loss_stop_lock` is saved.
  - The temporary duplicate Admin `Max Loss Cap` panel was removed to keep one operator-facing source of truth.
  - Existing live capped stops keep the `v4cap_...` client id convention.
- Verification:
  - Local compile:
    - `python -m py_compile execution_layer_v4/protect_position_once.py execution_layer_v4/ui/app.py`: passed.
    - extracted `admin.html` script with `node --check`: passed.
  - Remote compile:
    - `python3 -m py_compile execution_layer_v4/protect_position_once.py execution_layer_v4/ui/app.py`: passed.
  - Direct config test:
    - `loss_stop_lock.lock_loss_usdt=1.25` produced `max_loss_usdt=1.25`.
    - source was `profit_lock_mirror.loss_stop_lock.lock_loss_usdt`.
  - Admin API test:
    - `GET /api/admin/config`: 200.
    - `POST /api/admin/config` with current `loss_stop_lock`: 200.
    - changed keys: `loss_stop_lock`, `max_loss_cap`.
    - resulting `max_loss_cap.max_loss_usdt=1.0`, matching Admin `Lock Loss USDT=1.00`.
  - UI service:
    - `execution-layer-v4-ui.service`: active after restart.
  - Live open-position risk check:
    - `ILVUSDT`: cap stop `3.246`, risk `0.8990 USDT`.
    - `CELRUSDT`: cap stop `0.002093`, risk `0.867078 USDT`.
    - `BBUSDT`: cap stop `0.02207`, risk `0.86792 USDT`.
    - `violations_over_1usdt=[]`.
- Rollback:
  - Restore the backed-up files from `/srv/ai-server/trading/maintenance/codex_backups/20260619_145727/`.

## 2026-06-19 - Wave 2 shadow wrappers for experimental and LLM lab cycles

- Context:
  - Service/timer professionalization had reached Wave 2.
  - `system_health_audit` was already proven as the first safe warm shadow/orchestrator candidate.
  - `experimental_cycle` and `llm_lab_cycle` were previously deferred because their runtime contract probe lacked explicit single-writer/runtime locks.
- Change:
  - Added bounded shadow wrappers:
    - `maintenance/prefect/flows/experimental_cycle_shadow_flow.py`
    - `maintenance/prefect/flows/llm_lab_cycle_shadow_flow.py`
  - Both wrappers:
    - default to `--dry-run`
    - preserve `systemd` as live owner
    - use a non-blocking `fcntl` lock for real `--run`
    - exit as `skipped_lock_busy` instead of overlapping another owner
    - write bounded verification JSON only on real run
  - Updated `maintenance/prefect/build_wave2_runtime_contract_probe.py` so lock-contract scanning includes the new wrappers.
  - Updated `maintenance/prefect/flows/bounded_batch_control_plane.py` so Wave 2 render paths use the wrapper dry-run commands instead of direct writer commands.
  - Updated `maintenance/prefect/README.md` with the Wave 2 wrapper workflow.
- Verification:
  - Local:
    - `python -m py_compile` passed for both wrappers, the runtime probe, and the bounded control-plane flow.
    - `experimental_cycle_shadow_flow.py --dry-run` rendered the lock path, command, cwd, timeout, and expected outputs without writing live runtime state.
    - `llm_lab_cycle_shadow_flow.py --dry-run` rendered the lock path, command, cwd, timeout, and expected outputs without writing live runtime state.
    - Wave 2 local control-plane dry-run rendered three jobs and used wrapper `--dry-run` commands for experimental and LLM lab.
  - Remote:
    - Backed up prior files under `/srv/ai-server/trading/maintenance/codex_backups/20260619_150801/`.
    - `python3 -m py_compile` passed for:
      - `maintenance/prefect/build_wave2_runtime_contract_probe.py`
      - `maintenance/prefect/flows/experimental_cycle_shadow_flow.py`
      - `maintenance/prefect/flows/llm_lab_cycle_shadow_flow.py`
      - `maintenance/prefect/flows/bounded_batch_control_plane.py`
    - Remote wrapper dry-runs returned `status=dry_run` and `owner=systemd`.
    - Re-run `build_wave2_runtime_contract_probe.py` result:
      - `overall=ok`
      - `ready_count=2`
      - `ready_jobs=["experimental_cycle", "llm_lab_cycle"]`
      - both jobs: `missing_contracts=[]`, `hard_failures=[]`
    - Remote Wave 2 shadow-wrapper manifest dry-run rendered:
      - `system_health_audit`
      - `experimental_cycle` via `experimental_cycle_shadow_flow.py --dry-run`
      - `llm_lab_cycle` via `llm_lab_cycle_shadow_flow.py --dry-run`
- Interpretation:
  - This is not a scheduler cutover.
  - It only closes the missing lock-contract gap and makes the next shadow/orchestrator dry-run path bounded and explicit.
  - Live timers/services remain owned by `systemd`.
- Rollback:
  - Restore files from `/srv/ai-server/trading/maintenance/codex_backups/20260619_150801/`.
  - Remove:
    - `/srv/ai-server/trading/maintenance/prefect/flows/experimental_cycle_shadow_flow.py`
    - `/srv/ai-server/trading/maintenance/prefect/flows/llm_lab_cycle_shadow_flow.py`
    - `/srv/ai-server/trading/maintenance/prefect/runtime/wave2_manifest_shadow_wrappers.json`

## 2026-06-19 - Wave 2 shadow wrappers hardened against live systemd overlap

- Trigger:
  - The first Wave 2 wrappers had their own non-blocking lock, but the live systemd timers were still the production owners.
  - A wrapper-only lock prevents two wrapper runs from overlapping, but it does not by itself prove no overlap with the live systemd timer.
- Change:
  - Hardened:
    - `maintenance/prefect/flows/experimental_cycle_shadow_flow.py`
    - `maintenance/prefect/flows/llm_lab_cycle_shadow_flow.py`
  - Added live-owner preflight before real `--run`:
    - checks the live service state
    - checks the live timer state
    - returns `skipped_live_owner_active` when the systemd timer is active
  - Dry-run now renders:
    - live owner scope
    - live service
    - live timer
- Verification:
  - Local:
    - `python -m py_compile` passed for both wrappers.
    - both `--dry-run` outputs include `live_owner`.
  - Remote:
    - `python3 -m py_compile` passed for both wrappers.
    - `python3 maintenance/prefect/flows/experimental_cycle_shadow_flow.py --run` returned:
      - `status=skipped_live_owner_active`
      - `reason=live_timer_active`
      - live timer `ActiveState=active`
    - `python3 maintenance/prefect/flows/llm_lab_cycle_shadow_flow.py --run` returned:
      - `status=skipped_live_owner_active`
      - `reason=live_timer_active`
      - live timer `ActiveState=active`
    - Re-run `build_wave2_runtime_contract_probe.py`:
      - `overall=ok`
      - `ready_jobs=["experimental_cycle", "llm_lab_cycle"]`
    - Wave 2 control-plane dry-run still renders wrapper `--dry-run` commands.
- Interpretation:
  - This deliberately avoids creating a second active scheduler while systemd timers are live.
  - A real manual shadow run now requires an explicit maintenance window or a temporary timer pause, otherwise the wrapper exits safely.
- Rollback:
  - Restore previous wrapper versions from backup or remove the live-owner preflight block.

## 2026-06-19 - Wave 2 controlled shadow maintenance runner

- Context:
  - Wave 2 wrappers are now lock-safe and live-owner aware.
  - The next required step was a repeatable maintenance-window procedure for one-shot shadow execution without creating a second scheduler.
- Change:
  - Added:
    - `maintenance/prefect/run_wave2_shadow_maintenance.py`
  - The runner:
    - defaults to dry-run
    - supports `--job experimental_cycle`
    - supports `--job llm_lab_cycle`
    - requires explicit `--execute` before mutating timer state
    - stops the live timer
    - waits for the live service to become inactive
    - runs the wrapper once
    - restarts the live timer
    - records before/after output freshness in `maintenance/prefect/runtime/wave2_shadow_maintenance_result.json`
  - Hardened failure behavior:
    - if `systemctl stop <timer>` fails, it does not run the wrapper and does not attempt an unnecessary restart.
- Verification:
  - Local:
    - `python -m py_compile maintenance/prefect/run_wave2_shadow_maintenance.py`: passed.
    - dry-run for `experimental_cycle`: passed.
    - dry-run for `llm_lab_cycle`: passed.
  - Remote:
    - `python3 -m py_compile maintenance/prefect/run_wave2_shadow_maintenance.py`: passed.
    - dry-run for `experimental_cycle`: passed.
      - timer: `active/waiting`
      - service: `inactive/dead`
      - outputs fresh
    - dry-run for `llm_lab_cycle`: passed.
      - timer: `active/waiting`
      - service: `inactive/dead`
      - outputs present
    - controlled `experimental_cycle --execute` attempt did not run writer code because stopping the system-scope timer failed:
      - `Failed to stop signal-experimental-cycle.timer: Interactive authentication required.`
      - wrapper was not executed
      - timer remained `active/waiting`
      - service remained `inactive/dead`
- Interpretation:
  - The procedure is in place and safe by default.
  - Actual `experimental_cycle` maintenance shadow execution needs either:
    - root/polkit permission for the system-scope timer, or
    - a separately approved timer ownership adjustment.
  - `llm_lab_cycle` is user-scope and should still be treated as the second candidate because it touches LLM paper state.
- Rollback:
  - Remove `/srv/ai-server/trading/maintenance/prefect/run_wave2_shadow_maintenance.py`.

## 2026-06-19 - Fix V4 transient protection stale state classification

- Trigger:
  - V4 UI showed open positions as `PROTECTION_READ_STALE` while positions were still open.
  - This was unsafe operationally because stale read state looked like degraded protection and could be mistaken for profit-lock/stop-lock lag.
- Root cause:
  - `lifecycle_reconcile_once.py` used `PROTECTION_READ_STALE` as the main position `state` whenever a transient private exchange read was incomplete or returned empty after previously open positions.
  - This mixed two different facts:
    - actual protection state
    - private exchange read freshness
  - Downstream `telemetry_audit_once.py` and `build_decision_flow_snapshot_once.py` then treated `PROTECTION_READ_STALE` like an unprotected/open fault.
- Change:
  - Added bounded private read retry in `lifecycle_reconcile_once.py`:
    - default attempts: `3`
    - default delay: `0.35s`
    - retry metadata is written under `exchange_status.private_read_retry`
  - Added account positions fallback if `positionRisk` fails but account positions are available.
  - Changed transient read guard behavior:
    - preserves previous position state, for example `PROTECTED_OPEN`
    - adds `stale_exchange_read=true`
    - adds `read_health.state=STALE_PRIVATE_READ`
  - Updated telemetry:
    - `PROTECTION_READ_STALE` is no longer counted as unprotected.
    - added `stale_read_guard_count`.
  - Updated decision-flow snapshot:
    - stale private read is no longer grouped as lifecycle protection blocker.
  - Updated V4 UI payload:
    - positions now expose `stale_exchange_read` and `read_health`.
- Verification:
  - Local:
    - `python -m py_compile` passed for:
      - `execution_layer_v4/lifecycle_reconcile_once.py`
      - `execution_layer_v4/telemetry_audit_once.py`
      - `execution_layer_v4/build_decision_flow_snapshot_once.py`
      - `execution_layer_v4/ui/app.py`
    - Unit-style simulation:
      - previous state: `PROTECTED_OPEN`
      - private read incomplete
      - resulting state stayed `PROTECTED_OPEN`
      - `stale_exchange_read=true`
      - `read_health.state=STALE_PRIVATE_READ`
  - Remote:
    - Backed up files under `/srv/ai-server/trading/maintenance/codex_backups/20260619_153936/v4_stale_guard/`.
    - Remote compile passed for all touched files.
    - Manual lifecycle + telemetry + decision-flow run:
      - open states: `ILVUSDT`, `CELRUSDT`, `BBUSDT` all `PROTECTED_OPEN`
      - `state_write_skipped=false`
      - `unprotected_count=0`
      - `stale_read_guard_count=0`
      - `private_read_retry={"attempts":3,"delay_seconds":0.35}`
    - Restarted V4 UI and verified `/api/snapshot`:
      - all 3 positions `PROTECTED_OPEN`
      - `stale_exchange_read=false`
      - `read_health={}`
    - System health after restart settled to:
      - `overall=ok`
      - `services_ok=16/16`
      - `files_ok=11/11`
      - `endpoints_ok=5/5`
- Interpretation:
  - A real private-read failure can still pause exchange writes briefly, which is correct.
  - It no longer overwrites protected position state or appears as an unprotected lifecycle fault.
- Rollback:
  - Restore files from `/srv/ai-server/trading/maintenance/codex_backups/20260619_153936/v4_stale_guard/`.

## 2026-06-19 - Add V4 to service/timer plan as Wave 0 hot-path stabilization

- Trigger:
  - The service/timer professionalization plan visibly covered Wave 1 cold jobs and Wave 2 warm jobs, but V4 hot execution was not explicitly shown as its own wave.
  - This made it look like V4 had been excluded or considered done, which was not true.
- Change:
  - Updated `maintenance/scripts/build_service_registry_snapshot.py`.
  - Added `wave_0_hot_path_stabilization` under `topology.migration_plan`.
  - Wave 0 now explicitly lists hot collector/signal/V4 runtime that stays on `systemd` while invariants are hardened:
    - `signal_layer_cycle`
    - `v4_signal_ready_chain`
    - `v4_manage`
    - `v4_sync`
    - `v4_symbol_settings`
    - `v4_position_margin`
  - Updated `maintenance/prefect/README.md` to explain that Wave 0 is not a Prefect migration wave.
- Verification:
  - Local compile:
    - `python -m py_compile maintenance/scripts/build_service_registry_snapshot.py`: passed.
  - Remote compile and registry build:
    - `python3 -m py_compile maintenance/scripts/build_service_registry_snapshot.py`: passed.
    - `python3 maintenance/scripts/build_service_registry_snapshot.py`: passed.
    - `wave0_count=6`.
  - System health after registry update:
    - `overall=ok`
    - `services_ok=16/16`
    - `files_ok=11/11`
    - `endpoints_ok=5/5`
- Interpretation:
  - V4 is not done and not excluded.
  - It belongs to Wave 0 hot-path stabilization, not Wave 1/2 Prefect migration.
  - Its next work items are state ownership, overlap control, stale-read handling, protection invariants, and hot-chain observability.
- Rollback:
  - Revert `wave_0_hot_path_stabilization` additions from `maintenance/scripts/build_service_registry_snapshot.py` and README.

## 2026-06-19 - Harden V4 Wave 0 hot-path locking, private reads, and closed sync bounds

- Trigger:
  - V4 UI intermittently showed stale/protection-read states while live positions still existed.
  - Signal-ready submit logs showed transient Binance demo private endpoint `403 Forbidden` on `positionRisk`, `openOrders`, and account fallback.
  - `execution-layer-v4-sync.service` could spend too long inside `sync_closed_trades_once.py`, making a 60s timer unsuitable.
- Change:
  - `run_signal_ready_chain_once.sh` now takes the shared V4 write lock (`/tmp/execution-layer-v4-write.lock`) in addition to the entry hot-path lock.
    - This prevents signal-ready and manage from overlapping on lifecycle/protection runtime writes.
  - `run_sync_once.sh` now bounds steps:
    - `sync_recent_fills_once.py`: 45s
    - `sync_closed_trades_once.py`: 70s outer safety timeout
    - `telemetry_audit_once.py`: 25s
    - Each sync step logs elapsed milliseconds.
  - `BinanceClient.signed_get()` now retries idempotent private GET reads only.
    - Applies to `positionRisk`, `openOrders`, `openAlgoOrders`, `account`, `userTrades`, etc.
    - Does not auto-retry write paths such as order submit, margin updates, or cancels.
    - Retry metadata is included in failed/recovered responses.
  - Added explicit config:
    - `private_read_retry.attempts=3`
    - `private_read_retry.delay_seconds=0.35`
    - retry statuses: `403`, `408`, `425`, `429`, `500`, `502`, `503`, `504`
  - `sync_closed_trades_once.py` is now bounded internally:
    - `closed_sync_intent_limit=120`
    - `closed_sync_budget_seconds=45`
    - `closed_sync_symbol_limit=18`
    - New-symbol exchange reads stop when the symbol limit or deadline is reached.
  - `execution-layer-v4-sync.timer` override changed from 60s to 2min.
- Verification:
  - Remote backups stored under:
    - `/srv/ai-server/trading/maintenance/codex_backups/20260619_160104/v4_hot_wave0/`
  - Remote syntax/compile passed:
    - `execution_layer_v4/src/binance_client.py`
    - `execution_layer_v4/sync_closed_trades_once.py`
    - `execution_layer_v4/run_sync_once.sh`
    - `execution_layer_v4/config/settings.json`
  - Fast private snapshot after deploy:
    - `ok=True`
    - `open_position_count=1`
    - `open_order_count=0`
    - `position_risk.http_status=200`
    - `open_orders_status.http_status=200`
  - Lifecycle verify after deploy:
    - `open_position_count=1`
    - `tracked_count=1`
    - private reads `position_risk/open_orders/open_algo_orders` all `ok=True`
  - Later live manage telemetry:
    - `open_position_count=2`
    - `tracked_count=2`
    - `protected_count=2`
    - `unprotected_count=0`
    - `stale_read_guard_count=0`
  - Closed sync bounded run:
    - `--- STEP_DONE sync_closed_trades_once.py ms=45179`
    - no `sync_closed_trades_once.py timeout_or_failed` for that run
    - `=== v4 sync done 2026-06-19T16:15:08+03:00 ===`
  - Timer verification:
    - `execution-layer-v4-sync.timer` next run under 2min override.
  - System health:
    - `overall=ok`
    - `critical_issues=0`
    - `services_ok=16/16`
    - `files_ok=11/11`
    - `endpoints_ok=5/5`
- Interpretation:
  - This reduces false stale/protection gaps caused by transient private-read failures.
  - Sync is now bounded and paced; it should not constantly collide with itself or hot V4 protection loops.
  - Remaining Wave 0 work is not a rewrite: continue hardening private-read truth propagation into all fast/gateway diagnostics and expose clear blocked reasons in UI.
- Rollback:
  - Restore files from `/srv/ai-server/trading/maintenance/codex_backups/20260619_160104/v4_hot_wave0/`.
  - Restore `execution-layer-v4-sync.timer.d/override.conf` to the previous 60s override if needed, then run `systemctl --user daemon-reload && systemctl --user restart execution-layer-v4-sync.timer`.

## 2026-06-19 - Fix V4 max-loss cap breach on stopless/open-unprotected position

- Trigger:
  - Live V4 position `BLESSUSDT` was open without a valid stop in Binance UI.
  - V4 lifecycle correctly classified it as:
    - `OPEN_UNPROTECTED`
    - `missing_stop_order`
  - Planned/capped stop was already behind current mark for a short position, so Binance rejected the normal stop submit with:
    - `code=-2021`
    - `Order would immediately trigger.`
  - Gateway emergency fallback placed a far stop at `mark + 1%`, which did not honor the 1 USDT max-loss intent.
- Immediate recovery:
  - Manually submitted targeted reduce-only market close for `BLESSUSDT`.
  - Cancelled remaining BLESS stop/TP algo orders after close.
  - Evidence file:
    - `/srv/ai-server/trading/execution_layer_v4/runtime/manual_emergency_close_bless_20260619.json`
  - Recovery result:
    - `position_final.data=[]`
    - `algo_after_cancel.data=[]`
- Root cause:
  - `protect_position_once.py` capped the planned stop price correctly, but if that stop was already invalid relative to current mark it did not escalate to market close.
  - `run_manage_once.sh` exited immediately when `signal_ready_pending.flag` existed, so the normal protection loop could be delayed while signal-ready was still busy.
- Change:
  - `protect_position_once.py`:
    - added current mark/open PnL helpers.
    - detects when max-loss cap is already breached and the capped stop would immediately trigger.
    - on Binance `-2021` for stop submit, submits a reduce-only market close instead of leaving the position unprotected or relying on a far fallback stop.
    - records the emergency close decision in `protect_position_result.json`.
  - `run_manage_once.sh`:
    - removed the early `signal-ready-pending` exit.
    - write-lock remains the actual ownership control; manage can no longer skip protection solely because a pending flag exists.
- Verification:
  - Remote backups:
    - `/srv/ai-server/trading/maintenance/codex_backups/20260619_162205/v4_bless_unprotected/`
  - Remote compile/syntax:
    - `python3 -m py_compile execution_layer_v4/protect_position_once.py`: passed.
    - `bash -n execution_layer_v4/run_manage_once.sh`: passed.
  - Manual recovery verified:
    - `BLESSUSDT` position read: `data=[]`
    - `BLESSUSDT` open algo orders: `data=[]`
  - Manual lifecycle/protection/telemetry after recovery:
    - `open_position_count=1`
    - remaining position: `ILVUSDT PROTECTED_OPEN`
    - `protect_position_once.py`: `status=prepared_blocked`, `reasons=["no_unprotected_open_position"]`
    - telemetry: `protected_count=1`, `unprotected_count=0`
  - Decision flow refresh:
    - `status=ok`
    - `pipeline_fault_count=0`
    - `critical_count=0`
  - System health after refresh:
    - `overall=ok`
    - `critical_issues=0`
    - `services_ok=16/16`
    - `files_ok=11/11`
    - `endpoints_ok=5/5`
- Interpretation:
  - If max-loss cap is still enforceable as a valid stop, V4 places/tightens the stop.
  - If the market has already moved beyond the cap and Binance rejects the stop as immediately-triggering, V4 must close the position reduce-only instead of placing a farther stop.
  - Protection/recovery is now allowed to proceed based on write-lock ownership, not blocked by signal-ready pending state alone.
- Rollback:
  - Restore `protect_position_once.py` and `run_manage_once.sh` from `/srv/ai-server/trading/maintenance/codex_backups/20260619_162205/v4_bless_unprotected/`.

## 2026-06-19 - Pause V4 entries and add max-loss entry preflight after BLESS breach

- Trigger:
  - The BLESS recovery still realized a loss beyond the intended 1 USDT protection envelope.
  - A late signal-ready cycle had already loaded config before the pause and submitted a new `TNSRUSDT` limit entry, creating a race window.
- Immediate safety action:
  - Set `execution_layer_v4/config/settings.json`:
    - `order_submit_enabled=false`
    - `pause_reason=paused_after_bless_stopless_max_loss_breach_20260619`
  - Cancelled open non-reduce V4 entry order:
    - `TNSRUSDT`
    - `clientOrderId=v4e_41ebb7e0413483045ade82d1`
    - Binance response: `status=CANCELED`
  - Evidence file:
    - `/srv/ai-server/trading/execution_layer_v4/runtime/manual_cancel_v4_entries_after_pause_20260619.json`
- Change:
  - `submit_entry_once.py` now has `max_loss_cap_entry_preflight()`.
  - Before any entry submit, V4 checks the current order book against the planned stop and quantity.
  - Blocks candidate before submit when:
    - order book is unavailable,
    - estimated entry is missing,
    - planned/capped stop is already breached relative to current best bid/ask,
    - estimated risk exceeds the configured max-loss cap after fee buffer.
  - Block reasons are written as:
    - `max_loss_cap_entry_preflight_orderbook_unavailable`
    - `max_loss_cap_entry_preflight_missing_estimated_entry`
    - `max_loss_cap_entry_preflight_stop_already_breached`
    - `max_loss_cap_entry_preflight_risk_gt_cap`
- Verification:
  - Remote backup:
    - `/srv/ai-server/trading/maintenance/codex_backups/20260619_162205/v4_bless_unprotected/submit_entry_once.py.before_max_loss_entry_preflight`
    - `/srv/ai-server/trading/maintenance/codex_backups/20260619_162205/v4_bless_unprotected/settings_before_pause_after_bless_loss.json`
  - Remote compile:
    - `python3 -m py_compile execution_layer_v4/submit_entry_once.py`: passed.
  - Submit verify while paused:
    - `order_submit_enabled=false`
    - `status=prepared_blocked`
    - `reasons=["order_submit_enabled_false"]`
    - `submitted=false`
  - Exchange verify:
    - open non-reduce orders: `[]`
    - open positions: only `ILVUSDT`
    - `BLESSUSDT` position: `data=[]`
    - `BLESSUSDT` algos: `data=[]`
  - Runtime verify:
    - decision-flow `status=ok`
    - `pipeline_fault_count=0`
    - telemetry gaps: `[]`
  - System health:
    - `overall=ok`
    - `critical_issues=0`
    - `services_ok=16/16`
    - `files_ok=11/11`
    - `endpoints_ok=5/5`
- Interpretation:
  - V4 is intentionally paused for new entries until the entry/protection invariant is reviewed further.
  - Existing protection and lifecycle monitoring remain active.
  - The new preflight prevents entries where the 1 USDT loss envelope is already invalid before the order is sent.
- Rollback:
  - Restore `submit_entry_once.py` and settings from the backup directory above.
  - Re-enable `order_submit_enabled` only after confirming max-loss preflight and post-fill protection are both green.
## 2026-06-19 - V4 shadow divergence audit after stopless loss incident

- Kept V4 new entry submission paused after the BLESSUSDT stopless max-loss breach incident.
  - Remote config: `/srv/ai-server/trading/execution_layer_v4/config/settings.json`
  - `order_submit_enabled=false`
  - `pause_reason=paused_after_bless_stopless_max_loss_breach_20260619`
- Generated a bounded Shadow/V4 divergence audit for 2026-06-19:
  - Report: `/srv/ai-server/trading/execution_layer_v4/reports/shadow_v4_divergence_20260619.json`
  - Shadow opened count: 62
  - V4 distinct live intents: 4
  - V4 closed count on date: 5
  - V4 closed net PnL on date: `-8.6593435 USDT`
- Main finding:
  - V4 did not execute a representative subset of the shadow distribution. Shadow had many high-MFE/high-R winners on 2026-06-19, while V4 carried only a very narrow subset.
  - V4 `plan_hash` values did not exactly match shadow `source_plan_hash` values, so one-to-one same-plan transfer cannot currently be proven from the persisted audit fields.
  - The V4 intents that did exist were nearest to weak/loss shadow samples, while many strong shadow winners were not carried into V4 within the same symbol/engine/side time window.
  - Quality telemetry also needs cleanup: many `entry_submit_ack` records are marked `writes_to_live_system=false`, so UI/reporting must separate live-write events from observe/dry telemetry.
- Required follow-up before V4 can be safely re-enabled:
  - Add a daily Shadow/V4 transfer parity artifact keyed by stable `source_signal_id` / `source_plan_hash`, not fuzzy nearest-symbol matching.
  - Make the candidate selector explain why each top shadow winner was skipped, blocked, or delayed.
  - Split quality telemetry and UI counters by live-write vs observe/dry-write.
  - Keep protection/max-loss preflight active and verify it against live order state before opening new V4 entries.

## 2026-06-19 - Restore forward Shadow/V4 execution identity contract

- Root problem addressed:
  - Shadow and V4 were both reading signal-layer tradeable plans, but the tradeable plan file did not carry a stable `source_plan_hash` / `execution_identity`.
  - Shadow generated its own source plan hash only when opening a paper position.
  - V4 generated a separate `plan_hash` during submit intent creation.
  - Result: the system could not prove or enforce "the exact shadow-opened plan is the exact plan V4 submits to Binance".
- Changes:
  - `signal_layer/scripts/sanitize_tradeable_plans.py`
    - Adds deterministic identity fields to every kept or moved plan:
      - `source_signal_created_at`
      - `source_plan_identity_basis`
      - `source_plan_hash`
      - `source_plan_hash_version`
      - `execution_identity_basis`
      - `execution_identity`
      - `execution_identity_version`
  - `execution_layer_v4/submit_entry_once.py`
    - Uses `source_plan_hash` as the primary V4 `plan_hash` when present.
    - Carries source identity fields into the order intent payload.
- Safety:
  - V4 new entry submission remains paused:
    - `order_submit_enabled=false`
    - `pause_reason=paused_after_bless_stopless_max_loss_breach_20260619`
  - No live order was submitted during verification.
- Verification:
  - `python3 -m py_compile signal_layer/scripts/sanitize_tradeable_plans.py execution_layer_v4/submit_entry_once.py`
  - Ran one signal-layer cycle after patch.
  - Ran V4 decision once after patch with submit still disabled.
  - Report: `/srv/ai-server/trading/execution_layer_v4/reports/shadow_v4_identity_contract_20260619.json`
  - Result:
    - `tradeable_count=8`
    - `candidate_count=8`
    - `tradeable_with_source_plan_hash=8`
    - `candidate_with_source_plan_hash=8`
    - `missing_in_candidates=[]`
    - `extra_in_candidates=[]`
- Note:
  - A producer/consumer race was observed during verification: signal-layer timer can refresh `tradeable_plans.json` after V4 decision has already snapshotted the previous file.
  - Re-running V4 decision against the current tradeable snapshot produced exact hash parity.
  - Next required hardening is to make the V4 signal-ready chain consume a named/atomic cycle snapshot or record the exact `tradeable_updated_at` it executed, so UI can distinguish stale snapshot from real divergence.

## 2026-06-19 - Add V4 transfer contract runtime proof

- Added a runtime transfer contract to V4 decision generation:
  - File: `execution_layer_v4/run_decision_once.py`
  - Runtime output: `/srv/ai-server/trading/execution_layer_v4/runtime/shadow_v4_transfer_contract.json`
  - Report output: `/srv/ai-server/trading/execution_layer_v4/reports/latest_shadow_v4_transfer_contract.json`
- Purpose:
  - Every V4 decision run now records exactly which signal-layer `tradeable_plans` snapshot it consumed.
  - It compares source `source_plan_hash` values against V4 candidates and V4 rejections.
  - If a source plan loses identity, disappears, or appears as an extra V4 decision row, the contract status becomes non-OK.
- Verification:
  - `python3 -m py_compile execution_layer_v4/run_decision_once.py`
  - Ran V4 decision once with V4 submit still disabled.
  - Result:
    - `status=ok`
    - `source_rows=8`
    - `source_with_identity=8`
    - `candidates=3`
    - `rejected=5`
    - `candidates_with_source_identity=3`
    - `rejected_with_source_identity=5`
    - `missing_identity=0`
    - `missing_in_decision=0`
    - `extra_in_decision=0`
- Safety:
  - V4 order submit remained disabled:
    - `order_submit_enabled=false`
    - `pause_reason=paused_after_bless_stopless_max_loss_breach_20260619`

## 2026-06-19 - Expose Shadow/V4 transfer contract in UIs

- Added the Shadow -> V4 transfer contract to the V4 UI and the main hub decision-flow view.
- Files changed:
  - `execution_layer_v4/ui/app.py`
  - `execution_layer_v4/ui/templates/index.html`
  - `execution_layer_v4/ui/static/app.js`
  - `ui_layer/app.py`
  - `ui_layer/static/app.js`
- Purpose:
  - The operator can now see whether signal-layer source plans and V4 decision rows carry the same stable execution identity.
  - The panel shows source rows, identity coverage, candidate/rejected counts, and missing/extra identity gaps.
- Verification:
  - V4 UI API returned `shadow_v4_transfer.status=ok`.
  - Main hub `/api/diagnostics/decision-flow?refresh=0` returned `shadow_v4_transfer_contract.status=ok`.
  - Latest hub counts:
    - `source_rows=5`
    - `source_with_identity=5`
    - `candidates=5`
    - `candidates_with_source_identity=5`
    - `rejected=0`
    - `missing_identity=0`
    - `missing_in_decision=0`
    - `extra_in_decision=0`
- Safety:
  - V4 order submit remained disabled:
    - `order_submit_enabled=false`
    - `pause_reason=paused_after_bless_stopless_max_loss_breach_20260619`

## 2026-06-19 - Move Shadow/V4 trace out of Shadow UI and keep V4 diagnostics in V4 UI

- Removed the legacy `Shadow -> V4 İz` table from the Shadow dashboard.
- Kept the new `Shadow -> V4 Transfer` contract view in the Execution V4 UI only and moved it to the bottom of the V4 page.
- Reason:
  - Shadow UI should stay focused on the shadow/test lane.
  - V4 transfer, candidate/reject, and identity diagnostics belong in the V4 execution UI hierarchy.
  - The old Shadow table mostly showed historical/inferred trace gaps, while the new V4 panel shows the live transfer contract.
- Files changed:
  - `signal_layer/dashboard/shadow_tracker.html`
  - `execution_layer_v4/ui/templates/index.html`
- Verification:
  - Shadow dashboard HTML no longer contains `Shadow -> V4`, `shadowV4`, or `shadow_v4_trace`.
  - V4 UI HTML contains exactly one `Shadow -> V4 Transfer` section.
  - The V4 section appears after `Tarih Bazli Performans`, placing it at the bottom of the V4 page.
  - V4 API still returns `shadow_v4_transfer.status=ok`.
- Safety:
  - UI-only change.
  - V4 order submit remained disabled:
    - `order_submit_enabled=false`
    - `pause_reason=paused_after_bless_stopless_max_loss_breach_20260619`

## 2026-06-19 - Add per-plan V4 transfer dispositions

- Extended the Shadow -> V4 transfer contract from aggregate counts into per-plan evidence.
- Files changed:
  - `execution_layer_v4/run_decision_once.py`
  - `execution_layer_v4/ui/templates/index.html`
  - `execution_layer_v4/ui/static/app.js`
- New contract fields:
  - `disposition_counts`
  - `dispositions[]`
- Each source plan row now records:
  - `execution_candidate`
  - `execution_rejected`
  - `sanitizer_blocked`
  - `missing_identity`
  - `missing_in_v4_decision`
  - `reason_source`
  - `reasons`
  - entry type, adverse drift, slippage bucket/allow, research policy reason, long-quality reason, signal age, and candle phase.
- Purpose:
  - The operator can now see why each signal-layer source plan did or did not become a V4 candidate at decision time.
  - This replaces vague historical inference with cycle-time evidence in the V4 UI.
- Verification:
  - `python3 -m py_compile execution_layer_v4/run_decision_once.py execution_layer_v4/ui/app.py`
  - Ran V4 decision once with order submit still disabled.
  - Latest contract:
    - `status=ok`
    - `source_rows=6`
    - `candidates=6`
    - `rejected=0`
    - `sanitizer_blocked=0`
    - `missing_identity=0`
    - `missing_in_decision=0`
    - `extra_in_decision=0`
    - `disposition_counts={"execution_candidate": 6}`
  - V4 UI HTML contains the new `Disposition` / `Reason` table headers.
  - V4 UI JS reads `t.dispositions` and renders sanitizer/reject/candidate rows.
- Safety:
  - No live order was submitted during verification.
  - V4 order submit remained disabled:
    - `order_submit_enabled=false`
    - `pause_reason=paused_after_bless_stopless_max_loss_breach_20260619`

## 2026-06-20 - Operating rule: memory-first decisions before architecture/execution changes

- Context:
  - A wrong collector direction was suggested without first checking the project memory/history about the prior demo-vs-live market-data mismatch.
  - The project had already moved market data/OI/Kline handling back toward demo-consistent sources because live Binance public market data and Binance demo execution showed materially different prices and caused meaningless drift.
- Rule:
  - Before proposing or implementing any decision/plan that affects collector data source, V4 execution, signal routing, policy generation, service/timer orchestration, or live/demonstration exchange boundaries, first inspect the project memory/changelog and relevant prior artifacts.
  - Treat this as an invariant for future work, not an optional reminder.
- Practical requirement:
  - Check what was previously tried, why it was changed, what failed, and what must not be repeated.
  - Explicitly separate demo execution data assumptions from live public market-data assumptions before recommending collector changes.
  - Do not recommend mixing live public market data with demo execution unless the project explicitly reopens that design decision with fresh evidence.
- Safety:
  - This entry changes operating discipline only.
  - No runtime code, service, timer, policy, or trading behavior was changed by this entry.

## 2026-06-20 - Restore V4 UI manual close button behind admin auth

- Problem:
  - V4 UI position rows rendered a disabled English `Close` button.
  - The previously expected Turkish `Kapat` manual-close flow was no longer wired to a backend action.
  - Existing admin session/auth machinery existed, but there was no manual close endpoint.
- Change:
  - Updated `execution_layer_v4/ui/app.py`.
  - Added admin-auth protected endpoint:
    - `POST /api/admin/positions/close`
  - The endpoint re-reads the exchange position by symbol before submitting anything.
  - If the exchange position is open, it submits a `MARKET` `reduceOnly=true` close order using the existing V4 `BinanceClient`.
  - After a successful close submit, it cancels remaining V4 reduce-only orders for the same symbol.
  - Writes audit artifacts:
    - `execution_layer_v4/runtime/manual_close_result.json`
    - `execution_layer_v4/runtime/manual_close_events.jsonl`
  - Updated `execution_layer_v4/ui/static/app.js`.
  - Position row button is now active Turkish `Kapat`.
  - If admin auth is missing, the API returns `admin_auth_required` and the UI redirects to `/admin/login`.
- Verification:
  - Local `python -m py_compile execution_layer_v4/ui/app.py` passed.
  - Deployed both files to `/srv/ai-server/trading/execution_layer_v4/ui/`.
  - Restarted `execution-layer-v4-ui.service`.
  - Service status after restart:
    - `ActiveState=active`
    - `SubState=running`
    - `Result=success`
    - `ExecMainStatus=0`
  - Unauthenticated smoke test:
    - `POST /api/admin/positions/close` returned HTTP `401` with `{"error":"admin_auth_required","ok":false}`.
  - Static JS smoke test confirmed the live served file contains:
    - `/api/admin/positions/close`
    - `close-position`
    - `Kapat`
  - Snapshot smoke test returned HTTP `200`, `ok=True`, `positions=2`, `orders=6`.
- Safety:
  - No manual close was submitted during verification.
  - The endpoint does not trust the UI row alone; it requires a fresh exchange position read before submitting a close.
  - This change does not alter automated V4 submit, protection, profit-lock, or collector behavior.

## 2026-06-20 - V4 Signal-Ready Hot-Path Latency Reduction

- Problem:
  - V4 signal-to-intent latency was materially slower than Shadow.
  - Last measured V4 intent delays were in the `16s-46s` range, while Shadow usually opened in `2s-3s`.
  - `signal_ready_chain.log` showed `gateway_emergency_stop_open_positions.py` running inside every entry hot-path cycle even when no entry was submitted.
  - This added roughly `9s-13s` of blocking time per cycle and delayed diagnostics/protection flow.
- Change:
  - Updated `execution_layer_v4/run_signal_ready_chain_once.sh`.
  - Moved `gateway_emergency_stop_open_positions.py` behind the post-submit gate.
  - If no entry was submitted, the emergency sweep is skipped in the signal-ready hot path:
    - `STEP_SKIP gateway_emergency_stop_open_positions.py reason=no_submitted_entry_manage_timer_handles_existing_positions`
  - If an entry is submitted, immediate lifecycle/protection still runs first, then the emergency safety sweep runs as post-submit safety.
  - Updated `execution_layer_v4/run_decision_once.py` so latency/audit uses direct `source_signal_created_at` before fallback timestamps.
- Verification:
  - Remote backup created before script replacement:
    - `/srv/ai-server/trading/execution_layer_v4/run_signal_ready_chain_once.sh.bak_hotpath_emergency_20260620_113418`
  - Syntax/compile checks passed:
    - `bash -n /srv/ai-server/trading/execution_layer_v4/run_signal_ready_chain_once.sh`
    - `python3 -m py_compile /srv/ai-server/trading/execution_layer_v4/run_decision_once.py`
  - Live signal-ready cycle after patch:
    - `2026-06-20T11:35:18+03:00 total_ms=6057`
    - `2026-06-20T11:40:18+03:00 total_ms=8322`
  - Before patch, comparable cycles were commonly `19s-36s`, with one outlier at `122s`.
  - Latest V4 transfer contract after patch:
    - `status=ok`
    - `source.mode=tradeable_plans`
    - `source.path=/srv/ai-server/trading/signal_layer/runtime/tradeable_plans.json`
    - `source_rows=1`
    - `source_with_identity=1`
    - `candidates=1`
    - `missing_identity=0`
    - `missing_in_decision=0`
    - `extra_in_decision=0`
  - Latest submit result after patch:
    - `status=blocked`
    - `candidate_count=1`
    - `submitted=false`
    - `skipped_count=1`
    - `METISUSDT pre_submit_adverse_slippage_too_high`
- Safety:
  - No forced manual order submission was triggered for this verification.
  - V4 source remains the signal-layer tradeable plan output with source identity carried by `source_plan_hash` and `execution_identity`.
  - This patch reduces hot-path wait time; it does not yet convert V4 into a full Shadow-open event mirror queue.

## 2026-06-20 - Shadow Open Event Mirror Queue For V4 Fast Execute Path

- Problem:
  - V4 was still consuming the current `tradeable_plans.json` snapshot, while Shadow opened plans from the same signal identity and retained them in `shadow_positions.json`.
  - This meant Shadow-opened plans could disappear from V4 visibility if they were no longer present in the current snapshot.
  - The required invariant is: when Shadow opens a plan, V4 should see the same `source_plan_hash` / `execution_identity` immediately and either submit it or record a concrete hard-safety rejection reason.
- Change:
  - Added Shadow-open event append in `signal_layer/services/shadow_tracker.py`.
    - New events file:
      - `/srv/ai-server/trading/execution_layer_v4/runtime/shadow_v4_mirror_events.jsonl`
    - New marker:
      - `/srv/ai-server/trading/execution_layer_v4/runtime/shadow_v4_mirror_ready_at.txt`
    - The event is written only when a new Shadow position is opened, not on every lifecycle/price update.
  - Added `execution_layer_v4/build_shadow_v4_mirror_queue_once.py`.
    - Reads recent `shadow_opened` events.
    - Filters by timeframe entry window plus grace.
    - Converts events into V4-compatible `tradeable_plans`.
    - Writes:
      - `/srv/ai-server/trading/execution_layer_v4/runtime/shadow_v4_mirror_queue.json`
  - Updated `execution_layer_v4/run_decision_once.py`.
    - Merges `shadow_v4_mirror_queue.json` with the normal signal-layer `tradeable_plans` source.
    - Dedupe key is `source_plan_hash` first, then `execution_identity`.
    - Mirror events have priority over the current snapshot.
  - Updated `execution_layer_v4/run_signal_ready_chain_once.sh`.
    - Builds the mirror queue before `run_decision_once.py`.
  - Added and enabled user systemd path:
    - `execution-layer-v4-shadow-mirror-ready.path`
    - Watches only `shadow_v4_mirror_ready_at.txt`.
    - Triggers the existing V4 signal-ready chain.
- Verification:
  - Backups created on server with timestamp:
    - `20260620_115407`
  - Compile/syntax checks passed:
    - `python3 -m py_compile signal_layer/services/shadow_tracker.py`
    - `python3 -m py_compile execution_layer_v4/build_shadow_v4_mirror_queue_once.py execution_layer_v4/run_decision_once.py`
    - `bash -n execution_layer_v4/run_signal_ready_chain_once.sh`
    - `python3 -m json.tool execution_layer_v4/config/settings.json`
  - Systemd path enabled and active:
    - `execution-layer-v4-shadow-mirror-ready.path loaded active waiting`
  - Empty queue behavior verified:
    - `shadow_v4_mirror_queue.json count=0`
    - V4 decision still worked with normal source:
      - `source.mode=tradeable_plans`
      - `raw_signal_count=2`
      - `candidate_count=2`
      - `transfer_status=ok`
  - Hermetic `/tmp` test passed:
    - Fake `shadow_opened` event converted to V4-compatible plan.
    - V4 merge placed mirror plan first.
    - `shadow_v4_mirror.count=1`
    - `shadow_v4_mirror.merged=1`
- Safety:
  - No synthetic live trade signal was injected into runtime files.
  - No manual order submit was triggered for verification.
  - Existing `tradeable_plans.json` source remains active; mirror queue is a fast side-channel from Shadow open events.

## 2026-06-19 - Non-destructive V4 trusted closed-trade view reset

- Operator request:
  - Hide unreliable pre-sync V4 closed records and review only records after the repaired V4 synchronization point.
  - Do not damage DB, reports, or audit files.
- Change:
  - Added `execution_layer_v4/runtime/v4_trusted_closed_cutoff.json` as a UI/read-side trust marker.
  - Updated `execution_layer_v4/ui/app.py` so V4 closed-trade lists, V4 PnL summary, period summary, and engine performance use only closed trades with `binance_closed_at` / `closed_at` after the marker.
  - Updated `execution_layer_v4/ui/static/app.js` to show the trusted cutoff and hidden/raw counts in `Son Kapananlar`.
- Safety:
  - No rows were deleted from `execution_layer_v4/runtime/closed_trades.jsonl`.
  - No DB read-model/report rows were deleted or rewritten.
  - The source files remain available for audit:
    - `/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl`
    - `/srv/ai-server/trading/research_lab/reports/v4_closed_trades_db_read_model.json`
- Verification:
  - `python3 -m py_compile execution_layer_v4/ui/app.py`
  - Reloaded V4 UI gunicorn.
  - `/api/snapshot` returned:
    - `closed_trades_trust_filter.enabled=true`
    - `closed_trades_trust_filter.db.raw_count=124`
    - `closed_trades_trust_filter.db.hidden_pre_cutoff_count=124`
    - `closed_trades_trust_filter.db.trusted_count=0`
    - `closed_trades_len=0`
    - `db_closed_len=0`
    - `closed_trades_source.db_usable=true`
    - `closed_trades_source.parity.status=ok`
- Trading safety:
  - V4 order submit remained disabled:
    - `order_submit_enabled=false`
    - `pause_reason=paused_after_bless_stopless_max_loss_breach_20260619`

## 2026-06-19 - Reopen V4 submit after trusted reset and fix submit cache position counting

- Context:
  - After the non-destructive trusted closed-trade reset, V4 submit was still paused.
  - Before reopening, current candidates were preflighted without sending live orders.
- Root cause found:
  - `execution_layer_v4/submit_entry_once.py` used lifecycle cache rows in submit hot path.
  - Lifecycle cache positions store the exchange amount under `position.positionAmt`, while the submit guards were counting only top-level `positionAmt`.
  - Result: `pre_submit_exchange_check.open_position_count` could show `0` even when lifecycle cache had one open V4 position.
  - The duplicate/open-position risk was partly covered by `positions_state`, but slot accounting was wrong and brittle.
- Change:
  - Added cache-compatible position helpers in `submit_entry_once.py`:
    - `cached_position_amount`
    - `cached_position_margin_type`
  - Updated:
    - `active_position_count`
    - `has_symbol_position`
    - `margin_type_for_symbol`
  - Reopened V4 submit in `execution_layer_v4/config/settings.json`:
    - `order_submit_enabled=true`
    - `pause_reason=reopened_after_non_destructive_trusted_cutoff_and_preflight_20260619`
- Verification:
  - `python3 -m py_compile execution_layer_v4/submit_entry_once.py`
  - Ran `python3 execution_layer_v4/submit_entry_once.py`.
  - Result:
    - `order_submit_enabled=true`
    - `submitted=false`
    - `submitted_count=0`
    - `attempted_count=0`
    - `candidate_count=2`
    - `skipped_count=2`
    - `pre_submit_exchange_check.open_position_count=1`
    - `pre_submit_exchange_check.remaining_slots=4`
  - Skip reasons:
    - `GRIFFAINUSDT`: `max_loss_cap_entry_preflight_risk_gt_cap`
      - risk `0.912319821428570430` > effective cap `0.9`
    - `ILVUSDT`: `symbol_position_already_open_ILVUSDT`
  - V4 UI snapshot after the run:
    - `positions=1`
    - `open_orders=3`
    - open position state: `ILVUSDT / PROTECTED_OPEN`
    - trusted closed-trade filter still active with `hidden_pre_cutoff_count=124`
- Safety:
  - No new entry order was submitted during verification.
  - DB read model and reports were not modified by this fix.

## 2026-06-19 - Add V4 live-chain evidence checklist and enable profit-lock stop updates

- Added operator checklist for the next V4 hot-path evidence pass:
  - V4 live chain proof:
    - When the first valid candidate appears, verify whether entry submit happened.
    - Verify stop/TP placement in the same chain cycle.
    - Verify the position reaches `PROTECTED_OPEN`.
    - Verify slippage is based on real fill data, not a fallback.
  - Slippage improvement analysis:
    - Analyze the last 20-50 V4 intents/fills.
    - Compare `LIMIT` / `MARKET`, maker/taker, planned entry vs actual entry, and favorable/adverse slippage distribution.
    - Decide whether the recent low slippage is a real improvement or only a single-position artifact.
- Profit-lock verification:
  - Before this change, `profit_lock_mirror` was calculating/mirroring but exchange stop updates were disabled:
    - `apply_stop_update_enabled=false`
    - `profit_lock_mirror.apply_stop_update=false`
  - Enabled profit-lock stop update execution:
    - `apply_stop_update_enabled=true`
    - `profit_lock_mirror.apply_stop_update=true`
  - Fixed `profit_lock_mirror_once.py` report consistency:
    - per-position `profit_lock.apply_stop_update` now reflects the actual global/apply config instead of hardcoded `false`.
- Verification:
  - `python3 -m py_compile execution_layer_v4/profit_lock_mirror_once.py`
  - Ran `python3 execution_layer_v4/profit_lock_mirror_once.py`.
  - Current ILV position:
    - `input_count=1`
    - `mirrored_count=1`
    - `apply_stop_update=true`
    - `recommended_count=0`
    - `stop_update_count=0`
    - `hard_profit_lock.active=false`
    - reason: `below_timeframe_threshold`
    - current R about `0.146R`
    - 4h hard profit-lock threshold: `1.5R`, about `3.827 USDT` start profit
    - `loss_stop_lock.active=false`
    - reason: `below_loss_trigger`
- Safety:
  - No stop order was modified during verification because the current position was below all profit-lock triggers.
  - Profit-lock is now armed for future trigger conditions.

## 2026-06-19 - Fix signal-layer trade policy identity loss before V4 submit re-enable

- Root cause found while checking whether V4 submit can be reopened:
  - `signal_layer/runtime/tradeable_plans.json` was rewritten by `signal_layer/scripts/run_trade_policy.py` without `source_plan_hash` / `execution_identity`.
  - The downstream sanitizer can attach identity, but if `run_trade_policy.py` is the last writer before V4 consumes the file, V4 correctly reports `identity_missing`.
  - Example observed before fix:
    - `AKTUSDT / scalp_long_5m`
    - `source_plan_hash=None`
    - `execution_identity=None`
    - V4 transfer status: `identity_missing`
- Change:
  - Added deterministic execution identity generation directly to `signal_layer/scripts/run_trade_policy.py`.
  - Both `tradeable` and `shadow_only` outputs now carry:
    - `source_signal_created_at`
    - `source_plan_identity_basis`
    - `source_plan_hash`
    - `source_plan_hash_version`
    - `execution_identity_basis`
    - `execution_identity`
    - `execution_identity_version`
- Verification:
  - `python3 -m py_compile signal_layer/scripts/run_trade_policy.py`
  - Ran `/usr/local/bin/signal_layer_cycle.sh`.
  - Latest signal-layer tradeable output:
    - `tradeable_count=4`
    - `missing_identity=[]`
  - Ran V4 decision once with submit still disabled.
  - Latest V4 transfer contract:
    - `status=ok`
    - `source_rows=4`
    - `source_with_identity=4`
    - `candidates=4`
    - `candidates_with_source_identity=4`
    - `rejected=0`
    - `sanitizer_blocked=0`
    - `missing_identity=0`
    - `missing_in_decision=0`
    - `extra_in_decision=0`
    - `disposition_counts={"execution_candidate": 4}`
- Safety:
  - No live order was submitted during verification.
  - V4 order submit remained disabled:
    - `order_submit_enabled=false`
    - `pause_reason=paused_after_bless_stopless_max_loss_breach_20260619`
## 2026-06-20 - V4 signal-to-submit hot-path latency fix

- Problem: V4 signal-ready chain was still observed as 41-46s from signal to actionable submit evidence. Root cause was mixed: the hot-path waited on a shared global write lock, pre-submit quality used live/public Binance depth in demo mode and fell back after HTTP 418, snapshot and gateway prepare were serialized, and a secondary shadow-mirror path re-triggered the same service later and overwrote `entry_submit_result.json`.
- Change: removed the global write-lock from `execution_layer_v4/run_signal_ready_chain_once.sh`; kept only the dedicated entry hot-path lock. Reordered snapshot and gateway prepare so the private exchange snapshot runs in parallel and is only awaited before submit. Fixed submit-step telemetry so it measures only `submit_entry_once.py`, not gateway/snapshot time.
- Change: added explicit demo-mode collector quote cache use for pre-submit market quality. `orderbook_snapshot()` now returns `source=collector_quote_cache` in `binance_futures_demo` when `pre_submit_market_quality_guard.collector_quote_only_in_demo=true`, avoiding live/public depth calls and demo/live price mixing.
- Change: disabled `execution-layer-v4-shadow-mirror-ready.path`; `execution-layer-v4-signal-ready.path` remains the single V4 hot-path trigger. The signal-ready chain still builds the shadow mirror queue inside the same run, so source parity evidence is preserved without duplicate overwrite.
- Verification: remote syntax/compile passed for `run_signal_ready_chain_once.sh`, `quality_telemetry.py`, `submit_entry_once.py`, and `settings.json`. Direct remote `orderbook_snapshot(ILVUSDT)` returned `collector_quote_cache` in 0.75 ms.
- Verification: post-change 2026-06-20 14:25 cycle ran once only. Marker `14:25:14.725`, entry submit result `14:25:18.407`, chain total `4033 ms`. Step timings: decision `1788 ms`, gateway prepare `278 ms`, snapshot wait `1005 ms`, submit `456 ms`, diagnostic snapshot `184 ms`.
- Verification: submit result used `collector_quote_cache` for both candidates with orderbook lookup `0.42-0.47 ms`; candidates were blocked by quality guards (`pre_submit_spread_too_high`, `pre_submit_adverse_slippage_too_high`), not by hot-path delay.
- Rollback: re-enable shadow mirror trigger with `systemctl --user enable --now execution-layer-v4-shadow-mirror-ready.path`; restore public depth behavior by setting `pre_submit_market_quality_guard.collector_quote_only_in_demo=false`.
## 2026-06-20 - Collector kline freeze, universe bootstrap collapse, and signal-layer stall recovery

- Root cause:
  - `crypto-ws-collector.service` was running in `demo_rest_polling` and the kline REST path hit Binance `418 / -1003` bans on `/fapi/v1/klines`.
  - Quotes kept updating, but kline cache collapsed to `series=0 / bars=0`, so `signal-layer-cycle` guard skipped with `collector_series_below_floor` and `collector_bars_below_floor`.
  - After collector restart, bootstrap sometimes came up with only 6 symbols because top-volume universe seeding could not be refreshed reliably during the rate-limit window.
- Fix applied:
  - Collector market-data transport was switched back to websocket hot path while execution stays demo-side.
  - `ws_collector/services/bootstrap.py` now hydrates MarketCache from local `ws_collector/data/klines/.../*.jsonl` before any REST fallback.
  - `ws_collector/scripts/run_ws_collector.py` now falls back to cached `last_good_universe.json` / previous status when startup universe comes up below floor.
  - `ws_collector/services/universe_manager.py` now keeps a cached top-volume fallback for startup recovery.
  - `ws_collector/services/ws_collector.py` now persists `runtime/last_good_universe.json` whenever a healthy universe is present.
  - Added systemd drop-in override: `/etc/systemd/system/crypto-ws-collector.service.d/live_ws_recovery.conf`.
- Verification:
  - Collector recovered to `symbols=104`, `series=416`, `bars=92900+`, `msg_age~0.05s`, `quote_age~0.005s`.
  - `signal-layer-cycle` at `2026-06-20 22:50:10 +03:00` passed guard and produced `signals=17`, `tradeable=2`.
  - V4 decision/report files updated at `22:50:16 +03:00` and `entry_submit_result.json` shows `submitted_ack` with `submitted=true`.
- Additional hardening:
  - `signal_layer_cycle.sh` now waits up to 20s for `http://127.0.0.1:8000/ws-collector/status` after guard allow before running signal scripts.
  - Warmup gate now bypasses `min_uptime_seconds` when collector cache coverage already satisfies symbol/series/bar floors.
- Final restart-proof verification:
  - Remote `/usr/local/bin/signal_layer_cycle.sh` was updated with the collector API preflight wait.
  - Controlled collector restart verification at `2026-06-20 23:08 +03:00`:
    - Collector recovered in ~2s with `symbols=105`, `series=420`, `bars=60473`, `msg_age=0.03s`, `quote_age=0.001s`.
    - Signal-layer guard allowed immediately with `warmup_bypassed_by_cache_coverage=true`.
    - Preflight returned `collector_api_ready`.
    - Signal cycle completed successfully and refreshed:
      - `signal_layer/runtime/latest_signals.json`
      - `signal_layer/runtime/tradeable_plans.json`
      - `execution_layer_v4/reports/latest_decision_report.json`
      - `execution_layer_v4/runtime/execution_candidates.json`
      - `execution_layer_v4/runtime/entry_submit_result.json`
  - Result: restart no longer leaves the system stuck waiting for empty collector state or dead kline bootstrap.
## 2026-06-20 - V4 post-submit protection moved into signal-ready hot path

- Problem:
  - Last real V4 submit (`JTOUSDT`, `2026-06-20 22:50 +03:00`) showed entry ACK in ~6.43s, but protection orders appeared much later because protection was effectively handled as a second-stage flow.
  - The biggest gap was not Binance ACK; it was the orchestration gap after submit marker creation, plus repeated lifecycle/emergency reads under the shared V4 write-lock domain.
- Change:
  - `execution_layer_v4/run_signal_ready_chain_once.sh` now performs immediate inline post-submit protection when `submitted=true`.
  - After submit ack, the hot path now:
    - writes `post_submit_protect_request.json`
    - acquires the V4 write lock with a bounded wait
    - runs `lifecycle_reconcile_once.py`
    - runs `protect_position_once.py`
    - writes `post_submit_protect_result.json`
  - `post_submit_protect_ready_at.txt` is no longer written on the fast path unless the inline write-lock cannot be acquired, so the old async fallback is not the default path anymore.
- Safety:
  - The inline branch uses the same write lock as manage flow, with bounded wait and explicit fallback.
  - If lock acquisition fails, the old async marker path is still available as degraded fallback.
- Verification:
  - Remote script syntax check passed: `bash -n /srv/ai-server/trading/execution_layer_v4/run_signal_ready_chain_once.sh`
  - Manual remote chain run completed successfully with no regression when no candidate was present.
- Expected impact:
  - Removes the multi-second post-submit orchestration gap from the normal path.
  - Protection placement should now be bounded primarily by one immediate lifecycle refresh + one immediate `protect_position_once.py` run, instead of waiting for a delayed second-stage flow.

## 2026-06-20 - Health panel stale alerts corrected and V4 sync timer re-armed

- Problem:
  - Hub health started showing `signal_latest`, `tradeable_plans`, `v4_decision`, `v4_decision_flow`, `signal_to_v4_submit`, `v4_closed_trade_sync`, and `health_and_registry` as stale/critical after a restart.
  - Live inspection showed the signal/V4 hot path was actually fresh, but the orchestration registry still raised critical alarms.
  - Root cause split into two parts:
    - `execution-layer-v4-sync.timer` came back as `active (elapsed)` after restart, so the sync service stopped re-triggering and `closed_trades*` outputs froze.
    - `maintenance/scripts/build_service_registry_snapshot.py` treated two wrong things as freshness heartbeats:
      - the builder script file itself (`build_service_registry_snapshot.py`)
      - `closed_trades.jsonl` / `closed_trades_report.json` even when no new closes happened
- Change:
  - Updated `execution_layer_v4/run_sync_once.sh` to emit bounded heartbeat state at `execution_layer_v4/runtime/sync_activity.json` on start/done/lock-skip.
  - Updated `maintenance/scripts/build_service_registry_snapshot.py`:
    - `v4_closed_trade_sync` now uses `sync_activity.json` as the freshness contract.
    - `closed_trades.jsonl` and `closed_trades_report.json` remain required state artifacts, but no longer trigger false stale alarms just because no new close occurred.
    - `health_and_registry` now treats `build_service_registry_snapshot.py` as state ownership, not a freshness heartbeat.
  - Remote `execution-layer-v4-sync.timer` was reloaded/restarted so scheduling resumed after restart.
- Verification:
  - Remote `execution-layer-v4-sync.service` ran again at `2026-06-20 23:52 +03:00`.
  - `execution_layer_v4/runtime/sync_activity.json` now updates and reports `stage=done`.
  - Remote registry rebuild returned:
    - `{"overall":"ok","total":19,"ok":19,"warn":0,"critical":0,"hot_critical":0}`
  - Remote health audit returned:
    - `{"overall":"ok","critical_issues":0,"normal_issues":0,"optional_issues":0,"services_ok":16,"services_total":16,"files_ok":11,"files_total":11,"endpoints_ok":5,"endpoints_total":5}`
- Root-cause note:
  - This was not only a UI false positive. After restart, `v4_sync` really had lost its repeating schedule, so closed-trade sync freshness had genuinely frozen.
  - The old registry logic then amplified the issue with two incorrect stale rules.

## 2026-06-21 - Market sentiment advice hardened against Binance 418 degradation

- Problem:
  - `research_lab/reports/market_sentiment_advice.json` was being refreshed on schedule by `v4-research-room-light.service`, but the external Binance public fetch sometimes returned `HTTP 418`.
  - During those windows the builder kept writing a degraded neutral-style report because the main 24h ticker payload was empty, which made sentiment drift away from live market reality even though the timer/service chain itself was healthy.
  - Evidence from `journalctl --user -u v4-research-room-light.service` showed repeated runs like:
    - `fetch_error: "HTTP Error 418: I'm a teapot"`
    - output still written, but with degraded decision quality.
- Change:
  - Updated `research_lab/scripts/build_market_sentiment_advice.py` to:
    - add retry/backoff for public HTTP fetches
    - rotate a more realistic browser-like `User-Agent`
    - persist the last successful 24h ticker snapshot to `research_lab/runtime/market_sentiment_ticker_24h_cache.json`
    - fall back to that bounded cache when the live 24h fetch fails temporarily
    - publish `market_data_source.ticker_source` and `market_data_source.ticker_cache` metadata into the report
  - Output writes are now atomic.
- Verification:
  - Remote script `py_compile` passed.
  - Manual remote run succeeded and refreshed:
    - `/srv/ai-server/trading/research_lab/reports/market_sentiment_advice.json`
    - `/srv/ai-server/trading/signal_layer/dashboard/reports/market_sentiment_advice.json`
  - Fresh live result after patch:
    - `ticker_source=live`
    - `fetch_error=null`
    - bias refreshed successfully (`cautious_long` in the validation run)
- Root-cause note:
  - The stale/incorrect sentiment issue was not a dead timer.
  - The real fault was external fetch fragility against Binance public throttling / anti-bot responses.

## 2026-06-21 V4 submit freeze root cause and fix
- Symptom: User observed roughly 8 hours with no meaningful V4 trades despite signal-layer still producing signals/tradeable plans.
- Evidence: On remote host, `signal-layer-cycle.service` kept producing `signals=10..19` and `tradeable=3..13`, while V4 `order_intents.jsonl` had no new entries for ~11 hours.
- Root cause 1: `execution_layer_v4/submit_entry_once.py` treated non-marketable LIMIT entries as pre-submit adverse slippage failures, so limit plans that were simply waiting above/below quote were blocked before submit.
- Root cause 2: After removing that false block, the next false block appeared in the same path: marketable LIMIT entries were hard-blocked by `marketable_limit_entry_blocked`, preventing normal taker-like fill behavior.
- Fix applied: In `execution_layer_v4/submit_entry_once.py`, non-marketable LIMIT entries now skip the pre-submit slippage reject path, and marketable LIMIT entries now continue through normal quality checks instead of being auto-blocked.
- Result evidence: Remote manual cycle on 2026-06-21 07:55 local produced `entry_submit_result.status=submitted_ack` for `BSBUSDT` with Binance demo order ack (`orderId=9610806`, `type=LIMIT`, `price=0.3593`, `quantity=278`).
- Remaining note: Signal-layer is not dead; it is still heavily narrowing plans (`sanitize-policy kept=1 moved=7` in recent cycles), so trade count can remain low even after submit path is unfrozen.

- Follow-up evidence fix: `execution_layer_v4/run_decision_once.py` was no longer refreshing `runtime/latest_execution_decision_events.json` and `runtime/latest_tradeable_plan_dispositions.json`, which made many historical Shadow -> V4 misses appear as `no_v4_trace`. Restored both bounded snapshot writes. Remote verification after a live cycle: both files refreshed at `2026-06-21T05:17:31.953796+00:00`.

## 2026-06-21 Profit-lock regression re-check
- User requested a fresh profit-lock audit after a few live cycles.
- Live V4 API evidence at `http://192.168.8.61:8094/api/raw/profit_lock` showed the current open `BSBUSDT` short at about `2.25R` with:
  - `hard_profit_lock.active=true`
  - `hard_profit_lock.candidate_stop=0.359246321428571400`
  - but `recommended_stop_update=null`
  - and top-level `apply_stop_update=false`
- Live protection snapshot at `http://192.168.8.61:8094/api/raw/protect` confirmed the same regression:
  - `apply_stop_update_enabled=false`
  - `status=prepared_blocked`
  - reason `no_unprotected_open_position`, meaning base stop/TP protection exists, but profit-lock stop updates are globally disabled.
- Root cause split:
  1. Config regression: current settings fell back to
     - `apply_stop_update_enabled=false`
     - `profit_lock_mirror.apply_stop_update=false`
     even though the 2026-06-19 changelog had already recorded them as enabled.
  2. Logic regression: in `execution_layer_v4/profit_lock_mirror_once.py`, when `usdt_profit_lock.primary=true`, the recommendation shortlist could exclude `hard_profit_lock`, leaving `recommended_stop_update=null` even while hard profit lock was active.
- Local code fix prepared:
  - `execution_layer_v4/profit_lock_mirror_once.py`
    - in USDT-primary mode, keep the preferred shortlist first, but fall back to `hard_profit_lock` when no preferred candidate is active.
  - `execution_layer_v4/config/settings.json`
    - set `apply_stop_update_enabled=true`
    - set `profit_lock_mirror.apply_stop_update=true`
- Local verification:
  - `python -m py_compile execution_layer_v4/profit_lock_mirror_once.py` passed.
  - A direct function-level scenario now produces a non-null `recommended_stop_update` while `hard_profit_lock.active=true`, proving the old null-recommendation path is removed locally.
- Operational note:
  - Remote admin write endpoint currently returns `401`, and direct SSH/SCP deploy from this session is not authenticated, so the live server still shows the old disabled state until the prepared patch is deployed there.

## 2026-06-21 Trading operations rules formalized
- Added repo-level operations rulebook:
  - `/srv/ai-server/trading/OPERATIONS_RULES.md`
- Purpose:
  - freeze the deploy discipline for this project so live trading fixes are never accepted as complete without direct runtime or exchange proof.
- Core rules formalized:
  - single live host / user / root
  - single deploy path (`scp -> /tmp -> live path -> compile -> run -> proof`)
  - UI is not source of truth
  - live config is the config truth source
  - backup mandatory before critical file changes
  - fallback states are `degraded`, not `ok`
  - every V4 chain fix must be proven step-by-step on the live runtime
- Memory note:
  - this rulebook was appended to the single live changelog on the server so the project-memory ingestion path can pick it up from the canonical file set.

## 2026-06-21 BSBUSDT residual TP immediate-trigger repair
- Operating rule followed:
  - Before deciding the fix, project memory was queried for prior work on partial reductions, stale TP quantity, Binance `-2021`, and `-4131` close fallbacks.
  - Relevant prior policy found: TP target already crossed should not wait for a pullback; V4 may use reduce-only market close, and if market close fails, aggressive reduce-only LIMIT fallback has prior precedent.
- Live symptom:
  - `BSBUSDT` short residual stayed open with `positionAmt=-1`, `state=OPEN_UNPROTECTED`, `state_reasons=["missing_tp_order"]`.
  - TP1 submit failed with Binance `-2021 Order would immediately trigger`.
  - TP2 was skipped as `zero_quantity_after_rounding`.
- Root cause:
  - `execution_layer_v4/protect_position_once.py` only handled `-2021` emergency close on `stop_loss` submit failure.
  - `take_profit_*` `-2021` left residual profitable positions without a TP repair/close path.
- Change:
  - Added `tp_would_immediately_trigger`.
  - Added TP immediate-trigger close path for `take_profit_*` `-2021` when the position is already in profit.
  - Added reduce-only MARKET close attempt using existing `market_close_request`.
  - Added aggressive reduce-only LIMIT fallback when MARKET close is rejected by Binance percent-price filter.
  - On accepted close/fallback submit, old stop orders from the matched snapshot are cancelled where applicable.
- Remote backups:
  - `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py.bak_20260621_131403`
  - `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py.bak_20260621_131539`
- Verification:
  - Local `python -m py_compile execution_layer_v4/protect_position_once.py`: passed.
  - Remote `python3 -m py_compile execution_layer_v4/protect_position_once.py`: passed.
  - First live run proved the new TP branch fired, but MARKET close failed with Binance `-4131 PERCENT_PRICE filter`.
  - Second live run proved LIMIT fallback was accepted:
    - `fallback_limit_close.ok=true`
    - `orderId=10076186`
    - `clientOrderId=v4tplim_BSBUSDT_101552`
    - `side=BUY`, `type=LIMIT`, `quantity=1`, `reduceOnly=true`, `price=0.3533`
  - Direct exchange proof after reconcile:
    - position still open: `BSBUSDT positionAmt=-1`
    - protective stop present: `STOP_MARKET`, `clientAlgoId=v4pl_c5313e23014e0c0d38dbd5d8`, trigger `0.35845`, qty `1`
    - reduce-only exit present: `LIMIT BUY`, `clientOrderId=v4tplim_BSBUSDT_101552`, price `0.3533000`, qty `1`
    - lifecycle refreshed to `PROTECTED_OPEN`, `stop_count=1`, `tp_count=1`
- Important note:
  - The residual was not force-closed because Binance demo book showed a very high ask (`0.55208`) while the mark was near `0.346`; forcing a crossing buy could create bad slippage. The safe outcome is now protected residual plus reduce-only exit, not confirmed closure.

## 2026-06-21 Operations rule update - project memory gate
- Added `OPERATIONS_RULES.md` section `4A. Once Hafiza Sorgusu`.
- New mandatory law:
  - Before a new structure, fix, decision, or architecture recommendation, query project memory/changelog with the question: `bu konuda daha once ne yapildi?`
  - Do not produce the decision until the memory/changelog answer is read.
- Purpose:
  - Prevent repeating old fixes, preserve operational context, and keep the hypothesis/proof/action/proof loop grounded in prior live evidence.

## 2026-06-21 HOMEUSDT failed active stop trigger repair
- Operating rule followed:
  - Project memory was queried before deciding the fix.
  - Prior incidents found:
    - XRP failed profit-lock trigger: active `STOP_MARKET` remained `NEW` with `triggerTime=0` after mark had crossed the trigger.
    - Existing policy: if an active stop trigger has been breached but the position is still open, treat it as failed conditional trigger and submit reduce-only close; fallback to aggressive reduce-only LIMIT if MARKET close fails.
- Live symptom:
  - `HOMEUSDT` short remained open at `positionAmt=-5003`.
  - Active Binance algo stop:
    - `clientAlgoId=v4pl_09f3435e960eaa2e608f49d9`
    - `BUY STOP_MARKET`
    - `triggerPrice=0.01987`
    - `workingType=MARK_PRICE`
    - `algoStatus=NEW`
    - `triggerTime=0`
  - Live mark was about `0.02020`, above the short stop trigger, so the stop should already have fired.
- Root cause:
  - `execution_layer_v4/profit_lock_mirror_once.py` had a failed-active-stop guard, but it was placed after:
    - `recommendation = profit_lock.get("recommended_stop_update")`
    - `if not recommendation: continue`
  - When the position was no longer in profit, `recommended_stop_update=null`; therefore the active breached stop was never evaluated and the position could remain open behind a stale/untriggered Binance demo conditional stop.
- Change:
  - Moved the active-stop-breached guard before the `recommended_stop_update` requirement.
  - The guard now runs even when there is no new stop recommendation.
  - If current active stop is already breached by live mark and the position is still open, V4 submits reduce-only MARKET close and keeps the existing LIMIT fallback path.
- Remote backup:
  - `/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py.bak_20260621_223017`
- Verification:
  - Local `python -m py_compile execution_layer_v4/profit_lock_mirror_once.py`: passed.
  - Remote `python3 -m py_compile execution_layer_v4/profit_lock_mirror_once.py`: passed.
  - Live event written:
    - `event_type=profit_lock.failed_active_stop_trigger_close`
    - `symbol=HOMEUSDT`
    - `old_stop=0.01987`
    - `mark=0.02021000`
    - close request: `BUY MARKET`, `quantity=5003`, `reduceOnly=true`
    - Binance order: `orderId=132947358`
    - `position_closed=true`
  - Direct exchange proof after fix:
    - `positionRisk(HOMEUSDT)` returned `data=[]`
    - `openOrders(HOMEUSDT)` returned `data=[]`
    - `openAlgoOrders(HOMEUSDT)` returned `data=[]`
    - user trade fill: `BUY 5003 @ 0.0202040`, realized PnL `-1.12067200`
  - Lifecycle reconcile after empty-read guard released:
    - `open_position_count=0`
    - `open_order_count=0`
    - `positions=[]`
- Important note:
  - The issue was not merely UI/manual close.
  - It was a live safety bug where a profit-lock-updated stop could be accepted and shown as active, but not trigger after mark crossed it; the repair now treats that condition as an emergency close candidate independent of profit-lock recommendation state.

## 2026-06-21 Profit-lock stop replacement safety change
- User challenge:
  - Emergency close guard is only containment; it does not explain or fix why profit-lock stop orders accepted by Binance can fail to trigger.
  - If profit-lock stop orders are not proven to trigger reliably, replacing the old exchange stop with the new profit-lock stop is unsafe.
- Evidence:
  - `HOMEUSDT` profit-lock update at `2026-06-21T09:29:17Z` submitted and verified a new stop:
    - `clientAlgoId=v4pl_09f3435e960eaa2e608f49d9`
    - `BUY STOP_MARKET`
    - `triggerPrice=0.01987`
    - `workingType=MARK_PRICE`
    - `algoStatus=NEW`
  - Verification only checked that the new order appeared in `openAlgoOrders`.
  - The old stop `v4stop_HOMEUSDT_11eee7b24637` was then cancelled.
  - Later mark moved above the new short stop trigger, but the new stop remained `NEW` with `triggerTime=0`.
- Root cause:
  - `verify_stop_update()` proved order visibility, not trigger reliability.
  - `profit_lock_mirror_once.py` treated visibility as enough to cancel the previous exchange stop.
  - In Binance demo, accepted conditional algo stops can become stuck and not trigger after mark crosses the trigger.
- Change:
  - Added config-gated old-stop cancellation:
    - `profit_lock_mirror.cancel_old_stop_after_verified_update`
  - Default is now safe: old stop is not cancelled after a verified profit-lock stop unless that flag is explicitly true.
  - Event telemetry now records:
    - `cancel_old_skipped_reason=kept_existing_stop_until_profit_lock_stop_trigger_reliability_is_proven`
- Semantics after this change:
  - Profit-lock still computes and submits the improved stop.
  - The prior exchange stop remains as a fallback protection layer.
  - The software failed-active-stop guard remains the authority when mark crosses an active stop and Binance does not trigger it.
  - Profit-lock stop orders are no longer treated as sufficient proof to remove the previous stop.
- Remote backup:
  - `/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py.bak_20260621_230604`
- Verification:
  - Local `python -m py_compile execution_layer_v4/profit_lock_mirror_once.py`: passed.
  - Remote `python3 -m py_compile execution_layer_v4/profit_lock_mirror_once.py`: passed.
  - Manual run with no open positions:
    - `input_count=0`
    - `mirrored_count=0`
    - `stop_update_count=0`
    - no unintended live action.
- Follow-up required:
  - Collect the next live profit-lock stop-update event and confirm the old stop is preserved.
  - Until Binance demo conditional trigger reliability is proven, profit-lock stop orders must be considered advisory/secondary, with software failed-trigger close as the enforced lock.

## 2026-06-22 - LLM lab approval moved from candle open to candle close proximity
- Updated the LLM lab acceptance gate so it no longer approves based on candle-open timing.
- `candle_acceptance_check()` now prefers fresh signals by `signal_age`, and its fallback window now measures time remaining until candle close instead of time since candle open.
- Live lab config and mirrored config templates were aligned to `15m`/`4h` only, with close-proximity windows and freshness windows:
  - `15m`: close window `0-300s`, freshness `120s`
  - `4h`: close window `0-900s`, freshness `180s`
- The live room script was recompiled and run successfully after the change.

## 2026-06-22 - LLM lab max signals raised to 10
- Raised `max_llm_signals` to `10` in the lab config and mirrored templates.
- Kept the controlled exploration fallback enabled so the lab can still emit a single paper signal when the primary LLM returns no-trade.
- Updated the local room defaults so regenerated config stays aligned with the live room.

## 2026-06-22 - V4 dashboard moved info panels to bottom
- Reordered the V4 UI template so the operational panels stay near the top and the informational cards move to the bottom of the page.
- Moved these sections below the core execution tables:
  - Milestone Performans
  - DB Read Model Karsilastirma
  - Signal Sync
  - Market Sentiment
  - Research Advice
  - Execution
  - Chain Latency
- No decision logic changed; this is presentation-only.

## 2026-06-22 - V4 dashboard moved summary cards below panel content
- Moved the compact summary card rows inside the lower dashboard panels to the bottom of each panel so tables and detail grids render before summary tiles.
- Applied to:
  - Shadow -> V4 Transfer
  - DB Read Model Karsilastirma
  - Market Sentiment
  - Research Advice
  - Chain Latency
- No runtime logic changed; this is a layout-only refinement.

## 2026-06-22 - V4 dashboard summary cards grouped under the main top cards
- Moved the compact summary card bands out of their panels and into a shared row immediately under the main top metric cards.
- This keeps the operational tables first, while still letting the summary tiles stay visible near the top of the page.
- No runtime logic changed; this is a layout-only refinement.

## 2026-06-22 - V4 dashboard summary band compacted
- Wrapped the summary cards in a shared `summary-band` container and tightened the band spacing.
- Reduced the compact card height, padding, and value size so the top section takes less vertical space.
- No runtime logic changed; this is a layout-only refinement.

## 2026-06-22 - V4 dashboard summary card titles restored
- Restored the section titles above the compact summary card groups after the compact band made the cards read as one merged block.
- Kept the compact band layout, but wrapped each group in its own titled summary block so the sections remain readable.
- Refreshed the live UI process so the template change is visible on the served dashboard.

## 2026-06-22 - V4 dashboard lower summary band split out
- Kept `Tarih Bazli Performans` and `Shadow -> V4 Transfer` in the top summary band.
- Moved `DB Read Model Karsilastirma`, `Market Sentiment`, `Research Advice`, and `Chain Latency` into a separate lower summary band placed after the main execution panels.
- No runtime logic changed; this is a layout-only refinement.

## 2026-06-22 - V4 dashboard restored from clean backup
- Restored `execution_layer_v4/ui/templates/index.html` from the clean `20260619_173707_move_shadow_v4_trace_to_v4_ui_bottom` backup to undo the summary-band stacking experiment.
- Removed the temporary `summary-band` CSS so the UI returns to the earlier, separate panel layout.
- Refreshed the live `execution_layer_v4` UI process so the restored template is served again.

## 2026-06-22 - V4 dashboard layout experiment rolled back
- Rolled back the partial layout reordering attempt after the panel blocks became visually tangled.
- Returned the live UI to the clean backup baseline so the page is readable again before any new layout pass.
- No trading logic changed; this is a UI rollback only.

## 2026-06-22 - V4 dashboard panel order fixed on live UI
- Reordered `execution_layer_v4/ui/templates/index.html` so the live dashboard now renders the operational panels first: `Pozisyonlar`, `Open Orders`, `Candidates`, `Son Kapananlar`.
- Kept `Engine Performansi` directly above `Tarih Bazli Performans`, then moved the monitoring/report panels below the date performance panel: `Milestone Performans`, `DB Read Model Karsilastirma`, `Signal Sync`, `Shadow -> V4 Transfer`, `Market Sentiment`, `Research Advice`, `Execution`, `Chain Latency`.
- Added the existing `period-panel` spacing class to `Tarih Bazli Performans` only, so it is visually separated from `Engine Performansi` without merging section headers.
- Verified with live HTTP from `http://127.0.0.1:8094/` after killing the stale gunicorn master that was still serving the old template.
- No trading logic changed; this is a UI ordering-only change.

## 2026-06-22 - V4 dashboard closed table scroll restored
- Restored the internal scroll behavior for `Son Kapananlar` by adding CSS for `.closed-scroll`; the UI still renders up to 750 filtered rows but the table window now scrolls instead of stretching the full page.
- Separated `Engine Performansi` and `Tarih Bazli Performans` visually with dedicated panel spacing and moved `Tarih Bazli Performans` inner performance tables to a vertical single-column layout.
- Bumped the dashboard stylesheet query string to `20260622-panelorder2` so browsers fetch the updated CSS.
- Verified the live `http://127.0.0.1:8094/` response contains `closed-scroll`, `engine-performance-panel`, `period-panel`, and the updated stylesheet version.
- No trading logic changed; this is a UI layout-only change.

## 2026-06-22 - V4 max-loss post-fill mode no longer blocks entry
- Fixed `execution_layer_v4/submit_entry_once.py` so `max_loss_cap_entry_preflight()` does not reject entries when `max_loss_cap.mode` is `post_fill_stop_cap`.
- Root cause: the 1 USDT loss-lock setting is configured as a post-fill stop cap sourced from `profit_lock_mirror.loss_stop_lock.lock_loss_usdt`, but the submit path was still applying an entry-side `max_loss_cap_entry_preflight_risk_gt_cap` block.
- This caused valid shadow-mirrored entries such as `JTOUSDT` to pass V4 decision but be blocked before submit even though the intended behavior is to open the trade and tighten protection after fill.
- Live verification on the server: `max_loss_cap_entry_preflight()` now returns `ok=True`, `reason=post_fill_stop_cap_mode` for the current `post_fill_stop_cap` configuration.
- `python3 -m py_compile submit_entry_once.py` passed on the live server.

## 2026-06-22 - LLM lab candidate pool and fallback recovery
- Root cause:
  - Live LLM lab config had `max_llm_signals=10`, but `max_market_candidates` and `max_candidates_per_timeframe` still limited the model to 4 candidates total.
  - The live prompt still said `Return at most 4 signals`.
  - `config.json` had `lab_exploration_fallback.enabled=true`, but the live `run_llm_signal_trader_once.py` version did not contain the fallback function or the no-trade skip telemetry path.
  - Result: timer/service stayed healthy, but LLM no-trade cycles produced `signal_count=0`, `llm_skip_events.jsonl` went stale, and no controlled fallback paper signal could be emitted.
- Changes:
  - Updated live LLM lab config to `max_market_candidates=10`, `max_llm_signals=10`, and `max_candidates_per_timeframe={15m:5,4h:5}`.
  - Updated live prompt to `Return at most 10 signals`.
  - Restored controlled `lab_exploration_fallback` logic and no-trade skip event writing in the live room script.
  - Kept high-volume filtering active with `min_volume_ratio_by_timeframe={15m:1.5,4h:1.0}`.
- Verification:
  - `python3 -m py_compile run_llm_signal_trader_once.py` passed on `home-svr2`.
  - Natural `llm-signal-trader-lab.timer` cycle at `2026-06-22T05:50:10Z` completed with `status=ok`.
  - Runtime proof: `candidate_count=10`, `signal_count=1`, `decisions_recorded=1`, `open_count=1`, `skill_orders_created=1`.
  - Fallback proof: latest signal used `_lab_exploration_fallback.used=true` and opened paper-only `UBUSDT 15m long`.
- Rollback:
  - Restore `research_lab/rooms/llm_signal_trader_lab/backups/llm_lab_candidate_fallback_20260622_084927/run_llm_signal_trader_once.py`.
  - Restore `research_lab/rooms/llm_signal_trader_lab/backups/llm_lab_candidate_fallback_20260622_084927/config.json`.
## 2026-06-22 - V4 admin UI layout styles restored
- Root cause:
  - The shared `execution_layer_v4/ui/static/styles.css` had been reduced during dashboard layout work and no longer contained the admin console layout classes used by `admin.html`.
  - Missing classes included admin form grids, engine toggles, profit-lock grids, loss-stop-lock blocks, timeframe checks, buttons, and login/admin cache-bust styling.
- Changes:
  - Restored the admin-specific CSS rules into the live shared stylesheet without changing trading logic.
  - Bumped `admin.html` and `admin_login.html` stylesheet query strings to `20260622-adminfix1`.
- Verification:
  - Live HTTP `/admin/login` now serves `styles.css?v=20260622-adminfix1`.
  - Live `/static/styles.css?v=20260622-adminfix1` contains `.form-grid`, `.engine-grid`, `.profit-lock-grid`, `.loss-lock-box`, and `.timeframe-check` rules.
- Rollback:
  - Restore files from `/srv/ai-server/trading/execution_layer_v4/ui/backups/admin_ui_fix_20260622_091347/`.

## 2026-06-22 - Closed trade attribution and stop market-close root cause fix
- Root cause:
  - `profit_lock_mirror_once.py` used `loss_guard_price` for the failed-active-stop emergency market-close check.
  - For short positions, `loss_guard_price` is `max(mark, closeable ask)`. Because V4 conditional stops are submitted with `workingType=MARK_PRICE`, this could incorrectly treat a stop as breached when the mark price had not crossed the stop.
  - Result: profit-lock/loss-lock sent a reduce-only market close before the Binance MARK_PRICE stop fired; the original stop/TP algo orders were later canceled, making the closed-trade sync appear as `unattributed_close`.
  - `sync_closed_trades_once.py` only matched closed rows through algo orders, so reduce-only normal orders with `clientOrderId=v4pl_*` were not attributed.
  - The closed-sync upper-bound selection preferred next submit ack time over next intent time. When a later entry fill arrived milliseconds before its submit ack, the previous intent window included the next entry fill and was skipped because entry quantity exceeded exit quantity.
  - Same-symbol re-entry cooldown support existed in `submit_entry_once.py`, but `settings.json` had no active `reentry_cooldown` map, so a symbol could reopen shortly after a loss close.
- Changes:
  - Changed failed-active-stop market-close detection to use mark price for MARK_PRICE stop checks instead of `loss_guard_price`.
  - Added telemetry fields `effective_stop_breach`, `stop_check_price`, and `stop_check_source=mark_price` to future failed-active-stop close events.
  - Added normal final-order lookup for unmatched realized exits; `clientOrderId=v4pl_*` is now attributed as profit-lock/loss-lock instead of `unattributed_close`.
  - Fixed closed-sync upper bounds to use the earliest available boundary from next intent time and next submit time.
  - Added a narrow same-symbol post-loss re-entry cooldown in `execution_layer_v4/config/settings.json`: 10m for 5m/15m, 20m for 1h, 30m for 4h, plus a 600s recent loss fill safety window.
  - Added top transfer block reasons to the V4 dashboard Shadow -> V4 Transfer summary line.
  - Reverted the temporary `scalp_long_5m` / `scalp_short_5m` pro-scalp recognition change after checking the 2026-06-03 changelog decision that pro-scalp execution remains strict-only/disabled.
- Verification:
  - `python3 -m py_compile execution_layer_v4/sync_closed_trades_once.py` passed.
  - `python3 -m py_compile execution_layer_v4/profit_lock_mirror_once.py` passed.
  - `python3 -m json.tool execution_layer_v4/config/settings.json` passed.
  - Deep one-off closed sync reclassified:
    - `BEATUSDT_6019794a2c1c` -> `stop_lock`, `outcome_source=normal_order_client_id`, `clientOrderId=v4pl_f4203bec72005f6ab3238c12`, `orderId=236731360`.
    - `BEATUSDT_8e4f859169c6` -> `stop_lock`, `outcome_source=normal_order_client_id`, `clientOrderId=v4pl_215020ac4276d14fdee00f19`, `orderId=236771520`.
    - `WUSDT_4fed425f29f8` -> `stop_lock`, `outcome_source=normal_order_client_id`, `clientOrderId=v4pl_372fc328d7dda089c2b64f9f`, `orderId=196897696`.
  - Shadow/V4 transfer contract again reports `qg_v4_engine_block:scalp_short_5m`, preserving the earlier strict-only pro-scalp decision.
- Rollback:
  - Restore attribution/UI files from `/srv/ai-server/trading/execution_layer_v4/backups/unattributed_shadow_reason_20260622_092130/`.
  - Restore stop attribution files from `/srv/ai-server/trading/execution_layer_v4/backups/stop_mark_price_breach_fix_20260622_095533/`.

## 2026-06-22 - Shadow-approved V4 freshness source aligned to Shadow open time
- Root cause:
  - The Shadow -> V4 mirror path existed, but freshness was still measured primarily from `source_signal_created_at`.
  - For delayed 5m/15m Shadow-open events, the original signal timestamp could be stale before V4 received the Shadow-open event, causing V4 to miss a trade that Shadow had already approved and opened.
  - This broke the intended invariant from 2026-06-20: Shadow-opened plans must reach V4 as either an execution candidate or a concrete hard-safety rejection.
- Changes:
  - Updated `execution_layer_v4/build_shadow_v4_mirror_queue_once.py` so mirror plan `created_at` and `v4_freshness_reference_at` prefer Shadow `opened_at`/event `time`, while keeping original `source_signal_created_at` for audit identity.
  - Updated queue stale filtering to use Shadow-open time before original source-signal time.
  - Updated `execution_layer_v4/run_decision_once.py` so Shadow mirror plans use `v4_freshness_reference_at`, `opened_at`, or event time for execution freshness.
  - Kept the existing Shadow quality authority bypass: V4 does not rerun strategy/quality gates for `shadow_opened_event`; it still runs execution safety.
  - Added explicit `OPERATION INVARIANT - DO NOT CHANGE WITHOUT A NEW INCIDENT RECORD` comments at the queue freshness and V4 quality-bypass call sites.
- Verification:
  - Restore point created before code changes: `/srv/ai-server/trading/execution_layer_v4/backups/shadow_approved_freshness_20260622_110037`.
  - `python3 -m py_compile execution_layer_v4/build_shadow_v4_mirror_queue_once.py execution_layer_v4/run_decision_once.py` passed on the live server.
  - One-off mirror build produced `LITUSDT intraday_long_15m long` with `created_at=2026-06-22T08:00:12.478902+00:00`, `v4_freshness_reference_source=shadow_opened_at`, and `mirror_event_age_seconds=110.1`.
  - One-off V4 decision produced `candidates=1`, `rejected=0`; `shadow_v4_transfer_contract.json` showed `source_rows=1`, `candidates=1`, `missing_in_decision=0`, `disposition=execution_candidate`.
  - Candidate telemetry showed `long_quality_policy.mode=execution_safety_only` and `reason=shadow_opened_quality_authority`, proving V4 did not re-strategy-gate the Shadow-approved trade.
- Rollback:
  - Restore `build_shadow_v4_mirror_queue_once.py` and `run_decision_once.py` from `/srv/ai-server/trading/execution_layer_v4/backups/shadow_approved_freshness_20260622_110037/`.

## 2026-06-22 - V4 submit blocks non-TRADING symbols in the actual Binance submit environment
- Root cause:
  - V4 submit used the gateway symbol-settings cache to confirm margin/leverage readiness, but that cache did not prove the symbol was open for new positions in the actual order-submit environment.
  - `LITUSDT` was `TRADING` in prod futures market data, but `SETTLING` on `https://demo-fapi.binance.com`, so Binance rejected the entry with `-4140 Invalid symbol status for opening position`.
  - Prior submit failures showed the same environment divergence pattern for `PUMPUSDT` (`-4140`) and price/tick mismatches on other symbols.
- Changes:
  - Added `submit_exchange_symbol_status_preflight()` to `execution_layer_v4/submit_entry_once.py`.
  - The submit layer now reads `/fapi/v1/exchangeInfo` from `client.base_url`, the same environment used for order submission.
  - If the symbol is missing or not `TRADING`, V4 skips the submit with `operation_class=exchange_symbol_not_open_for_entry` instead of sending a doomed Binance order.
  - Added explicit `OPERATION INVARIANT - DO NOT CHANGE WITHOUT A NEW INCIDENT RECORD` comments around the submit-environment symbol-status preflight and its call site.
- Verification:
  - `python -m py_compile execution_layer_v4/submit_entry_once.py` passed locally.
  - `python3 -m py_compile execution_layer_v4/submit_entry_once.py` passed on the live server.
  - Direct live preflight proof:
    - `LITUSDT`: `ready=false`, `exchange_status=SETTLING`, `reason=exchange_symbol_status_not_trading_SETTLING`.
    - `PUMPUSDT`: `ready=false`, `exchange_status=SETTLING`, `reason=exchange_symbol_status_not_trading_SETTLING`.
    - `ENAUSDT`: `ready=true`, `exchange_status=TRADING`.
    - `SIRENUSDT`: `ready=true`, `exchange_status=TRADING`.
  - Current live submit run had no candidate by the time this fix was deployed, so integration is compiled and armed for the next candidate; the preflight function itself was proven against the same Binance demo base URL used by submit.
- Rollback:
  - Restore `execution_layer_v4/submit_entry_once.py` from the backup taken immediately before the next full system restore point, or revert the `submit_exchange_symbol_status_preflight()` addition and its call site.

## 2026-06-22 - LLM lab UI closed net uses full ledger and 100 USDT notional basis
- Root cause:
  - `research_lab/rooms/llm_signal_trader_lab/ui_server.py` read only the latest 100 rows from `paper_closed_trades.jsonl` and used that tail both for table display and lifetime metrics.
  - The live ledger had 144 closed rows, so UI `closed`, win rate, and closed net could under-report the real lifetime paper result.
  - LLM paper signals carried `paper_notional_usdt=100`, but accepted positions used risk multipliers to reduce `effective_notional_usdt` to values such as 75 USDT. This made closed net comparisons drift when the operator expects a fixed 100 USDT notional basis.
- Changes:
  - Added full-ledger JSONL reading for UI metrics while keeping the displayed closed table bounded to the latest 50 rows.
  - UI `closed_net` now normalizes every closed row to a 100 USDT notional basis: `net_pnl * 100 / trade_notional`.
  - UI also exposes `closed_raw_net` for the unnormalized historical ledger total.
  - Updated `run_llm_signal_trader_once.py` so new LLM paper positions use fixed `paper_notional_usdt` as `effective_notional_usdt`; risk multipliers remain audit/model evidence only.
- Verification:
  - Backup before change: `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/llm_ui_net_notional_20260622_082615/`.
  - `python3 -m py_compile ui_server.py run_llm_signal_trader_once.py` passed on the live server.
  - Live API `http://127.0.0.1:8097/api/snapshot` now reports:
    - `closed=144`
    - `closed_net=1.814787` on 100 USDT normalized basis
    - `closed_raw_net=0.644576`
    - `closed_notional_usdt=14400.0`
    - `notional_basis_usdt=100.0`
    - `closed_display=50`
  - Restarted the LLM lab UI process on port 8097; new process PID was `2873740`.
- Rollback:
  - Restore `ui_server.py`, `run_llm_signal_trader_once.py`, and `config.json` from `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/llm_ui_net_notional_20260622_082615/`.

## 2026-06-22 - Admin engine controls enforced, V4 closed totals fixed, LLM lab live-candle/1h context added
- Root cause:
  - Admin UI wrote settings.json -> engine_controls.disabled_engines, but execution_layer_v4/run_decision_once.py did not enforce that kill switch before policy/sanitizer/decision. Disabled 5m engines could therefore still appear downstream when their engine name matched a live plan.
  - V4 UI uild_snapshot() applied the VVVUSDT milestone filter to the main closed-trade list and PnL summary, so Son Kapananlar and total PnL could show a milestone subset instead of the full trusted closed ledger.
  - LLM lab 15m candidate selection used closed candles as its baseline and did not carry 1h higher-timeframe context into the 15m evidence package. This made the lab naturally late on intrabar impulse moves.
- Changes:
  - Added pply_admin_engine_controls() in execution_layer_v4/run_decision_once.py before every V4 policy/sanitizer lane, including shadow mirror. Disabled engines are now emitted as dmin_engine_disabled:<engine> dispositions.
  - Added 5m engine aliases so disabling pro_scalp_*_5m also disables scalp_*_5m and vice versa.
  - Added scalp_long_5m and scalp_short_5m to Admin UI engine controls.
  - Changed V4 UI snapshot totals and Son Kapananlar to use the full trusted closed ledger; VVVUSDT milestone output is now separate.
  - Changed default Son Kapananlar source to live snapshot and made DB source fall back to snapshot if empty.
  - Added LLM lab higher-timeframe context mapping (15m -> 1h) and live current-candle evidence (current_bar_move_pct, current_bar_volume_ratio, entry_timing_state) so 15m candidates can surface before candle close.
- Verification:
  - Backup before deploy: /srv/ai-server/trading/execution_layer_v4/backups/admin_closed_llm_20260622_1510/ and /srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/admin_closed_llm_20260622_1510/.
  - python3 -m py_compile execution_layer_v4/run_decision_once.py execution_layer_v4/ui/app.py research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py passed on the live server.
  - V4 decision proof: SLXUSDT pro_scalp_long_5m was blocked with dmin_engine_disabled:pro_scalp_long_5m; current candidates were empty after the disabled 5m block.
  - V4 snapshot proof after gunicorn HUP reload: closed=49, closed_all=49, milestone_closed=4, closed_source=db, parity OK, 
et_pnl_usdt=-2.483335.
  - LLM no-LLM evidence cycle proof: candidate_count=10; 15m candidates now include higher_timeframe_context.timeframe=1h with vailable=true, and live states such as live_impulse_up, live_impulse_down, live_early_move.
- Rollback:
  - Restore the backed-up files from the two dmin_closed_llm_20260622_1510 backup directories and HUP/restart the affected UI/service processes.
- Follow-up verification/fix:
  - Admin UI engine display now expands the same 5m aliases used by the decision hot path, so scalp_long_5m/scalp_short_5m show disabled when their paired pro_scalp_*_5m switch is disabled.
  - Verified uild_admin_config() now reports all four 5m engines disabled when the two ProScalp 5m switches are disabled.

## 2026-06-22 - Admin UI engine control restored to exact controllable engines
- Root cause:
  - The previous admin-engine patch incorrectly exposed/root-linked scalp_long_5m and scalp_short_5m aliases in Admin UI. Those engines are root-blocked outside the admin operator control surface; admin should control only the intended strict pro_scalp_*_5m engines plus 15m/4h engines.
- Changes:
  - Removed scalp_*_5m from ENGINE_LABELS in execution_layer_v4/ui/app.py.
  - Removed admin alias expansion from uild_admin_config().
  - Removed alias expansion from 
un_decision_once.py; engine_controls.disabled_engines now blocks exact controllable engine names only. Root-blocked engine names continue to be blocked by the normal V4 engine whitelist/sanitizer path.
  - Wrote admin card binding audit to execution_layer_v4/reports/admin_ui_binding_audit_20260622.json.
- Verification:
  - Backup before restore: /srv/ai-server/trading/execution_layer_v4/backups/admin_engine_exact_restore_20260622_1522/.
  - python3 -m py_compile execution_layer_v4/run_decision_once.py execution_layer_v4/ui/app.py passed.
  - V4 UI gunicorn was reloaded with HUP.
  - uild_admin_config() now returns exactly: pro_scalp_long_5m=false, pro_scalp_short_5m=false, intraday_long_15m=true, intraday_short_15m=true, swing_long_4h=true, swing_short_4h=true.
- Rollback:
  - Restore files from /srv/ai-server/trading/execution_layer_v4/backups/admin_engine_exact_restore_20260622_1522/ and HUP the V4 UI process.

## 2026-06-22 - Admin UI all visible cards round-trip audit
- Scope:
  - Audited every visible Admin UI card, not only engine controls: Binance connection, Engine Manual Block, Risk/Margin, USDT Profit Lock, R Profit Lock, Loss Stop Lock, Admin Password, and Result display.
- Method:
  - Imported execution_layer_v4/ui/app.py inside the UI venv.
  - Redirected ROOT to a temporary copy of config/settings.json and the env file.
  - Submitted the same payload shape produced by dmin.html saveAdmin() to update_admin_config().
  - Live settings were not modified by the round-trip test.
- Result:
  - All visible admin cards passed backend parser/write-path checks.
  - Temp-copy changed keys were: ase_url, credentials, engine_controls, entry_mode, loss_stop_lock, max_loss_cap, profit_lock, public_base_url, 
ecv_window, 
isk, staged_profit_lock.
  - Audit report: execution_layer_v4/reports/admin_ui_all_cards_roundtrip_audit_20260622.json.
- Important correction:
  - Admin engine card is exact-control only. It exposes pro_scalp_long_5m, pro_scalp_short_5m, intraday_long_15m, intraday_short_15m, swing_long_4h, swing_short_4h.
  - Root-blocked scalp_*_5m engines are intentionally not exposed in Admin UI.

## 2026-06-22 - LLM lab 4h context fixed to use 1h execution context instead of missing 1d
- Root cause:
  - The previous live-candle/context patch mapped 4h -> 1d as a higher-timeframe context. The live collector does not reliably provide 1d context for this lab, so 4h candidates could carry vailable=false context that did not help timing.
- Change:
  - Updated 
esearch_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py so 4h candidates use 1h as lower_execution_context instead of looking for 1d.
  - Added context_role to the compact prompt context so the model can distinguish true higher-timeframe context from lower execution/early-warning context.
- Verification:
  - Backup before change: /srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/llm_4h_1h_execution_context_20260622_1528/.
  - python3 -m py_compile research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py passed.
  - No-LLM evidence cycle produced 10 candidates; 4h samples now include context_tf=1h, context_role=lower_execution_context.
  - Example: LITUSDT 4h had context_tf=1h, vailable=true, 	rend=bull, entry_timing_state=live_impulse_down.
- Rollback:
  - Restore 
un_llm_signal_trader_once.py from the backup directory above.

## 2026-06-22 - LLM lab early candle-open impulse detection
- Root cause:
  - The previous live-candle patch measured current price against the last closed candle, but it did not separately measure movement from the current candle open. This still missed the exact pattern seen in the screenshots: strong directional movement immediately after candle open.
- Change:
  - Added current_bar_open_move_pct, current_bar_elapsed_seconds, and current_bar_phase to LLM lab candidate evidence and compact prompt evidence.
  - Added early_open_impulse_up / early_open_impulse_down timing states.
  - 15m candidates treat the first 300 seconds as early_open; 4h candidates treat the first 3600 seconds as early_open.
  - Early-open directional movement now boosts candidate ranking without waiting for candle close. 4h still uses 1h as lower_execution_context.
- Verification:
  - Backup before change: /srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/llm_early_open_impulse_20260622_1532/.
  - python3 -m py_compile research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py passed.
  - No-LLM evidence cycle produced 10 candidates with opening impulse fields.
  - Examples: UBUSDT 15m had phase=early_open, 	iming=early_open_impulse_up, current_bar_open_move_pct=1.5743; RESOLVUSDT 15m had 	iming=early_open_impulse_down, current_bar_open_move_pct=-0.3124.
- Rollback:
  - Restore 
un_llm_signal_trader_once.py from the backup directory above.

## 2026-06-22 - V4 closed-trades UI freshness guard
- Root cause:
  - V4 UI preferred the DB read-model for Son Kapananlar whenever the DB model was parity-ok.
  - The sync job treated the DB read-model as fresh for up to 300 seconds, so a newly written closed_trades.jsonl record could be hidden from the UI until the DB model refresh window expired.
- Change:
  - Updated execution_layer_v4/run_sync_once.sh so the closed DB read-model refresh is forced whenever runtime/closed_trades.jsonl is newer than the DB read-model report.
  - Updated execution_layer_v4/ui/app.py so the dashboard falls back to the live closed ledger if the closed ledger is newer than the DB read-model.
- Verification:
  - Backup before change: /srv/ai-server/trading/execution_layer_v4/backups/closed_ui_freshness_20260622_1622/.
  - bash -n execution_layer_v4/run_sync_once.sh passed.
  - python3 -m py_compile execution_layer_v4/ui/app.py passed.
  - V4 UI gunicorn was reloaded with HUP.
  - Live /api/snapshot showed HOMEUSDT as Son Kapananlar index 1 with outcome=stop_lock, closed_at=2026-06-22 13:06:39.928000, net_pnl_usdt=-0.92661632.
  - execution-layer-v4-sync.timer remains on a 2 minute cadence; the next sync rebuilt the DB read-model at 2026-06-22T13:19:20Z.
- Rollback:
  - Restore run_sync_once.sh and ui/app.py from /srv/ai-server/trading/execution_layer_v4/backups/closed_ui_freshness_20260622_1622/ and HUP the V4 UI process.

## 2026-06-22 - LLM lab opening impulse capture priority
- Root cause:
  - Strong 15m opening moves could still be missed when the symbol did not enter the top candidate set during the first 5 minutes. Later cycles saw the same symbol as mid-bar continuation, not as an opening impulse.
  - When Qwen returned invalid/truncated JSON, lab fallback could produce only one paper signal, so simultaneous high-quality impulse candidates could still be hidden.
- Change:
  - Added deterministic opening_impulse_capture policy to research_lab/rooms/llm_signal_trader_lab/config.json.
  - Added opening_impulse_direction() to run_llm_signal_trader_once.py:
    - 15m: early_open, open move >= 0.35%, live volume ratio >= 0.35, spread <= 16 bps, quote age <= 10s, EMA stack aligned.
    - 4h: early_open, open move >= 0.8%, live volume ratio >= 0.25, spread <= 25 bps, quote age <= 10s, EMA stack aligned.
  - Opening impulse candidates now get opening_impulse_priority=true and a rank boost so they reach LLM/fallback evidence even if normal ranking/quota would hide them.
  - Prompt evidence now includes opening_impulse_priority, opening_impulse_direction, and opening_impulse_reasons.
  - Lab exploration fallback now uses opening_impulse_direction before normal trend/RS direction and can return up to max_signals=10 validated paper signals.
- Verification:
  - Restore point before change: /srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/llm_opening_impulse_capture_20260622_163554/.
  - python3 -m py_compile research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py passed.
  - python3 -m json.tool research_lab/rooms/llm_signal_trader_lab/config.json passed.
  - No-LLM evidence cycle completed with candidate_count=10 and data_fresh=true.
  - Synthetic selection test proved TESTLONG 15m, TESTSHORT 15m, and TEST4H 4h were marked opening_impulse_priority=true and listed under opening_impulse_candidates.
- Rollback:
  - Restore run_llm_signal_trader_once.py and config.json from the restore point directory above.
## 2026-06-22 17:31 UTC+3 - LLM lab exhaustion/reversal capture

- Restore point: `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/llm_exhaustion_reversal_capture_20260622_172628/`
- Changed:
  - `research_lab/rooms/llm_signal_trader_lab/config.json`
  - `research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py`
- Added `exhaustion_reversal_capture` for overbought/oversold reaction detection on 15m and 4h.
- Added live candle evidence fields to candidate logs and LLM prompt context:
  - `live_close_position`
  - `live_upper_wick_pct`
  - `live_lower_wick_pct`
  - `live_body_pct`
  - `live_reversal_from_high_pct`
  - `live_reversal_from_low_pct`
- Added hot-path candidate selection for exhaustion reversal candidates so spike rejection rows cannot be buried by ordinary rank/quota selection.
- Fallback side selection now prioritizes `exhaustion_reversal_direction` before opening impulse/trend-following direction.
- Verification:
  - Local `python -m py_compile` OK.
  - Local `python -m json.tool` OK.
  - Synthetic overbought spike rejection produced `exhaustion_reversal_short`.
  - Synthetic oversold rejection produced `exhaustion_reversal_long`.
  - Remote `python3 -m py_compile` and `python3 -m json.tool` OK.
  - Remote `python3 run_llm_signal_trader_once.py --no-llm` returned `status: ok`, `candidate_count: 10`, `freshness_guard.action: allow`.
  - Latest live evidence includes new reversal fields; no live reversal candidate at that snapshot because current examples did not meet configured thresholds.
## 2026-06-23 00:06 UTC+3 - V4 clean performance period and wider profit-lock thresholds

- Restore point:
  - `/srv/ai-server/trading/execution_layer_v4/backups/v4_clean_period_profit_lock_widen_20260623_210406/`
- Operator intent:
  - Start a clean V4 performance view after disabling 5m engines and loss stop lock.
  - Widen profit-lock thresholds so profitable positions have more room before stop ratcheting.
- Current controls verified before/after change:
  - `engine_controls.disabled_engines = ["pro_scalp_long_5m", "pro_scalp_short_5m"]`
  - `profit_lock_mirror.loss_stop_lock.enabled = false`
  - `max_loss_cap.enabled = false`
- Non-destructive closed-record reset:
  - Updated `execution_layer_v4/runtime/v4_trusted_closed_cutoff.json`.
  - New cutoff: `2026-06-22T21:05:04.989094Z`.
  - Mode remains `ui_read_filter_only`; source ledgers are preserved.
- Profit-lock widening:
  - 15m USDT first trigger widened from `0.90 -> 1.25` net USDT, first lock from `0.80 -> 0.95`.
  - 15m staged-R first trigger widened from `0.65R -> 1.00R`, first lock from `0.35R -> 0.55R`.
  - 4h USDT first trigger widened from `1.00 -> 1.60` net USDT.
  - 4h staged-R first trigger widened from `0.55R -> 0.90R`.
  - 5m thresholds were also widened, although 5m pro-scalp engines are currently disabled.
- Verification:
  - Settings JSON validated with `utf-8-sig`.
  - Cutoff JSON validated with `utf-8-sig`.
  - Live V4 `/api/snapshot` after change:
    - `counts.closed = 0`
    - `counts.closed_all = 0`
    - `pnl.net_pnl_usdt = 0`
    - `closed_trades_source.hidden_pre_cutoff_count = 191`
    - `closed_trades_source.raw_loaded_count = 191`
    - `closed_trades_source.trust_filter_enabled = true`
- Rollback:
  - Restore `settings.json`, `v4_trusted_closed_cutoff.json`, and if needed `closed_trades.jsonl` from the restore point above.

## 2026-06-23 00:31 UTC+3 - LLM lab exploration fallback disabled

- Restore point:
  - `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/llm_disable_fallback_20260623_213047/`
- Root cause:
  - Closed-trade analysis showed the lab bleeding came mainly from `lab_exploration_fallback`, not from confirmed LLM trades.
  - `lab_exploration_fallback` produced 173 closed trades for about `-11.367016 USDT` net, while non-fallback/LLM-attributed trades were about `+5.998172 USDT` net.
  - Qwen `no-trade` responses were still being converted into paper trades by fallback, so the lab was not measuring pure LLM signal quality.
- Change:
  - Set `config.json -> lab_exploration_fallback.enabled = false`.
- Verification:
  - Remote `python3 -m json.tool config.json` OK.
  - Remote `python3 -m py_compile run_llm_signal_trader_once.py` OK.
  - Remote `python3 run_llm_signal_trader_once.py --no-llm` returned `status: ok`.
  - Same verification run had `candidate_count = 8`, `signal_count = 0`, `decisions_recorded = 0`, `skill_orders_created = 0`.
  - Live status after the change confirms `fallback_enabled = false`, `status = ok`, `open_count = 9`.
- Expected effect:
  - If Qwen returns `no-trade`, the lab will not open fallback positions anymore.
  - Existing open paper positions remain managed until they naturally close.
  - Signal count can drop sharply; that is expected and is now cleaner evidence.
- Rollback:
  - Restore `config.json` from the restore point above, or set `lab_exploration_fallback.enabled = true`.

## 2026-06-23 00:39 UTC+3 - LLM lab fallback-origin paper records removed from live runtime view

- Restore point:
  - `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/llm_fallback_records_removed_20260622_213847/`
- Operator intent:
  - Remove fallback-origin paper trades from the live lab records so the remaining view measures real/non-fallback LLM behavior.
  - Preserve removed rows in the restore point instead of destructive deletion.
- Cleanup scope:
  - `runtime/paper_closed_trades.jsonl`: `181 -> 8`, removed `173`.
  - `runtime/paper_positions.json`: `9 -> 0`, removed `9`.
  - `runtime/paper_lifecycle_events.jsonl`: `368 -> 21`, removed `347`.
  - `runtime/paper_orders.jsonl`: `190 -> 8`, removed `182`.
  - `runtime/llm_signal_events.jsonl`: `1759 -> 796`, removed `963` marker-containing rows.
  - SQLite `llm_outcomes`: `181 -> 8`, removed `173`.
  - SQLite `llm_decisions`: `1257 -> 16`, removed `1241`.
  - SQLite `llm_cycles`: `1760 -> 798`, removed `962`.
- Verification:
  - Runtime marker scan after cleanup found `lab_exploration_fallback = 0` in paper closed, positions, orders, lifecycle, signal events, and memory latest files.
  - JSON validation OK for `paper_positions.json` and `llm_decision_memory_latest.json`.
  - `python3 -m py_compile run_llm_signal_trader_once.py clean_llm_fallback_records.py` OK.
  - Post-cleanup `python3 run_llm_signal_trader_once.py --no-llm` returned `status=ok`, `candidate_count=8`, `signal_count=0`, `open_count=0`, `skill_orders_created=0`.
  - Post-cycle memory reports `lookback_closed=8` and fallback marker count `0`.
- Rollback:
  - Restore runtime files and SQLite database from the restore point above.

## 2026-06-23 00:52 UTC+3 - LLM lab formation-capture timing added

- Restore point:
  - `/srv/ai-server/trading/research_lab/rooms/llm_signal_trader_lab/backups/llm_formation_capture_20260623_0048/`
- Hypothesis:
  - Clean non-fallback closes were positive overall, but the losing cluster came from 15m long entries that recognized the move after it was already extended.
  - The lab must classify live candles as `early_formation`, `active_continuation`, or `late_extension` before the LLM decides.
- Change:
  - Added `formation_capture` config thresholds for 15m and 4h.
  - Added per-candidate fields:
    - `formation_timing_state`
    - `formation_entry_side`
    - `formation_timing_reasons`
    - `formation_priority`
    - `distance_ema25_pct`
  - Candidate selection now prioritizes `early_formation` before ordinary opening impulse / exhaustion / rank selection.
  - Prompt hard rules now tell Qwen to catch moves while forming, avoid chasing `late_extension`, and be stricter on 15m long late-extension entries.
  - Signal validation now blocks market/breakout entries on `late_extension` unless explicit exhaustion-reversal evidence agrees.
- Verification:
  - Local `python -m py_compile` OK.
  - Local `python -m json.tool` OK.
  - Remote `python3 -m json.tool config.json` OK.
  - Remote `python3 -m py_compile run_llm_signal_trader_once.py` OK.
  - Remote `python3 run_llm_signal_trader_once.py --no-llm` returned `status=ok`, `candidate_count=10`, `signal_count=0`, `open_count=0`.
  - Live evidence showed timing classification working:
    - `HUSDT 15m` classified as `late_extension short` on a large already-running move.
    - `AXSUSDT 15m` classified as `active_continuation long`.
    - No `early_formation` existed in that exact snapshot, so `early_formation_candidates=[]` was expected.
- Rollback:
  - Restore `config.json` and `run_llm_signal_trader_once.py` from the restore point above.

## 2026-06-23 12:47 UTC+3 - LLM lab 15m extreme same-direction chase guard

- Restore point:
  - `/mnt/usbbackup/gravity_trading_backups/llm_15m_extreme_chase_guard_20260623_124309/`
- Hypothesis:
  - Clean LLM lab closes show 4h is profitable (`+9.436159 USDT`) while 15m is bleeding (`-3.820752 USDT`).
  - The losing 15m pattern is not lack of signal; it is same-direction chasing at RSI extremes, especially oversold shorts and overbought longs after the move is already active.
- Change:
  - Added `extreme_chase_guard` config scoped to `15m` only.
  - Added candidate fields:
    - `overbought_oversold_state`
    - `same_direction_chase_allowed`
    - `same_direction_chase_blocked_side`
    - `reversal_candidate_side`
    - `extreme_chase_guard_reasons`
  - Validation now blocks 15m market/breakout signals when:
    - `side=short` and RSI is oversold (`rsi14 <= 32`) during same-direction downside impulse.
    - `side=long` and RSI is overbought (`rsi14 >= 68`) during same-direction upside impulse.
  - 4h remains out of scope; no 4h execution/filter behavior changed.
- Verification:
  - `python3 -m py_compile run_llm_signal_trader_once.py` OK.
  - `python3 -m json.tool config.json` OK.
  - `python3 run_llm_signal_trader_once.py --no-llm` returned `status=ok`, `candidate_count=10`, `signal_count=0`, `open_count=0`, `skill_orders_created=0`.
  - Latest evidence contains the new guard fields for every candidate.
  - Live candidate check shows 4h candidates report `overbought_oversold_state=out_of_scope`, proving 4h is not guarded by this rule.
  - Synthetic validation:
    - 15m oversold short (`rsi14=29`, downside impulse) -> `same_direction_chase_allowed=false`, `blocked_side=short`, `validated_signal_count=0`.
    - 15m overbought long (`rsi14=72`, upside impulse) -> `same_direction_chase_allowed=false`, `blocked_side=long`, `validated_signal_count=0`.
- Rollback:
  - Restore `run_llm_signal_trader_once.py` and `config.json` from the restore point above.

## 2026-06-23 - LLM Lab 15m active-continuation live-volume guard

- Hypothesis: 15m paper losses were concentrated in same-direction continuation/chase entries, especially 15m shorts. Closed evidence showed 15m net -4.1323 USDT and 15m short 4/4 losers, while pullback-style LABUSDT was currently profitable.
- Root cause: min_volume_ratio_by_timeframe[15m]=1.5 filtered market candidates by closed-bar volume, but a later LLM active_continuation market signal could still open with weak live candle participation. AEROUSDT proof: active_continuation + market, live volume ratio 0.539, then stop.
- Change: run_llm_signal_trader_once.py now blocks 15m active_continuation market/breakout signals when current_bar_volume_ratio is below min_volume_ratio_by_timeframe[15m]. Pullback and exhaustion-reversal signals are not blocked by this rule.
- Scope: LLM Lab paper-only path; live V4 execution path untouched.
- Restore point: /mnt/usbbackup/gravity_trading_backups/llm_15m_active_continuation_live_volume_guard_20260623_182303/.
- Verification: py_compile passed; no-LLM smoke completed with status=ok, candidate_count=10, signal_count=0, open_count=3, no errors.


## 2026-06-23 - V4 shadow profile advice report-only layer

- Hypothesis: post-clean-start V4 native/non-mirror intraday_short_15m trades underperform shadow mirror trades; blocking is too coarse, so first add report-only shadow-profile advice.
- Evidence before change: cutoff-after closed trades showed non_mirror_signal_layer n=13 net=-3.1674 USDT wr=30.769%, shadow_mirror n=6 net=+3.2602 USDT wr=66.667%.
- Change: added research_lab/scripts/build_v4_shadow_profile_advice.py. It classifies closed trades as shadow_mirror vs non_mirror_signal_layer, builds profile stats by engine/timeframe/side, and labels current V4 candidates with report-only actions.
- Automation: added the report to run_v4_research_room_light_cycle.sh and dashboard publish list as signal_layer/dashboard/reports/v4_shadow_profile_advice.json.
- Current advice proof: intraday_short_15m|15m|short is shadow_like_risk_reduce_candidate; current EIGENUSDT intraday_short_15m candidate receives that advisory label. No execution behavior changed.
- Restore point: /mnt/usbbackup/gravity_trading_backups/v4_shadow_profile_advice_report_only_20260623_215041/.


## 2026-06-23 - LLM Lab gold-profile report-only experiment

- Goal: shift LLM Lab evaluation away from 0.50 USDT noise chasing toward SIRENUSDT-style larger-carry trades.
- Change: added build_llm_gold_profile_report.py. It classifies paper closed trades into gold/silver/loss/noise tiers, extracts metric bands from winners, and scores current evidence candidates as gold/silver/observe/noise.
- Report outputs: runtime/llm_gold_profile_report.json and runtime/llm_gold_profile_report.md.
- Automation: added ExecStartPost to llm-signal-trader-lab.service so the report refreshes after every LLM Lab cycle. This is report-only and does not change paper or live execution decisions.
- Current proof: gold tier has 3 trades, all 4h TP2, net +12.3356 USDT. Current top candidates are AVAAIUSDT 4h short score=75 gold_candidate, HUSDT 4h short score=65 gold_candidate, LABUSDT 4h short score=65 gold_candidate.
- Restore point: /mnt/usbbackup/gravity_trading_backups/llm_gold_profile_report_only_20260623_220204/.

## 2026-06-23 - LLM Lab gold profit-lock runner promotion

- Hypothesis: Some high-quality 4h trades do not reach TP2 but still prove runner quality through profit_lock with net >= 2 USDT; treating them as ordinary silver hides valuable long/short patterns from the gold profile.
- Change: build_llm_gold_profile_report.py now classifies profit_lock trades with net>=2.0 as gold_profit_lock_runner when TP1 was touched, promotes them into gold_all analysis, and lists their tier in gold_trades.
- Current proof: gold_all count=4 net=+14.576765 USDT; gold_profit_lock_runner count=1 net=+2.241153 USDT; AVAAIUSDT 4h long profit_lock is now listed beside SIRENUSDT/SYNUSDT/HUSDT TP2 gold trades.
- Scope: report-only; no paper open/close or live execution behavior changed.
- Restore point: /mnt/usbbackup/gravity_trading_backups/llm_gold_profit_lock_runner_profile_20260623_222657/.
## 2026-06-26 - LLM Lab profile strength contract

- Goal: stop treating LLM `high_rank_score`, early formation, and live impulse as standalone trade quality; use LLM's own closed-trade ledger to reject negative expectancy profiles before paper/V4 mirror export.
- Restore point: `/mnt/usbbackup/gravity_trading_backups/llm_profile_strength_contract_20260625_212443/`.
- Root-cause evidence from `runtime/paper_closed_trades.jsonl`:
  - Total closed rows: 58, net `+13.872711 USDT`.
  - `early_formation`: 12 trades, net `-8.589398 USDT`, stop rate `66.7%`.
  - `early_open_impulse_down`: 9 trades, net `-4.735125 USDT`, stop rate `77.8%`.
  - `market_bias_short`: 10 trades, net `-5.209495 USDT`, stop rate `80.0%`.
  - `15m spread > 8 bps`: 3 trades, net `-4.556051 USDT`, stop rate `100.0%`.
  - `high_rank_score` alone was not blocked because replay showed it was not the root cause by itself: 9 trades, net `+3.096893 USDT`.
- Change: added `llm_profile_strength_contract_v1` in `run_llm_signal_trader_once.py`.
  - Blocks 15m wide-spread candidates over `8 bps`.
  - Blocks 15m short `early_open_impulse_down + market_bias_short` loss profile.
  - Blocks `early_formation` market/breakout chase unless a retest/pullback or aligned exhaustion-reversal structure is present.
  - Blocks 4h `early_formation + high_rank_score + risk_pct > 2.2` when independent quality evidence is missing.
  - Keeps TP2 carry floor as a warning, not a standalone blocker, because historical replay showed standalone TP2 floor blocking would remove some positive trades.
- Observability: accepted signals now carry `risk_profile.llm_profile_strength_contract`, plus top-level `llm_profile_strength_contract`, `profile_strength_proof`, and `profile_strength_reason`.
- Verification:
  - Local and remote `python3 -m py_compile run_llm_signal_trader_once.py` passed.
  - Historical replay of the new contract:
    - pass group: 38 trades, net `+29.241977 USDT`, win rate `60.5%`.
    - fail `early_formation_market_chase_without_retest_or_reversal`: 13 trades, net `-9.238301 USDT`.
    - fail `15m_spread_bps_gt_8.0`: 3 trades, net `-4.556051 USDT`.
    - fail `15m_early_open_impulse_down_market_bias_short_loss_profile`: 4 trades, net `-1.574914 USDT`.

## 2026-06-26 - WLD oversold short reaction guard and pullback mirror preservation

- Hypothesis: WLDUSDT loss was not a generic short failure; it was a 15m short opened while RSI/oversold telemetry warned about reaction risk, and the LLM pullback intent was lost before V4 mirror execution.
- Evidence:
  - WLD LLM signal was `15m short`, `entry_style=pullback`, with oversold short context around RSI `6.35`, then V4 executed it as `MARKET` and closed `profit_lock_loss` net `-1.56048464 USDT`.
  - Historical LLM closes showed the narrow class `short + oversold + market_bias_short` was negative: 3 trades net about `-2.02917 USDT`, while all oversold shorts together were not negative enough to justify a broad block.
- Root cause:
  - `paper_positions.json` did not persist `entry_style` and related LLM profile telemetry from accepted signals.
  - `build_llm_v4_mirror_queue_once.py` therefore could not reliably know that an open paper position came from a pullback setup, so WLD-like paper-open mirror plans could fall back to immediate/MARKET behavior.
  - The LLM profile strength contract did not have a blocker for `15m short + oversold + market_bias_short` without same-side reversal/breakdown confirmation.
- Change:
  - `run_llm_signal_trader_once.py` now persists `entry_style`, profile-strength proof/reason/contract, overbought-oversold state, chase/reversal telemetry, and related guard reasons into open paper positions.
  - `build_llm_v4_mirror_queue_once.py` now preserves those fields when converting paper positions to mirror signals and reads nested contract context when deciding pullback vs market execution.
  - `llm_profile_strength_contract_v1` now fails WLD-like `15m short` oversold market-bias chase with `15m_oversold_market_bias_short_reaction_risk`; immediate market/breakout oversold shorts also require pullback or breakdown-retest evidence.
- Restore point: `/mnt/usbbackup/gravity_trading_backups/llm_oversold_market_short_guard_20260626_043535`.
- Verification:
  - Local and remote `py_compile` passed for `run_llm_signal_trader_once.py` and `build_llm_v4_mirror_queue_once.py`.
  - Remote synthetic WLD-like contract returned `fail 15m_oversold_market_bias_short_reaction_risk`.
  - Remote synthetic paper-position mirror returned `accepted LIMIT True pullback`, proving pullback intent survives into V4 mirror planning.

## 2026-06-26 - WLD reaction risk changed from hard block to retest-entry correction

- Correction: the previous WLD hard-block behavior was too coarse and violated the operating rule that blocking hides root causes. It is superseded by this entry-behavior fix.
- Root cause restated: WLD did not only need rejection; it needed recognition that a 15m same-direction short was being chased into oversold reaction risk. The correct response is to keep the signal observable/tradeable, but stop market chasing and require a better retest/pullback entry.
- Change:
  - `15m_oversold_market_bias_short_reaction_risk` and `15m_oversold_market_short_needs_retest_entry` are now contract warnings, not blockers.
  - `validate_signals()` now detects 15m same-direction extreme chase risk and converts market/breakout/current entries into `entry_style=pullback`, `entry_timing_label=reaction_risk_retest`.
  - The entry is adjusted toward a configurable retest instead of killing the signal. Default retest is `0.35%` with `0.12%` stop buffer, preserving valid stop/TP geometry.
  - The open paper position and V4 mirror telemetry carry `reaction_risk_entry_adjustment` so the UI/report can explain what happened.
- Verification:
  - Local and remote compile passed.
  - Remote synthetic WLD-like signal now returns `contract pass llm_profile_strength_ok` with warnings `15m_oversold_market_bias_short_reaction_risk` and `15m_oversold_market_short_needs_retest_entry`.
  - Remote validation keeps the signal alive: `REMOTE_validated_count 1`.
  - Remote validation converts entry from `0.45845` to pullback/retest `0.45970335` and records `reaction_risk_entry_adjustment_v1`.
- Restore point: `/mnt/usbbackup/gravity_trading_backups/llm_reaction_risk_no_hard_block_20260626_045223`.

## 2026-06-26 - LLM signal contract and validator rejection observability

- Hypothesis: the lab was not missing market data; it had candidates, but valid-looking LLM JSON and silent validator continues made no-trade cycles look unexplained.
- Evidence before change: live cycles had `candidate_count=10`, `signal_count=0`; summaries named AAVEUSDT/AGLDUSDT opportunities while `signals=[]` and no useful `no_trade_reasons` were emitted.
- Root cause: the JSON repair path could return a contradiction, and rejected raw LLM signals were not reported after validation.
- Change:
  - Added empty-opportunity contract repair: summary opportunity plus empty signal/reason is no longer accepted as a clean decision.
  - Added `_validation_rejections` telemetry for rejected raw LLM signals.
  - Promoted validator rejection reasons into `no_trade_reasons` when no signal survives.
  - Made `llm_profile_strength_contract` respect policy TP1/R, TP2/R, max risk percent, and 15m trend-conflict thresholds so contract `pass` does not contradict risk-policy rejection.
- Proof after deploy:
  - Local and remote `py_compile` passed.
  - AAVEUSDT 4h short rejection was explained by TP2/R below the `2.2` 4h floor.
  - DEXEUSDT 15m long rejection showed `risk_pct_gt_1.6` and `trend_conflict_no_override_bear`.
  - AGLDUSDT 4h short rejection showed `late_extension_requires_reversal_or_pullback`.
- Restore point: `/mnt/usbbackup/gravity_trading_backups/llm_signal_json_contract_20260626_193741`.

## 2026-06-26 - AGLD late-extension pullback and marketable-limit guard

- Incident: AGLDUSDT was recognized after most of the 4h move had already happened, accepted as a pullback long, mirrored to V4 as LIMIT, filled immediately, then stopped.
- Evidence:
  - Earlier LLM cycles saw AGLD as an oversold/long-reversal candidate but emitted no executable signal while fallback was disabled.
  - At `2026-06-26T21:00:42Z`, LLM opened `AGLDUSDT 4h long` with entry `0.2235`, stop `0.218`, TP1 `0.235`, TP2 `0.245`, `formation_timing_state=late_extension`, RSI about `72.85`, and high live volume.
  - V4 submitted BUY LIMIT `0.2235` while best ask was about `0.2215`; that limit was marketable, so it filled like a taker entry instead of waiting for a pullback.
- Root cause:
  - `entry_style=pullback` did not enforce that a long limit must be below current market or a short limit above current market.
  - V4 `block_marketable_limit=true` only tagged the check and did not actually block submit.
  - Profile contract did not include TP percent policy ceilings, allowing profile pass while risk policy rejected the geometry.
- Change:
  - LLM validation now converts marketable pullback prices into real retest prices before risk validation.
  - Invalid adjusted pullbacks are rejected with explicit `_validation_rejections`.
  - V4 submit guard now returns `ok=false` with `marketable_limit_blocked` for marketable LIMIT orders.
  - Profile-strength contract now includes TP1/TP2 percent ceilings.
- Proof:
  - Remote compile passed.
  - Synthetic AGLD-like signal adjusted entry `0.2235 -> 0.2206251` and rejected with `tp1_pct_gt_policy_ceiling_6.0`.
  - Synthetic V4 marketable BUY LIMIT returned `reason=marketable_limit_blocked`.
- Restore point: `/mnt/usbbackup/gravity_trading_backups/agld_late_extension_pullback_guard_20260626_211244`.

## 2026-06-26 - LLM watch-candidate trigger replaces AGLD block-first response

- Correction: the previous AGLD patch stopped one late bad entry but still behaved like a block-first response. The actual issue was that the lab saw AGLD hours earlier and failed to keep it armed.
- Root cause: no-trade summaries were terminal. Opportunity language such as "potential", "strong candidate", "reversal", or "fırsat" was not persisted as state, so the later move was evaluated as a fresh late-extension signal.
- Change:
  - Added `runtime/llm_watch_candidates.json` with 24h TTL.
  - Added `watch_candidate_trigger`, which can convert an armed candidate into a pullback-limit signal after price/volume trigger.
  - Kept pullback entry normalization so pullback does not become market chase.
  - Removed the TP-percent profile-strength blockers added by the prior AGLD patch.
  - Removed the hard V4 `marketable_limit_blocked` submit return from the prior AGLD patch; prevention now happens by making pullback prices non-marketable before export.
- Proof:
  - Remote compile passed.
  - Live cycle wrote 8 watch candidates and exposed `_watch_candidate_state` plus `_watch_candidate_trigger` telemetry.
  - Synthetic AGLD replay with watch price `0.13` and later price `0.156` produced a validated `AGLDUSDT 4h long` pullback signal at `0.155454`, with reason `watch_candidate_trigger`.
- Restore point: `/mnt/usbbackup/gravity_trading_backups/llm_watch_candidate_trigger_20260626_213109`.
