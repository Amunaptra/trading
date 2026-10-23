# Trading System Full Handoff - Execution V3/V4, Shadow, Experimental, Research, LLM

Generated: 2026-06-01  
Server: `192.168.8.61`  
SSH user: `ollama`  
Primary root: `/srv/ai-server/trading`  
Important correction: live root is `/srv/ai-server/trading`, not `/srv/trading` and not `/srv/ai_server/trading`.

This document is a handoff journal for a new session or engineer. It describes what was found, what was built, what is currently running, what each major file/service does, and how the layers relate.

No Binance API key/secret values are included here. Secret paths are documented, but secret contents are intentionally omitted.

---

## 1. Current High-Level State

The trading stack is now organized around these layers:

1. `ws_collector`
   - Pulls live Binance Futures market data.
   - Feeds signal/shadow systems through HTTP/API and runtime data.

2. `signal_layer`
   - Generates raw signals, engine decisions, tradeable/shadow plans.
   - Owns original engine logic, policy/sanitizer behavior, shadow tracker, experimental tracker.
   - Execution should not invent strategy here. It consumes signal outputs.

3. `execution_layer_v3`
   - Earlier clean execution rebuild attempt.
   - Kept as legacy/reference.
   - Stopped/not the current active execution path.

4. `execution_layer_v4`
   - Current active execution layer.
   - Reads signal decisions and shadow-derived candidate context.
   - Executes on Binance Futures demo.
   - Manages entry, fill sync, stop/TP protection, profit lock stop movement, orphan cleanup, closed trade sync, UI/admin.

5. `research_lab`
   - Research-only intelligence layer.
   - Builds BTC/ETH context, market flow, policy truth, sentiment, LLM evidence/reporting, V4 room, shadow-vs-V4 comparison.
   - Current rule: research produces telemetry/advice only. It does not automatically gate execution.

6. `ui_layer`
   - Unified Flask hub on port `8740`.
   - Links V4 UI, shadow UI, experimental UI, collector UI and shows compact research/sentiment health.

7. Full backup
   - Current full backup update is running to USB.
   - Target backup folder: `/mnt/usbbackup/trading_full_backup_20260531_040438`

---

## 2. Live URLs

Use these from LAN/Tailscale with the proper host/IP:

- V4 Execution UI: `http://192.168.8.61:8094`
- V4 Admin: `http://192.168.8.61:8094/admin`
- Shadow/Research dashboard server: `http://192.168.8.61:8721`
- Research Intelligence page: `http://192.168.8.61:8721/dashboard/research_intelligence.html`
- Hub UI: `http://192.168.8.61:8740`
- Collector API: `http://192.168.8.61:8000`

Note: hub links were adjusted to avoid hardcoded LAN-only links where possible. If using another interface, prefer entering via the hub URL for that interface.

---

## 3. Major Design Decisions From V3 To Current

### 3.1 Initial Problem

The old execution layers were not simply "not working"; they were too complex and fragile. V1/V2 had many scripts, audits, backup files and flags. The problem was state fragmentation:

- entry
- fill confirmation
- exchange truth
- protection orders
- profit lock
- closed sync
- orphan cleanup
- UI/reporting

were spread across too many side-effect scripts.

### 3.2 V3 Decision

V3 was created to be simpler:

- read `signal_layer/runtime/tradeable_plans.json`
- validate plan
- set margin/leverage
- calculate quantity
- submit entry
- confirm fill
- place stop/TP
- reconcile
- keep one state/ledger truth

Important V3 principle: execution does not create trading ideas. It consumes signal layer output.

V3 root:

```bash
/srv/ai-server/trading/execution_layer_v3
```

V3 is now legacy/stopped. It exists for reference, but the active system moved to V4.

### 3.3 Why V4 Was Built

V4 was introduced after we decided that:

- V3 should not be mutated endlessly.
- Signal layer and V3 should remain untouched for comparison.
- V4 should be independent except for accepted signal-layer dependency.
- V4 should eventually be able to trade live/demo without relying on older execution folders.
- V4 should include pro scalp 5m, intraday 15m and swing 4h.

Accepted external dependency:

- Signal layer outputs are legitimate input.

Rejected dependency:

- V4 should not depend on V1/V2/V3 runtime internals.

V4 now uses its own:

- config
- secrets env
- Binance client
- runtime files
- UI
- admin panel
- lifecycle
- closed ledger
- quality telemetry

---

## 4. Active Execution V4

Root:

```bash
/srv/ai-server/trading/execution_layer_v4
```

### 4.1 Current V4 Mode

From `/srv/ai-server/trading/execution_layer_v4/config/settings.json`:

- `mode`: `demo_live_orders`
- `environment`: `binance_futures_demo`
- `base_url`: `https://demo-fapi.binance.com`
- `public_base_url`: `https://fapi.binance.com`
- `order_submit_enabled`: `true`
- `private_read_enabled`: `true`
- `entry_mode`: `market`
- `one_way_mode_only`: `true`
- `working_type`: `MARK_PRICE`
- `allowed_timeframes`: `5m`, `15m`, `4h`
- `max_open_positions`: `10`
- `margin_type`: `ISOLATED`
- configured risk currently shows:
  - `leverage`: `10`
  - `default_margin_usdt`: `10`
  - `default_notional_usdt`: `100`

Admin panel can change these operational settings without code edits. Earlier there was discussion of `20 USDT / 5x`; the live settings must always be verified in `config/settings.json` or admin UI before assuming.

### 4.2 V4 Admin Controls

V4 Admin:

```text
http://192.168.8.61:8094/admin
```

Purpose:

- edit Binance demo endpoint/env-related config path behavior
- control engine blocks:
  - `pro_scalp_long_5m`
  - `pro_scalp_short_5m`
  - `intraday_long_15m`
  - `intraday_short_15m`
  - `swing_long_4h`
  - `swing_short_4h`
- control margin size
- control leverage
- control margin type `ISOLATED` / `CROSS`
- control entry mode where exposed
- change admin password

Admin auth is not stored in plain HTML. Auth data:

```bash
/srv/ai-server/trading/execution_layer_v4/secrets/admin_auth.json
```

Binance credential env path:

```bash
/srv/ai-server/trading/execution_layer_v4/secrets/binance_futures_trade.env
```

Do not paste secrets into handoff files.

### 4.3 Current Engine Blocks

At the time of this handoff, settings include:

```json
"engine_controls": {
  "disabled_engines": [
    "intraday_long_15m",
    "pro_scalp_long_5m"
  ]
}
```

User later said all 5m entries were blocked manually; verify current admin state before trading decisions.

### 4.4 V4 Entry Flow

V4 high-level sequence:

1. signal layer cycle writes/updates signal readiness.
2. `execution-layer-v4-signal-ready.path` detects:

```bash
/srv/ai-server/trading/signal_layer/runtime/signal_tradeable_ready_at.txt
```

3. path triggers:

```bash
execution-layer-v4-signal-ready.service
```

4. service runs:

```bash
/srv/ai-server/trading/execution_layer_v4/run_signal_ready_chain_once.sh
```

5. chain runs V4 decision and, if allowed, entry submit.

Relevant files:

- `run_signal_ready_chain_once.sh`
  - main entry chain invoked when signal layer has fresh output.
- `run_decision_once.py`
  - reads signal layer decisions/latest cycle.
  - applies V4 sanitizer/policy/mode/risk/engine controls.
  - creates `runtime/execution_candidates.json`.
  - creates `runtime/latest_order_intent.json`.
  - appends decision quality telemetry.
- `submit_entry_once.py`
  - submits entry to Binance demo if candidate is valid and submit is enabled.
  - sets leverage/margin policy before order where applicable.
  - writes `runtime/entry_submit_result.json`.
  - appends `order_intents.jsonl`.
  - appends submit quality telemetry.

### 4.5 V4 Manage Flow

Systemd user timer:

```bash
execution-layer-v4-manage.timer
```

Schedule:

```text
OnBootSec=10
OnUnitActiveSec=10
AccuracySec=1
```

Runs:

```bash
/srv/ai-server/trading/execution_layer_v4/run_manage_once.sh
```

This is the frequent open-position manager.

Important scripts:

- `protect_position_once.py`
  - if position is filled/open but unprotected, places protective stop and TP orders.
  - records `runtime/protect_position_result.json`.
  - appends `protection_ready` quality telemetry.
- `profit_lock_mirror_once.py`
  - mirrors/implements profit lock stop movement.
  - moves stop as PL milestones are reached.
  - writes `runtime/profit_lock_mirror.json`.
  - writes `reports/latest_profit_lock_mirror.json`.
- `lifecycle_reconcile_once.py`
  - reconciles V4 internal position lifecycle against exchange and local state.
  - writes `runtime/lifecycle_reconcile.json`.
  - writes `reports/latest_lifecycle_reconcile.json`.
- `cancel_orphan_algo_orders_once.py`
  - removes orphan reduce-only/protective algo orders when exchange position no longer exists.
  - important after cases where TP or stop order remains after position closed.
- `cancel_stale_entry_orders_once.py`
  - cleans expired/stale entry orders.
  - less critical after switching away from problematic limit entries, but still useful.

### 4.6 V4 Sync Flow

Systemd user timer:

```bash
execution-layer-v4-sync.timer
```

Schedule:

```text
OnBootSec=30s
OnUnitActiveSec=60s
AccuracySec=10s
Persistent=true
```

Runs:

```bash
/srv/ai-server/trading/execution_layer_v4/run_sync_once.sh
```

Important scripts:

- `sync_recent_fills_once.py`
  - syncs fills/trade history from Binance.
  - records entry fills and fees.
  - appends `entry_fill` quality telemetry.
  - currently fixed to avoid old fills causing fake huge latency.
- `sync_closed_trades_once.py`
  - detects final closed positions.
  - appends to append-only truth ledger:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl
```

  - creates/updates dashboard report:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades_report.json
```

Important closed-trade fix: research now prefers `closed_trades.jsonl` because `closed_trades_report.json` can be limited/stale.

### 4.7 V4 Runtime Files

Key runtime truth/telemetry:

- `runtime/order_intents.jsonl`
  - append-only intents.
  - ties signal/candidate to order/fill/closed lifecycle.

- `runtime/latest_order_intent.json`
  - last intent snapshot.

- `runtime/execution_candidates.json`
  - current candidate list.

- `runtime/positions_state.json`
  - V4 local tracked position lifecycle.

- `runtime/closed_trades.jsonl`
  - append-only closed truth.
  - preferred source for research.

- `runtime/closed_trades_report.json`
  - UI-friendly closed report.
  - can be limited; do not treat as sole truth.

- `runtime/recent_fills.json`
  - recent exchange fills.

- `runtime/latest_execution_quality_summary.json`
  - quality telemetry summary.

- `runtime/execution_quality_events.jsonl`
  - append-only quality event ledger.

- `runtime/profit_lock_mirror.json`
  - profit lock state/report.

- `runtime/lifecycle_reconcile.json`
  - lifecycle reconcile result.

- `runtime/telemetry_audit.json`
  - telemetry audit report.

### 4.8 V4 Quality Telemetry

New file:

```bash
/srv/ai-server/trading/execution_layer_v4/quality_telemetry.py
```

Purpose:

- record execution quality evidence only.
- not a gate.
- not an audit yet.
- later can become an audit/advice report after enough data.

Events:

- `decision_snapshot`
  - from `run_decision_once.py`
  - captures order book/depth/spread/mark context around decision.

- `entry_submit_ack`
  - from `submit_entry_once.py`
  - captures submit latency and exchange response.

- `entry_fill`
  - from `sync_recent_fills_once.py`
  - captures fill price/qty/fee and nearest intent-to-fill latency.

- `protection_ready`
  - from `protect_position_once.py`
  - captures protection placement readiness/latency.

Known fix:

- Initial fill telemetry matched old fills and produced fake huge latency.
- Fixed by:
  - deduping by symbol/order/trade id.
  - using lookback windows.
  - matching nearest intent before fill.

Archived bad initial telemetry files:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/archive/execution_quality_events.bad_latency_20260601.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/archive/latest_execution_quality_summary.bad_latency_20260601.json
```

### 4.9 Profit Lock

Profit lock is not optional. It is part of V4 management.

The original signal/shadow system had timeframe-aware profit lock behavior so price could breathe according to timeframe. In V4, profit lock is mirrored from signal/shadow concepts and applies stop updates through:

```bash
/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py
```

Config:

```json
"profit_lock_mirror": {
  "enabled": true,
  "apply_stop_update": true
}
```

Important: profit lock must never be reduced to a label-only field. If TP1/TP2 or profit lock state is reached, stop movement must be reconciled against exchange.

### 4.10 Cooldown / Duplicate Rules

V4 has re-entry cooldown:

```json
"reentry_cooldown": {
  "enabled": true,
  "stop_or_loss_minutes_by_timeframe": {
    "5m": 50,
    "15m": 180,
    "4h": 600
  },
  "tp2_continuation_minutes_by_timeframe": {
    "5m": 50,
    "15m": 180,
    "4h": 600
  }
}
```

Purpose:

- stop/loss after same symbol/timeframe should block re-entry for defined cooldown.
- TP2 continuation also has cooldown.
- prevents repeated same symbol/timeframe churn.

### 4.11 V4 UI

Service:

```bash
execution-layer-v4-ui.service
```

URL:

```text
http://192.168.8.61:8094
```

Root:

```bash
/srv/ai-server/trading/execution_layer_v4/ui
```

Important UI files:

- `ui/app.py`
  - Flask/Gunicorn app.
  - API endpoints for positions, closed trades, settings/admin, sentiment/policy panels.

- `ui/requirements.txt`
  - UI dependencies.

The UI shows:

- open positions
- planned vs actual entry/SL/TP
- slippage
- PnL USDT
- R
- profit lock state
- closed trades
- engine performance
- date-based filtering
- winrate/PnL summary
- market sentiment/policy advice panels

Known UI fixes:

- closed trades scroll after 20 rows.
- latest closed on top.
- engine performance counts fixed against duplicate/partial closes.
- closed outcome labels improved: TP1, TP2, BE, profit lock, stop.
- PnL USDT shown because Binance has realized/unrealized values.

---

## 5. Signal Layer

Root:

```bash
/srv/ai-server/trading/signal_layer
```

### 5.1 Role

Signal layer owns:

- signal generation
- engine decisions
- policy/sanitizer output
- shadow tracker
- experimental tracker
- tradeable/shadow plans
- original paper/live comparison logic

Execution should consume signal output. Execution should not generate strategy ideas.

### 5.2 Engines

Engine files:

```bash
/srv/ai-server/trading/signal_layer/engines/pro_scalp_long_5m.py
/srv/ai-server/trading/signal_layer/engines/pro_scalp_short_5m.py
/srv/ai-server/trading/signal_layer/engines/intraday_long_15m.py
/srv/ai-server/trading/signal_layer/engines/intraday_short_15m.py
/srv/ai-server/trading/signal_layer/engines/swing_long_4h.py
/srv/ai-server/trading/signal_layer/engines/swing_short_4h.py
```

Also old/loose engines exist:

```bash
/srv/ai-server/trading/signal_layer/engines/scalp_long_5m.py
/srv/ai-server/trading/signal_layer/engines/scalp_short_5m.py
```

V4 target engines:

- `pro_scalp_long_5m`
- `pro_scalp_short_5m`
- `intraday_long_15m`
- `intraday_short_15m`
- `swing_long_4h`
- `swing_short_4h`

The user explicitly said: for 5m use pro scalp series only; do not use other 5m engines for V4.

### 5.3 Signal Cycle Service

System service:

```bash
signal-layer-cycle.timer
signal-layer-cycle.service
```

Timer:

```text
OnCalendar=*:0/5:10
AccuracySec=1s
Persistent=true
```

Meaning:

- signal layer cycle is aligned every 5 minutes, 10 seconds after the 5-minute boundary.
- this was adjusted to avoid dangerous 900s stale windows.
- 15m and 4h signals should be close to candle opens, with accepted execution windows:
  - 15m: 180s
  - 4h: 1800s
  - 5m: 60s

Service command:

```bash
/usr/local/bin/signal_layer_cycle.sh
```

### 5.4 Key Signal Runtime Files

- `runtime/latest_signals.json`
  - latest raw/high-level signal output.

- `data/decisions.jsonl`
  - important for V4; V4 reads latest-cycle decisions.

- `runtime/tradeable_plans.json`
  - original tradeable plan output.
  - V3 consumed this.

- `runtime/shadow_only_plans.json`
  - plans used by shadow tracker.
  - V4 later aligned to read/compare against shadow-derived plan visibility for realistic comparison.

- `runtime/engine_status.json`
  - engine health/state.

- `runtime/performance_report.json`
  - signal/shadow performance report.

- `runtime/research_ui_overlay.json`
  - compact research overlay visible in UI/hub.

- `runtime/shadow_positions.json`
  - shadow open/closed state.

- `runtime/shadow_summary.json`
  - shadow summary.

- `data/shadow_events.jsonl`
  - shadow event stream.

- `data/shadow_only_plans.jsonl`
  - shadow plan event stream.

- `data/tradeable_plans.jsonl`
  - historical tradeable plan stream.

### 5.5 Shadow Tracker

Services:

```bash
signal-shadow-tracker.service
signal-shadow-dashboard.service
```

Purpose:

- shadow tracker simulates/records paper trades from signal layer plans.
- dashboard displays shadow state, closed history, engine performance.
- this is the original comparison layer.

Important user requirement:

- restore original shadow/reporting behavior without affecting V3/V4.
- shadow and V4 should be comparable, but one should not overwrite the other's ledger.

Shadow dashboard:

```text
http://192.168.8.61:8721/dashboard/shadow_tracker.html
```

Recent change:

- large research report blocks were removed from shadow UI and moved compactly to hub.
- removed visual sections:
  - `researchOverlay`
  - `marketNarrative`
  - `driftRetrainingMonitor`
  - `llmResearchReport`

Backup:

```bash
/srv/ai-server/trading/signal_layer/dashboard/shadow_tracker.html.bak_move_research_report_to_hub_20260601
```

### 5.6 Experimental Layer

System service:

```bash
signal-experimental-cycle.timer
signal-experimental-cycle.service
```

Timer currently every 60s-ish after override:

```text
OnBootSec=30s
OnUnitActiveSec=60s
AccuracySec=5s
Persistent=true
```

Purpose:

- experimental paper/telemetry system.
- builds experimental plans.
- applies research policy emulation.
- filters experimental plans.
- runs shadow tracker over experimental and relaxed TP1 shadow plans.

Important service ExecStart chain:

- `scripts/build_experimental_plans.py --max-plans 50`
- `scripts/enrich_experimental_research_context.py`
- `scripts/apply_experimental_research_policy_emulation.py`
- `scripts/filter_experimental_plans.py`
- `scripts/enrich_experimental_continuation_score.py`
- `scripts/apply_experimental_continuation_policy_emulation.py`
- `scripts/run_shadow_tracker.py` for experimental state
- `scripts/run_shadow_tracker.py` for relaxed TP1 shadow state

Key runtime files:

- `runtime/experimental_plans.json`
- `runtime/experimental_blocked_plans.json`
- `runtime/experimental_positions.json`
- `runtime/experimental_summary.json`
- `runtime/experimental_relaxed_tp1_shadow_plans.json`
- `runtime/experimental_relaxed_tp1_shadow_positions.json`
- `runtime/experimental_relaxed_tp1_shadow_summary.json`

User requirement:

- experimental remains old/telemetry-oriented unless explicitly promoted.
- it is not currently the active execution source.

---

## 6. Research Lab

Root:

```bash
/srv/ai-server/trading/research_lab
```

### 6.1 Role

Research lab is a separate analysis laboratory:

- one room for real execution V4.
- one room for shadow/paper world.
- compare real execution vs shadow/paper.
- produce policy truth, negative fingerprints, sentiment, market regime, LLM evidence.

Current rule:

- research output is report-only.
- no automatic hard gate unless user explicitly decides to promote later.

### 6.2 Research Timers

System timers:

```bash
trading-research-cycle.timer
trading-research-daily-pipeline.timer
```

Research cycle timer override:

```text
06:00
14:00
22:00
```

Daily pipeline timer override:

```text
03:20
11:20
19:20
```

V4 research room user timers:

```bash
v4-research-room-light.timer
v4-research-room-data.timer
```

Light cycle:

```text
every 5 minutes
```

Data cycle:

```text
00:45 UTC
08:45 UTC
16:45 UTC
```

### 6.3 Research Daily Pipeline

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/research_daily_pipeline.sh
```

Current chain:

1. sync symbols from collector.
2. update recent klines 4d.
3. backfill pending new symbols 90d.
4. update market flow funding 30d.
5. update recent OI 2d.
6. build BTC features.
7. build market anchor features.
8. build market flow features.
9. rebuild flow state v2.
10. build research master archive.
11. attach BTC context.
12. attach market flow.
13. build entry quality score v1/v2.
14. run counterfactuals.
15. export ML dataset v2.
16. research decision summary.
17. signal layer backfill shadow research context.
18. enrich shadow score v2.
19. shadow online learning report.
20. main hypotheses.
21. cross hypotheses.
22. adaptive policy candidates.
23. adaptive policy simulation.
24. shadow policy emulation.
25. research policy effectiveness report.

### 6.4 Research Cycle

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/run_research_cycle.sh
```

Purpose:

- regular intelligence refresh, lighter than full data pipeline.
- builds BTC features and now market anchor features.
- analyzes archive, counterfactuals, memory, breadth, regimes, LLM context, UI overlay.

### 6.5 V4 Research Room

Root:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution
```

Purpose:

- copy V4 real execution closed/open data into research room.
- attach market flow and price context.
- compare shadow vs V4.
- produce policy truth and execution advice.

Important files:

- `build_v4_execution_room.py`
  - copies V4 execution data.
  - fixed to prefer `execution_layer_v4/runtime/closed_trades.jsonl`.

- `v4_closed_trades.jsonl`
  - copied real V4 closed ledger.

- `v4_closed_trades_with_flow.jsonl`
  - V4 closed trades plus flow context.

- `v4_closed_trades_enriched.jsonl`
  - V4 closed trades plus price/context enrichment.

- `v4_open_positions.json`
  - V4 open positions.

- `v4_execution_metrics.json`
  - core metrics.

- `v4_market_flow_attach_report.json`
  - flow attach coverage.

- `v4_price_context_attach_report.json`
  - price context attach coverage.

### 6.6 V4 Light Cycle

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/run_v4_research_room_light_cycle.sh
```

Current chain:

1. copy V4 execution room.
2. queue V4 symbols for research data.
3. attach flow context.
4. attach price context.
5. shadow vs V4 comparison.
6. V4 room summary.
7. V4 policy truth report.
8. execution policy advice.
9. market sentiment advice.
10. publish research dashboard JSON.

### 6.7 V4 Data Cycle

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/run_v4_research_room_data_cycle.sh
```

Purpose:

- ensure data lake coverage for V4 symbols.
- support V4 room context attach.
- scheduled three times daily.

### 6.8 Research Reports

Important reports:

- `reports/v4_research_room_summary.json`
  - V4 real execution performance summary.

- `reports/v4_policy_truth_report.json`
  - top positive/negative policy/fingerprint from real V4 closed trades.
  - cards are not additive; they are independent extremes from same closed universe.

- `reports/execution_policy_advice.json`
  - report-only advice.
  - outputs possible hard block / risk reduce / allow normal rows.
  - does not change execution.

- `reports/market_sentiment_advice.json`
  - report-only sentiment.
  - uses Binance 24h breadth + research breadth/regime + V4 universe.
  - output has market bias, confidence, long/short risk multipliers as advice only.

- `reports/market_anchor_summary.json`
  - new BTC/ETH anchor report.
  - computes whether each symbol behaves more like BTC or ETH.
  - report-only.

- `reports/market_breadth_summary.json`
  - BTC breadth/weakness state.

- `reports/research_ui_overlay.json`
  - compact market regime / risk overlay.

- `reports/llm_context_pack.json`
  - structured evidence for LLM.

- `reports/llm_evidence_pack.json`
  - evidence pack for LLM report.

- `reports/llm_research_report_latest.md`
  - latest human-readable LLM research report.

- `reports/shadow_vs_v4_comparison.json`
  - compares shadow outcomes to V4 real outcomes.

### 6.9 BTC Context

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_btc_features.py
```

Purpose:

- compute BTC context for each symbol:
  - `btc_context`
  - `corr_48`
  - `beta_48`
  - `relative_strength_score`
  - `symbol_vs_btc_12`

Output:

```bash
/srv/ai-server/trading/research_lab/features/btc_context
/srv/ai-server/trading/research_lab/reports/btc_context_summary.csv
```

Important limitation discovered:

- correlation was BTC-only.
- This is incomplete because many symbols are more ETH-driven.

### 6.10 BTC/ETH Market Anchor

New script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_market_anchor_features.py
```

Purpose:

- keep existing BTC context intact.
- add ETH as second market anchor.
- compute:
  - `btc_corr_48`
  - `eth_corr_48`
  - `btc_beta_48`
  - `eth_beta_48`
  - `symbol_vs_btc_12`
  - `symbol_vs_eth_12`
  - `btc_context`
  - `eth_context`
  - `primary_market_anchor`
  - `anchor_corr_abs_48`
  - `anchor_context`

Output:

```bash
/srv/ai-server/trading/research_lab/features/market_anchor_context
/srv/ai-server/trading/research_lab/reports/market_anchor_summary.csv
/srv/ai-server/trading/research_lab/reports/market_anchor_summary.json
```

Initial result:

- symbols: `106`
- ETH anchored: `60`
- BTC anchored: `46`
- average BTC corr: `0.38721`
- average ETH corr: `0.39449`

This confirms the user hypothesis that BTC-only correlation is too narrow.

No live policy change was made. This is telemetry only.

### 6.11 Execution Policy Advice

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_execution_policy_advice.py
```

Output:

```bash
/srv/ai-server/trading/research_lab/reports/execution_policy_advice.json
/srv/ai-server/trading/signal_layer/dashboard/reports/execution_policy_advice.json
```

Purpose:

- real V4 execution closed-trade based advice.
- report-only.
- may suggest:
  - `block_new_entries`
  - `risk_reduce`
  - `allow_normal`

It does not modify V4 settings.

### 6.12 Market Sentiment Advice

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_market_sentiment_advice.py
```

Output:

```bash
/srv/ai-server/trading/research_lab/reports/market_sentiment_advice.json
/srv/ai-server/trading/signal_layer/dashboard/reports/market_sentiment_advice.json
```

Purpose:

- report-only sentiment layer.
- uses Binance Futures public 24h ticker, V4 universe, research breadth, regime, execution advice.
- intended future use:
  - reduce risk on long/short side when market regime conflicts.

No automatic execution impact today.

### 6.13 LLM Research

Important scripts:

- `build_llm_context_pack.py`
  - creates structured context pack.

- `build_llm_evidence_pack.py`
  - creates concise evidence pack.

- `build_llm_research_report.py`
  - creates latest readable research report.

- `llm_research_analyst.py`
  - LLM analyst helper.

Important outputs:

```bash
/srv/ai-server/trading/research_lab/reports/llm_context_pack.json
/srv/ai-server/trading/research_lab/reports/llm_evidence_pack.json
/srv/ai-server/trading/research_lab/reports/llm_research_report_latest.md
/srv/ai-server/trading/signal_layer/runtime/llm_research_report_latest.md
```

Current role:

- reporting and analysis.
- not a decision engine yet.

User long-term plan:

- after execution is stable, feed closures and context into research/LLM/LM.
- later promote evidence-backed smart policy.

---

## 7. Data Lake / Collector

### 7.1 Collector

Service:

```bash
crypto-ws-collector.service
```

Root:

```bash
/srv/ai-server/trading/ws_collector
```

Environment highlights:

- API host: `0.0.0.0`
- API port: `8000`
- timeframes: `5m,15m,1h,4h`
- top volume symbols: `100`
- max symbols: `150`
- max bars: `500`

Purpose:

- live Binance Futures market data collector.
- bootstrap and live WebSocket data.
- signal/shadow systems depend on this being healthy.

Watchdog:

```bash
ws-collector-watchdog.timer
```

### 7.2 Data Lake Root

```bash
/srv/ai-server/trading/data_lake
```

Important scripts:

- `scripts/sync_symbols_from_collector.py`
  - sync universe from collector.

- `scripts/update_recent_klines_api.py`
  - download klines for symbols/timeframes.
  - supports `--days`.

- `scripts/download_binance_klines.py`
  - older/full kline downloader used by pending backfill.

- `scripts/backfill_pending_symbols.sh`
  - uses pending symbol file and downloads 90d for newly queued symbols.

- `scripts/update_market_flow_api.py`
  - downloads funding and OI.
  - used with `--days 30`.

- `scripts/update_open_interest_recent.py`
  - recent OI update, currently `--days 2` in daily pipeline.

Data paths:

```bash
/srv/ai-server/trading/data_lake/parquet/binance_um/klines
/srv/ai-server/trading/data_lake/parquet/binance_um/funding
/srv/ai-server/trading/data_lake/parquet/binance_um/open_interest
```

Symbols:

```bash
/srv/ai-server/trading/data_lake/symbols.txt
```

Timeframes:

```bash
/srv/ai-server/trading/data_lake/timeframes.txt
```

Current timeframes:

```text
5m
15m
1h
4h
```

---

## 8. UI Layer / Hub

Root:

```bash
/srv/ai-server/trading/ui_layer
```

Service:

```bash
trading-ui-layer.service
```

URL:

```text
http://192.168.8.61:8740
```

Important files:

- `app.py`
  - Flask hub app.
  - exposes endpoints for hub health, service status, research reports.

- `templates/index.html`
  - main hub page.

- `static/app.js`
  - client-side UI logic.

- `static/app.css`
  - visual styling.

Recent additions:

- compact market sentiment panel.
- compact research market report.
- links to V4, Shadow, Experimental, Collector, Research Intelligence.
- service/pipeline health sections.

Endpoints added/used:

- `/api/research/market-sentiment`
- `/api/research/market-report`

---

## 9. Research Intelligence UI

File:

```bash
/srv/ai-server/trading/signal_layer/dashboard/research_intelligence.html
```

URL:

```text
http://192.168.8.61:8721/dashboard/research_intelligence.html
```

Reads dashboard-published JSON files from:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports
```

Publisher:

```bash
/srv/ai-server/trading/signal_layer/scripts/publish_research_dashboard_json.py
```

Currently publishes:

- `research_intelligence_bundle.json`
- `research_policy_effectiveness_report.json`
- `research_policy_promotion_queue.json`
- `research_ui_overlay.json`
- `v4_research_room_summary.json`
- `shadow_vs_v4_comparison.json`
- `v4_policy_truth_report.json`
- `market_anchor_summary.json`
- `v4_price_context_attach_report.json`
- `v4_market_flow_attach_report.json`
- `execution_quality_summary.json`

UI panels currently include:

- V4 real execution research room.
- V4 policy truth split.
- execution policy advice.
- market sentiment advice.
- BTC/ETH market anchor.
- branch summaries.
- top positive policies.
- top negative fingerprints.
- promotion/risk review queue.
- execution quality telemetry.

---

## 10. Shadow vs V4 Relationship

Important conceptual distinction:

- Shadow is paper/simulation from signal layer plans.
- V4 is real/demo exchange execution.

They are not expected to match perfectly because:

- V4 has slippage.
- V4 has latency.
- V4 has fill/partial fill reality.
- V4 has exchange symbol limitations.
- V4 has open order/protection lifecycle.
- Shadow may count theoretical TP/SL touches differently.

But they should be comparable.

Key comparison report:

```bash
/srv/ai-server/trading/research_lab/reports/shadow_vs_v4_comparison.json
```

Trace helper:

```bash
shadow-v4-trace.service
```

Important user observation:

- shadow had higher winrate and created optimism.
- V4 real execution revealed harsher truth.
- Current goal is not to force V4 to match shadow, but to learn why reality differs.

---

## 11. Known Issues / Open Work

### 11.1 Data Collection / Waiting Phase

We are currently in data accumulation phase:

- OI/funding pipeline is running.
- 90d kline backfill is queued and waiting for OI/funding to finish.
- V4 continues generating real execution outcomes.
- research panels are accumulating evidence.

### 11.2 V4 Performance

Observed issue:

- losses were eating gains.
- intraday long 15m and 5m entries were manually blocked/reduced by user through admin.

Need future analysis:

- by engine
- by side
- by timeframe
- by BTC/ETH anchor
- by market sentiment
- by slippage/latency
- by entry candle location
- by planned vs actual entry

### 11.3 Entry Mode

Limit entries were causing missed trades:

- price moved away before fill.
- stale limit orders remained.

V4 currently uses:

```json
"entry_mode": "market"
```

This improved execution certainty but requires slippage monitoring.

### 11.4 Orphan Orders

Past issue:

- position closed but TP/SL remained.
- `cancel_orphan_algo_orders_once.py` and lifecycle reconcile are meant to catch this.

Monitor:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/cancel_orphan_algo_orders_result.json
```

### 11.5 Profit Lock Stop Movement

Past issue:

- TP or BE occurred but stop did not move as expected.

Monitor:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/profit_lock_mirror.json
/srv/ai-server/trading/execution_layer_v4/reports/latest_profit_lock_mirror.json
```

### 11.6 Closed Trade Duplicates / Outcome Labels

Past issue:

- TP closes appeared twice.
- TP2 sometimes looked like TP1.
- locked R / realized R had confusing interpretation.

Fixes were made in closed sync/UI, but continue verifying:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl
```

### 11.7 BTC-Only Correlation Was Incomplete

Now addressed as telemetry:

- BTC context remains.
- ETH anchor added.
- future work is to analyze whether ETH anchor explains V4 losses/wins better.

---

## 12. Current Long-Running Jobs

At handoff time these were active:

### 12.1 Research Daily Pipeline

Process:

```bash
/bin/bash /srv/ai-server/trading/research_lab/scripts/research_daily_pipeline.sh
python scripts/update_market_flow_api.py --days 30
```

Log:

```bash
tail -f /srv/ai-server/trading/research_lab/logs/research_daily_pipeline_20260601_002000.log
```

### 12.2 Market Anchor 90D Backfill Queue

Launcher:

```bash
/tmp/start_market_anchor_90d_backfill.sh
```

Current behavior:

- waits while `research_daily_pipeline.sh` or `update_market_flow_api.py --days 30` is active.
- then runs 90d kline refresh for all data lake symbols/timeframes.
- rebuilds BTC features, market anchor features, market flow, flow state.
- publishes research dashboard JSON.

Log:

```bash
tail -f /srv/ai-server/trading/research_lab/logs/market_anchor_90d_backfill_20260601_012154.log
```

### 12.3 Full Backup Update

Launcher:

```bash
/tmp/start_trading_full_backup_update.sh
```

Target:

```bash
/mnt/usbbackup/trading_full_backup_20260531_040438
```

Archive being written:

```bash
/mnt/usbbackup/trading_full_backup_20260531_040438/trading_full_backup_20260601_013405.tar.zst
```

Log:

```bash
tail -f /mnt/usbbackup/trading_full_backup_20260531_040438/backup_update_20260601_013405.log
```

After completion:

```bash
/mnt/usbbackup/trading_full_backup_20260531_040438/trading_full_backup_20260601_013405.tar.zst.sha256
/mnt/usbbackup/trading_full_backup_20260531_040438/LATEST_BACKUP.txt
/mnt/usbbackup/trading_full_backup_20260531_040438/RESTORE_README_CURRENT.txt
```

---

## 13. Quick Operator Commands

### 13.1 Services

```bash
systemctl status crypto-ws-collector.service
systemctl status signal-layer-cycle.timer signal-layer-cycle.service
systemctl status signal-experimental-cycle.timer signal-experimental-cycle.service
systemctl status trading-research-cycle.timer trading-research-cycle.service
systemctl status trading-research-daily-pipeline.timer trading-research-daily-pipeline.service

systemctl --user status execution-layer-v4-signal-ready.path execution-layer-v4-signal-ready.service
systemctl --user status execution-layer-v4-manage.timer execution-layer-v4-manage.service
systemctl --user status execution-layer-v4-sync.timer execution-layer-v4-sync.service
systemctl --user status execution-layer-v4-ui.service
systemctl --user status trading-ui-layer.service
systemctl --user status v4-research-room-light.timer v4-research-room-light.service
systemctl --user status v4-research-room-data.timer v4-research-room-data.service
```

### 13.2 Logs

```bash
journalctl -u crypto-ws-collector.service -f
journalctl -u signal-layer-cycle.service -f
journalctl -u signal-experimental-cycle.service -f
journalctl -u trading-research-cycle.service -f
journalctl -u trading-research-daily-pipeline.service -f

journalctl --user -u execution-layer-v4-ui.service -f
journalctl --user -u execution-layer-v4-manage.service -f
journalctl --user -u execution-layer-v4-sync.service -f
journalctl --user -u execution-layer-v4-signal-ready.service -f
journalctl --user -u trading-ui-layer.service -f
```

### 13.3 V4 Runtime Inspection

```bash
cd /srv/ai-server/trading/execution_layer_v4

jq . runtime/execution_candidates.json
jq . runtime/latest_order_intent.json
tail -50 runtime/order_intents.jsonl
jq . runtime/positions_state.json
tail -50 runtime/closed_trades.jsonl
jq . runtime/latest_execution_quality_summary.json
tail -50 runtime/execution_quality_events.jsonl
jq . runtime/profit_lock_mirror.json
jq . runtime/cancel_orphan_algo_orders_result.json
```

### 13.4 Research Inspection

```bash
cd /srv/ai-server/trading/research_lab

jq . reports/v4_research_room_summary.json
jq . reports/v4_policy_truth_report.json
jq . reports/execution_policy_advice.json
jq . reports/market_sentiment_advice.json
jq . reports/market_anchor_summary.json
jq . reports/shadow_vs_v4_comparison.json
```

### 13.5 Active Long Jobs

```bash
ps -ef | grep -E 'market_anchor_90d|research_daily_pipeline|update_market_flow_api|update_recent_klines_api|trading_full_backup|tar --use-compress|zstd' | grep -v grep
```

---

## 14. Backup / Restore Notes

USB mount:

```bash
/mnt/usbbackup
```

Current backup folder:

```bash
/mnt/usbbackup/trading_full_backup_20260531_040438
```

Current full backup update:

```bash
/mnt/usbbackup/trading_full_backup_20260531_040438/trading_full_backup_20260601_013405.tar.zst
```

Restore sketch:

1. Install Ubuntu and required base packages.
2. Extract archive preserving paths:

```bash
sudo tar --use-compress-program=zstd -xpf trading_full_backup_20260601_013405.tar.zst -C /
```

3. Review metadata folder inside backup:

```bash
metadata_update_20260601_013405
```

4. Restore/enable systemd units from metadata:

- `/etc/systemd/system/trading*`
- user units from `~/.config/systemd/user`

5. Enable lingering for `ollama` if needed:

```bash
sudo loginctl enable-linger ollama
```

6. Reload systemd:

```bash
sudo systemctl daemon-reload
systemctl --user daemon-reload
```

7. Start required services/timers.

Important: secret files are included in full `/srv/ai-server/trading` archive unless excluded by future backup logic. Handle USB as sensitive.

---

## 15. What To Do Next After Waiting

When data/backfill/backup finish:

1. Confirm backup:

```bash
cat /mnt/usbbackup/trading_full_backup_20260531_040438/LATEST_BACKUP.txt
sha256sum -c /mnt/usbbackup/trading_full_backup_20260531_040438/trading_full_backup_20260601_013405.tar.zst.sha256
```

2. Confirm 90d backfill completed:

```bash
tail -100 /srv/ai-server/trading/research_lab/logs/market_anchor_90d_backfill_20260601_012154.log
```

3. Confirm market anchor report:

```bash
jq . /srv/ai-server/trading/research_lab/reports/market_anchor_summary.json
```

4. Compare V4 closed trades by:

- engine
- timeframe
- side
- BTC/ETH anchor
- market sentiment
- slippage
- latency
- candle phase
- planned vs actual entry

5. Do not immediately promote research advice to gates.

6. If evidence is strong, first expose in admin UI as human-confirmed risk suggestion.

---

## 16. Mental Model For The Next Session

The system is no longer at "build an execution layer" stage. It is at:

```text
collect real execution evidence -> compare to shadow -> enrich with market context -> decide which behaviors deserve risk, block, or scale
```

Current priority is not adding more guards. The priority is evidence:

- Did signal arrive near candle open?
- Did V4 submit fast enough?
- What was slippage?
- Was fill close to intended entry?
- Did protection go on immediately?
- Did profit lock move stop correctly?
- Did TP/SL cleanup happen?
- Did losses cluster in specific engine/side/anchor/regime?

The most important truth files are:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/order_intents.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/execution_quality_events.jsonl
/srv/ai-server/trading/research_lab/reports/v4_policy_truth_report.json
/srv/ai-server/trading/research_lab/reports/market_anchor_summary.json
/srv/ai-server/trading/research_lab/reports/shadow_vs_v4_comparison.json
```

Treat these as the core evidence trail.

---

## 17. Critical Node Map: Where Signals Are Born And Where Execution Reads Them

This is the most important operational map. A new session should understand these nodes before touching anything.

### 17.1 The Full Runtime Flow In One Line

```text
Binance market data
  -> ws_collector
  -> signal_layer engines
  -> latest_signals.json + decisions.jsonl
  -> trade policy / sanitizer / research enrichment
  -> tradeable_plans.json + shadow_only_plans.json + signal_tradeable_ready_at.txt
  -> execution_layer_v4 signal-ready path
  -> run_decision_once.py
  -> execution_candidates.json
  -> submit_entry_once.py
  -> Binance demo order
  -> sync fills / protect / profit lock / closed ledger
  -> research room + dashboards
```

### 17.2 Market Data Node

Service:

```bash
crypto-ws-collector.service
```

Root:

```bash
/srv/ai-server/trading/ws_collector
```

API:

```text
http://127.0.0.1:8000
```

What it does:

- connects to Binance Futures WebSocket/API.
- keeps recent candles and market data for selected futures symbols.
- exposes data to signal layer.
- timeframes configured: `5m,15m,1h,4h`.

Who consumes it:

- `signal_layer/scripts/run_signal_layer.py`
- shadow tracker through collector URL.
- research/data lake indirectly through sync/download scripts.

Health check:

```bash
systemctl status crypto-ws-collector.service
journalctl -u crypto-ws-collector.service -f
curl http://127.0.0.1:8000
```

### 17.3 Signal Cycle Node: The Script That Starts Signal Production

System timer:

```bash
signal-layer-cycle.timer
```

Schedule:

```text
*:0/5:10
```

Meaning:

- every 5 minutes, 10 seconds after the boundary.
- example: `20:00:10`, `20:05:10`, `20:10:10`.
- this was intentionally aligned so 15m/4h entries are not generated in the middle of candles.

Service:

```bash
signal-layer-cycle.service
```

Actual script:

```bash
/usr/local/bin/signal_layer_cycle.sh
```

Current contents/chain:

```bash
cd /srv/ai-server/trading/signal_layer

./.venv/bin/python scripts/run_signal_layer.py --collector-url http://127.0.0.1:8000 --limit 100 --once
./.venv/bin/python scripts/run_trade_policy.py --max-plans 20
./.venv/bin/python scripts/enrich_main_research_context.py --path runtime/tradeable_plans.json
./.venv/bin/python scripts/apply_main_research_policy_emulation.py --path runtime/tradeable_plans.json --policy-plan /srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json --cross-scope btc_context_x_flow_state_v2
./.venv/bin/python scripts/sanitize_tradeable_plans.py
./.venv/bin/python scripts/enrich_continuation_score.py
./.venv/bin/python scripts/apply_main_continuation_policy_emulation.py --path runtime/tradeable_plans.json --policy-plan /srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json
date -Is > runtime/signal_tradeable_ready_at.txt
./.venv/bin/python scripts/run_performance_report.py
```

This script is the main "signal layer cycle".

The most important handoff detail:

- Signal layer does not directly place orders.
- Signal layer writes files.
- V4 watches/reads those files.

### 17.4 Raw Signal Generation Node

Script:

```bash
/srv/ai-server/trading/signal_layer/scripts/run_signal_layer.py
```

Core class:

```python
services.engine_runner.EngineRunner
```

What it does:

- queries collector at `http://127.0.0.1:8000`.
- loads configured engines.
- runs engine logic across symbols/timeframes.
- produces engine decisions and signal rows.

Main outputs:

```bash
/srv/ai-server/trading/signal_layer/runtime/latest_signals.json
/srv/ai-server/trading/signal_layer/data/decisions.jsonl
/srv/ai-server/trading/signal_layer/data/signals.jsonl
/srv/ai-server/trading/signal_layer/runtime/engine_status.json
```

Meaning of files:

- `runtime/latest_signals.json`
  - latest snapshot of generated signals.
  - older/compatibility source.

- `data/decisions.jsonl`
  - append-only decision ledger.
  - V4's current primary raw signal source.
  - contains rows with `state` values like `long_ready` / `short_ready`.

- `data/signals.jsonl`
  - raw signal event stream.

- `runtime/engine_status.json`
  - tells when the current engine cycle started/updated.
  - V4 uses this to isolate latest-cycle decisions.

Critical V4 behavior:

- V4 does not simply read every old decision.
- V4 reads only `decisions.jsonl` rows whose `created_at` is after the latest `engine_status.started_at`.
- V4 keeps only rows where `state` ends with `_ready`.

This is why `engine_status.json` is a key synchronization node.

### 17.5 Engine Node

Engine folder:

```bash
/srv/ai-server/trading/signal_layer/engines
```

Current relevant engines:

```bash
pro_scalp_long_5m.py
pro_scalp_short_5m.py
intraday_long_15m.py
intraday_short_15m.py
swing_long_4h.py
swing_short_4h.py
```

Engine responsibility:

- read candle/market features.
- emit directional readiness/state/score/entry/SL/TP metadata.
- not place orders.

Timeframe ownership:

- 5m: `pro_scalp_*_5m`
- 15m: `intraday_*_15m`
- 4h: `swing_*_4h`

User requirement:

- For V4, use pro scalp for 5m.
- Do not use old `scalp_long_5m` / `scalp_short_5m` as active V4 sources.

### 17.6 Trade Policy Node In Signal Layer

Script:

```bash
/srv/ai-server/trading/signal_layer/scripts/run_trade_policy.py
```

Core class:

```python
services.trade_policy.TradePolicy
```

Input:

```bash
/srv/ai-server/trading/signal_layer/runtime/latest_signals.json
```

Outputs:

```bash
/srv/ai-server/trading/signal_layer/runtime/trade_plans.json
/srv/ai-server/trading/signal_layer/runtime/tradeable_plans.json
/srv/ai-server/trading/signal_layer/runtime/shadow_only_plans.json
/srv/ai-server/trading/signal_layer/data/trade_plans.jsonl
/srv/ai-server/trading/signal_layer/data/tradeable_plans.jsonl
/srv/ai-server/trading/signal_layer/data/shadow_only_plans.jsonl
```

What it does:

- converts latest signals into trade plans.
- splits plans into:
  - `tradeable_plans`: accepted by policy.
  - `shadow_only_plans`: rejected/not tradeable but useful for observation.
- writes both snapshot JSON and append-only JSONL.

Important:

- V3 was designed primarily around `runtime/tradeable_plans.json`.
- V4 now primarily reads `data/decisions.jsonl`, but also reads `runtime/tradeable_plans.json` as a merge/comparison source.

### 17.7 Research Enrichment Node In Signal Layer

Script:

```bash
/srv/ai-server/trading/signal_layer/scripts/enrich_main_research_context.py
```

Input:

```bash
runtime/tradeable_plans.json
```

External research inputs:

```bash
/srv/ai-server/trading/research_lab/reports/btc_context_summary.csv
/srv/ai-server/trading/research_lab/reports/market_flow_v2_summary.csv
/srv/ai-server/trading/research_lab/reports/research_ui_overlay.json
```

What it adds:

- `research_context`
- `btc_context`
- `relative_strength_score`
- `corr_bucket`
- market flow context:
  - `flow_state_v2`
  - `funding_z_63`
  - `oi_pct_4`
  - `oi_z_48`
- global market intelligence snapshot.

Important:

- This enrichment is metadata.
- It should not be confused with execution.

### 17.8 Research Policy Emulation Node

Script:

```bash
/srv/ai-server/trading/signal_layer/scripts/apply_main_research_policy_emulation.py
```

Input:

```bash
runtime/tradeable_plans.json
```

Policy plan input:

```bash
/srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json
```

Scope:

```text
btc_context_x_flow_state_v2
```

What it does:

- attaches or emulates research policy telemetry on tradeable plans.
- shows what research policy would have said.

Important:

- This is still emulation/telemetry.
- It is not an automatic live execution gate unless explicitly wired later.

### 17.9 Signal Sanitizer Node

Script:

```bash
/srv/ai-server/trading/signal_layer/scripts/sanitize_tradeable_plans.py
```

Inputs:

```bash
runtime/tradeable_plans.json
runtime/shadow_only_plans.json
```

Outputs:

```bash
runtime/tradeable_plans.json
runtime/shadow_only_plans.json
```

What it does:

- keeps accepted plans in `tradeable_plans.json`.
- moves rejected/blocked plans to `shadow_only_plans.json`.
- attaches sanitizer stats/block reasons.

Important:

- This is one of the places where signal-layer policy/guards decide what remains tradeable.
- User requirement: do not add unnecessary new gates here.

### 17.10 Continuation / Profit-Lock Metadata Node

Scripts:

```bash
/srv/ai-server/trading/signal_layer/scripts/enrich_continuation_score.py
/srv/ai-server/trading/signal_layer/scripts/apply_main_continuation_policy_emulation.py
```

Inputs:

```bash
runtime/tradeable_plans.json
/srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json
```

What they do:

- attach continuation quality.
- attach risk/behavior labels.
- preserve metadata needed to evaluate continuation and profit-lock behavior.

Important:

- V4 must not ignore profit-lock/continuation data.
- V4's active stop movement is done in `profit_lock_mirror_once.py`, but the conceptual/telemetry source is from signal/shadow/research behavior.

### 17.11 Ready Marker Node: The Handoff From Signal To Execute

File:

```bash
/srv/ai-server/trading/signal_layer/runtime/signal_tradeable_ready_at.txt
```

Written by:

```bash
/usr/local/bin/signal_layer_cycle.sh
```

Line:

```bash
date -Is > runtime/signal_tradeable_ready_at.txt
```

Purpose:

- tells V4: "signal layer cycle finished; new data is ready."

Watched by:

```bash
execution-layer-v4-signal-ready.path
```

This is the filesystem trigger between signal and execution.

### 17.12 V4 Signal-Ready Path Node

User systemd unit:

```bash
/home/ollama/.config/systemd/user/execution-layer-v4-signal-ready.path
```

Path watched:

```bash
PathChanged=/srv/ai-server/trading/signal_layer/runtime/signal_tradeable_ready_at.txt
```

Triggered service:

```bash
execution-layer-v4-signal-ready.service
```

Service command:

```bash
/srv/ai-server/trading/execution_layer_v4/run_signal_ready_chain_once.sh
```

Meaning:

- V4 is event-driven by the signal layer ready marker.
- If signal layer does not update the marker, V4 will not run the entry chain from that event.

### 17.13 V4 Signal-Ready Chain Node

Script:

```bash
/srv/ai-server/trading/execution_layer_v4/run_signal_ready_chain_once.sh
```

Current chain:

```bash
python3 run_decision_once.py
python3 submit_entry_once.py
python3 lifecycle_reconcile_once.py
python3 profit_lock_mirror_once.py
python3 protect_position_once.py
python3 telemetry_audit_once.py
```

Log:

```bash
/srv/ai-server/trading/execution_layer_v4/logs/signal_ready_chain.log
```

What each step means:

- `run_decision_once.py`
  - converts latest signal decisions into execution candidates.

- `submit_entry_once.py`
  - sends a market/entry order if valid and enabled.

- `lifecycle_reconcile_once.py`
  - updates V4 lifecycle state.

- `profit_lock_mirror_once.py`
  - moves stop according to profit lock state when applicable.

- `protect_position_once.py`
  - places stop/TP protection after fill/open position.

- `telemetry_audit_once.py`
  - writes telemetry audit state.

### 17.14 V4 Primary Signal Read Node

File:

```bash
/srv/ai-server/trading/execution_layer_v4/run_decision_once.py
```

Function:

```python
load_signal_source(settings)
```

Configured by:

```json
"raw_signal_source": "decisions_jsonl_latest_cycle"
```

Primary input:

```bash
/srv/ai-server/trading/signal_layer/data/decisions.jsonl
```

Cycle boundary input:

```bash
/srv/ai-server/trading/signal_layer/runtime/engine_status.json
```

Compatibility/merge input:

```bash
/srv/ai-server/trading/signal_layer/runtime/tradeable_plans.json
```

V4 logic:

1. read settings.
2. read `engine_status.started_at`.
3. tail `data/decisions.jsonl`.
4. keep rows whose `created_at >= started_at`.
5. keep rows whose `state` ends with `_ready`.
6. build V4 policy plans using local `src/trade_policy.py`.
7. split pro scalp and main policy plans.
8. merge signal layer `tradeable_plans.json` for compatibility/comparison.
9. sanitize candidates using V4 settings.
10. apply exchange info/symbol checks.
11. apply time window/drift/engine/risk constraints.
12. write V4 candidate files.

Outputs:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/raw_signals_snapshot.json
/srv/ai-server/trading/execution_layer_v4/runtime/policy_plans.json
/srv/ai-server/trading/execution_layer_v4/runtime/sanitized_plans.json
/srv/ai-server/trading/execution_layer_v4/runtime/research_overlay.json
/srv/ai-server/trading/execution_layer_v4/runtime/execution_candidates.json
/srv/ai-server/trading/execution_layer_v4/runtime/decision_report.json
/srv/ai-server/trading/execution_layer_v4/reports/latest_decision_report.json
```

Important:

- `decisions.jsonl` is the main V4 raw signal source.
- `tradeable_plans.json` is still read as `v3_tradeable_plans_path` and merged/compared.
- This was deliberate to let V4 see shadow/signal context without making old execution layers a dependency.

### 17.15 V4 Candidate Node

File:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/execution_candidates.json
```

Written by:

```bash
run_decision_once.py
```

Read by:

```bash
submit_entry_once.py
```

Contains:

- `candidates`
  - accepted execution candidates.
- `rejected`
  - rejected candidates with reasons.

This is the last file before actual exchange order submission.

If a signal exists in shadow but not in V4, inspect:

```bash
jq . /srv/ai-server/trading/execution_layer_v4/runtime/raw_signals_snapshot.json
jq . /srv/ai-server/trading/execution_layer_v4/runtime/policy_plans.json
jq . /srv/ai-server/trading/execution_layer_v4/runtime/sanitized_plans.json
jq . /srv/ai-server/trading/execution_layer_v4/runtime/execution_candidates.json
```

This shows where it disappeared:

- not in raw signal source
- not policy tradeable
- moved to shadow-only
- blocked by sanitizer
- rejected by exchange/time/drift/duplicate/open-position control

### 17.16 V4 Submit Node

Script:

```bash
/srv/ai-server/trading/execution_layer_v4/submit_entry_once.py
```

Input:

```bash
runtime/execution_candidates.json
```

Outputs:

```bash
runtime/entry_submit_result.json
runtime/latest_order_intent.json
runtime/order_intents.jsonl
```

What it does:

- picks candidate(s) subject to max position/risk rules.
- sets leverage/margin where needed.
- calculates quantity from margin/leverage/notional.
- submits order to Binance demo.
- records order intent and submit result.
- writes quality telemetry event `entry_submit_ack`.

Important:

- Binance ACK is not a fill.
- Fill must be verified by sync/reconcile.

### 17.17 Fill Sync Node

Script:

```bash
/srv/ai-server/trading/execution_layer_v4/sync_recent_fills_once.py
```

Run by:

```bash
execution-layer-v4-sync.timer
```

Reads:

- Binance account/trade API.
- `runtime/order_intents.jsonl`

Writes:

```bash
runtime/recent_fills.json
runtime/execution_quality_events.jsonl
runtime/latest_execution_quality_summary.json
```

What it proves:

- whether entry actually filled.
- actual fill price.
- actual qty.
- fees.
- latency between nearest intent and fill.

### 17.18 Protection Node

Script:

```bash
/srv/ai-server/trading/execution_layer_v4/protect_position_once.py
```

Run by:

```bash
execution-layer-v4-manage.timer
```

Reads:

- Binance open positions.
- V4 position state.
- latest protection plan/order intent info.

Writes:

```bash
runtime/protect_position_result.json
runtime/latest_protection_plan.json
runtime/latest_protection_plans.json
```

Purpose:

- after position exists, place stop and TP orders.
- do not treat entry ACK as protected.
- protection must be tied to actual open position/fill.

### 17.19 Profit Lock Node

Script:

```bash
/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py
```

Run by:

```bash
execution-layer-v4-manage.timer
```

Writes:

```bash
runtime/profit_lock_mirror.json
reports/latest_profit_lock_mirror.json
```

Purpose:

- when profit lock conditions are met, move stop.
- respect timeframe behavior.
- avoid leaving old stop after BE/TP partial progress.

This is one of the most important safety/profit mechanics. Do not skip it.

### 17.20 Closed Trade Node

Script:

```bash
/srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py
```

Run by:

```bash
execution-layer-v4-sync.timer
```

Writes:

```bash
runtime/closed_trades.jsonl
runtime/closed_trades_report.json
```

Purpose:

- detect closed positions from exchange/fills/order lifecycle.
- classify outcome:
  - stop
  - BE stop
  - TP1
  - TP2
  - profit lock
  - closed/unknown fallback
- calculate:
  - realized PnL USDT
  - realized R
  - locked R where available
  - latency/sync timing where available

Truth rule:

- `closed_trades.jsonl` is append-only truth.
- `closed_trades_report.json` is UI summary and may be limited.

### 17.21 Shadow Node

Shadow plan source:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_only_plans.json
/srv/ai-server/trading/signal_layer/runtime/tradeable_plans.json
```

Shadow tracker:

```bash
/srv/ai-server/trading/signal_layer/scripts/run_shadow_tracker.py
```

Shadow state:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_positions.json
```

Shadow events:

```bash
/srv/ai-server/trading/signal_layer/data/shadow_events.jsonl
```

Shadow summary:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_summary.json
```

Dashboard:

```bash
/srv/ai-server/trading/signal_layer/dashboard/shadow_tracker.html
```

Purpose:

- paper simulation and reporting.
- not the same as V4 exchange reality.
- used for comparison and research.

### 17.22 Experimental Node

Experimental cycle service:

```bash
signal-experimental-cycle.service
```

Main output:

```bash
/srv/ai-server/trading/signal_layer/runtime/experimental_plans.json
/srv/ai-server/trading/signal_layer/runtime/experimental_positions.json
/srv/ai-server/trading/signal_layer/runtime/experimental_summary.json
```

Relaxed TP1 shadow output:

```bash
/srv/ai-server/trading/signal_layer/runtime/experimental_relaxed_tp1_shadow_plans.json
/srv/ai-server/trading/signal_layer/runtime/experimental_relaxed_tp1_shadow_positions.json
/srv/ai-server/trading/signal_layer/runtime/experimental_relaxed_tp1_shadow_summary.json
```

Purpose:

- telemetry lab.
- candidate exploration.
- not active V4 execution source.

### 17.23 Research Node

Research input truth files:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/order_intents.jsonl
/srv/ai-server/trading/signal_layer/runtime/shadow_positions.json
/srv/ai-server/trading/signal_layer/data/shadow_events.jsonl
```

Research V4 room builder:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/build_v4_execution_room.py
```

Research outputs:

```bash
/srv/ai-server/trading/research_lab/reports/v4_research_room_summary.json
/srv/ai-server/trading/research_lab/reports/v4_policy_truth_report.json
/srv/ai-server/trading/research_lab/reports/execution_policy_advice.json
/srv/ai-server/trading/research_lab/reports/market_sentiment_advice.json
/srv/ai-server/trading/research_lab/reports/market_anchor_summary.json
/srv/ai-server/trading/research_lab/reports/shadow_vs_v4_comparison.json
```

Dashboard publish node:

```bash
/srv/ai-server/trading/signal_layer/scripts/publish_research_dashboard_json.py
```

Published dashboard folder:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports
```

### 17.24 The Five Most Important Debug Questions

When a trade is missing, late, wrong, duplicated, or unprotected, ask in this exact order:

1. Did collector have data?

```bash
systemctl status crypto-ws-collector.service
```

2. Did signal layer produce `_ready` decision in the latest cycle?

```bash
jq . /srv/ai-server/trading/signal_layer/runtime/engine_status.json
tail -200 /srv/ai-server/trading/signal_layer/data/decisions.jsonl
```

3. Did signal policy leave it tradeable or move it to shadow?

```bash
jq . /srv/ai-server/trading/signal_layer/runtime/tradeable_plans.json
jq . /srv/ai-server/trading/signal_layer/runtime/shadow_only_plans.json
```

4. Did V4 see it and turn it into a candidate?

```bash
jq . /srv/ai-server/trading/execution_layer_v4/runtime/raw_signals_snapshot.json
jq . /srv/ai-server/trading/execution_layer_v4/runtime/sanitized_plans.json
jq . /srv/ai-server/trading/execution_layer_v4/runtime/execution_candidates.json
```

5. If submitted, did Binance fill and did V4 protect it?

```bash
jq . /srv/ai-server/trading/execution_layer_v4/runtime/entry_submit_result.json
jq . /srv/ai-server/trading/execution_layer_v4/runtime/recent_fills.json
jq . /srv/ai-server/trading/execution_layer_v4/runtime/protect_position_result.json
jq . /srv/ai-server/trading/execution_layer_v4/runtime/profit_lock_mirror.json
```

This sequence usually identifies the broken node without guessing.

---

## 18. Report Dependency Map: Which Report Is Fed By Which Files

This section maps reporting outputs to their upstream files. It is especially important because several reports are telemetry-only today but are intended to become audit/advice layers later.

Legend:

- `Truth`
  - source of operational truth.
- `Derived`
  - report produced from truth/context.
- `Telemetry-only`
  - visible evidence, not used to block or modify execution.
- `Future audit candidate`
  - telemetry that can later become a formal audit/advice layer.
- `Future policy candidate`
  - report can later feed admin/manual policy decisions, but does not currently auto-apply.

### 18.1 V4 Execution UI Reports

#### V4 Open Positions Panel

Displayed in:

```text
http://192.168.8.61:8094
```

Primary files:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/positions_state.json
/srv/ai-server/trading/execution_layer_v4/runtime/recent_fills.json
/srv/ai-server/trading/execution_layer_v4/runtime/latest_order_intent.json
/srv/ai-server/trading/execution_layer_v4/runtime/latest_protection_plan.json
/srv/ai-server/trading/execution_layer_v4/runtime/profit_lock_mirror.json
```

Secondary/exchange-fed files:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/exchange_info.json
/srv/ai-server/trading/execution_layer_v4/runtime/protect_position_result.json
/srv/ai-server/trading/execution_layer_v4/runtime/lifecycle_reconcile.json
```

Produced/updated by:

- `submit_entry_once.py`
- `sync_recent_fills_once.py`
- `lifecycle_reconcile_once.py`
- `profit_lock_mirror_once.py`
- `protect_position_once.py`

Meaning:

- Shows the current exchange-aware V4 tracked position state.
- Should include planned/actual entry, stop, TP1, TP2, slippage, mark price, PnL USDT, R and profit lock state.

Audit status:

- Operational UI.
- Future audit candidate for:
  - unprotected position duration.
  - stop not moved after BE/TP/profit-lock.
  - stale TP/SL with no position.

#### V4 Closed Trades Panel

Displayed in:

```text
http://192.168.8.61:8094
```

Primary truth:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl
```

UI summary:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades_report.json
```

Supporting files:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/order_intents.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/recent_fills.json
/srv/ai-server/trading/execution_layer_v4/runtime/positions_state.json
```

Produced by:

```bash
/srv/ai-server/trading/execution_layer_v4/sync_closed_trades_once.py
```

Meaning:

- Final realized trade outcomes.
- Source for winrate, net PnL, realized R, locked R, engine performance and policy truth.

Important rule:

- `closed_trades.jsonl` is the append-only truth.
- `closed_trades_report.json` is a display summary and can be limited. Do not use it as the only research truth.

Audit status:

- Operational truth.
- Already feeds V4 policy truth and execution advice.

#### V4 Engine Performance Panel

Displayed in:

```text
http://192.168.8.61:8094
```

Primary dependency:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl
```

Secondary:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades_report.json
```

Produced/aggregated by:

```bash
/srv/ai-server/trading/execution_layer_v4/ui/app.py
```

Metrics:

- total closed
- TP1
- TP2
- stop
- BE stop
- profit lock
- expired/missing where available
- winrate
- total PnL
- expectancy / R

Audit status:

- UI aggregation.
- Future policy candidate, especially with date filters and market anchor.

### 18.2 V4 Execution Quality Telemetry

#### Raw Event Ledger

Truth:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/execution_quality_events.jsonl
```

Summary:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/latest_execution_quality_summary.json
```

Publisher copy:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/execution_quality_summary.json
```

Produced by helper:

```bash
/srv/ai-server/trading/execution_layer_v4/quality_telemetry.py
```

Event producers:

- `run_decision_once.py`
  - event: `decision_snapshot`
  - captures order book, mark, plan-vs-decision mark drift, spread/depth context.

- `submit_entry_once.py`
  - event: `entry_submit_ack`
  - captures submit latency and Binance ACK/response.

- `sync_recent_fills_once.py`
  - event: `entry_fill`
  - captures fill price, fill qty, fee, maker/taker, nearest intent-to-fill latency.

- `protect_position_once.py`
  - event: `protection_ready`
  - captures protection placement readiness and latency.

Displayed in:

```text
Research Intelligence UI -> Execution Quality Telemetry
```

Future audit plan:

This telemetry should become `execution_quality_audit_report.json` after enough data. It can audit:

- signal ready time to decision time.
- decision time to submit ACK.
- submit ACK to actual fill.
- fill to stop/TP protection.
- planned entry vs actual fill slippage.
- spread/depth conditions at decision/submit.
- adverse drift before entry.
- whether slow or high-slippage entries correlate with losses.

Current status:

- Telemetry-only.
- Does not block trades.

Recommended future output:

```bash
/srv/ai-server/trading/research_lab/reports/execution_quality_audit_report.json
```

Recommended future UI placement:

- Research Intelligence page.
- Optional compact V4 UI section.

### 18.3 V4 Research Room Reports

#### V4 Room Raw Copy

Builder:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/build_v4_execution_room.py
```

Primary inputs:

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/positions_state.json
/srv/ai-server/trading/execution_layer_v4/runtime/order_intents.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/latest_execution_quality_summary.json
```

Outputs:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_open_positions.json
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_execution_metrics.json
/srv/ai-server/trading/research_lab/rooms/v4_execution/manifest.json
```

Status:

- Derived research copy of V4 truth.
- Fixed to prefer `closed_trades.jsonl`.

#### V4 Market Flow Attach Report

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/attach_market_flow_to_v4_room.py
```

Inputs:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades.jsonl
/srv/ai-server/trading/research_lab/reports/market_flow_v2_summary.csv
/srv/ai-server/trading/research_lab/features/market_flow
/srv/ai-server/trading/data_lake/parquet/binance_um/funding
/srv/ai-server/trading/data_lake/parquet/binance_um/open_interest
```

Outputs:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades_with_flow.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_market_flow_attach_report.json
```

Feeds:

- `build_v4_research_room_summary.py`
- `build_v4_policy_truth_report.py`
- `build_execution_policy_advice.py`

Audit status:

- Telemetry/research context.
- Future audit candidate for flow-state based execution risk.

#### V4 Price Context Attach Report

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/attach_price_context_to_v4_room.py
```

Inputs:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades.jsonl
/srv/ai-server/trading/data_lake/parquet/binance_um/klines
```

Outputs:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades_enriched.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_price_context_attach_report.json
```

Adds/helps compute:

- candle context.
- entry candle position.
- price path after entry.
- planned vs actual context where available.
- timeframe alignment evidence.

Audit status:

- Telemetry-only today.
- Future audit candidate for:
  - entry too late in candle.
  - entry far from planned level.
  - immediate adverse move after entry.

#### V4 Research Room Summary

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_v4_research_room_summary.py
```

Inputs:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades_with_flow.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades_enriched.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_open_positions.json
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_market_flow_attach_report.json
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_price_context_attach_report.json
```

Output:

```bash
/srv/ai-server/trading/research_lab/reports/v4_research_room_summary.json
```

Published copy:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/v4_research_room_summary.json
```

Displayed:

```text
Research Intelligence UI -> V4 Gerçek Execution Research Room
```

Status:

- Research summary.
- Not a gate.

### 18.4 V4 Policy Truth / Execution Advice

#### V4 Policy Truth Report

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_v4_policy_truth_report.py
```

Primary inputs:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades_with_flow.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades_enriched.jsonl
```

Secondary contexts:

```bash
/srv/ai-server/trading/research_lab/reports/market_flow_v2_summary.csv
/srv/ai-server/trading/research_lab/reports/btc_context_summary.csv
```

Output:

```bash
/srv/ai-server/trading/research_lab/reports/v4_policy_truth_report.json
```

Published copy:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/v4_policy_truth_report.json
```

Displayed:

```text
Research Intelligence UI -> V4 Policy Truth Split
```

Contains:

- top positive policy V4.
- top negative policy V4.
- top positive fingerprint V4.
- top negative fingerprint V4.

Important interpretation:

- The four cards are independent extremes from the same closed universe.
- They are not additive.
- A fingerprint can overlap with a policy.

Status:

- Report-only.
- Future policy candidate after enough sample.

#### Execution Policy Advice

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_execution_policy_advice.py
```

Inputs:

```bash
/srv/ai-server/trading/research_lab/reports/v4_policy_truth_report.json
/srv/ai-server/trading/research_lab/reports/v4_research_room_summary.json
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades.jsonl
```

Likely secondary inputs:

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades_with_flow.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades_enriched.jsonl
```

Output:

```bash
/srv/ai-server/trading/research_lab/reports/execution_policy_advice.json
```

Published copy:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/execution_policy_advice.json
```

Displayed:

- Research Intelligence UI.
- V4 UI panel.

Current possible actions:

- `block_new_entries`
- `risk_reduce`
- `allow_normal`

Current status:

- Report-only.
- Does not patch V4 config.
- Does not auto-disable engines.

Future audit/policy plan:

- Convert to admin-visible recommendation first.
- Only after repeated evidence should it become operator-approved policy automation.

### 18.5 Shadow Reports

#### Shadow Positions / Summary

Primary shadow state:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_positions.json
```

Shadow summary:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_summary.json
```

Event stream:

```bash
/srv/ai-server/trading/signal_layer/data/shadow_events.jsonl
```

Plan sources:

```bash
/srv/ai-server/trading/signal_layer/runtime/tradeable_plans.json
/srv/ai-server/trading/signal_layer/runtime/shadow_only_plans.json
```

Producer:

```bash
/srv/ai-server/trading/signal_layer/scripts/run_shadow_tracker.py
```

Displayed:

```text
Shadow dashboard
```

Status:

- Paper/shadow truth.
- Used for comparison, not for exchange truth.

#### Shadow Online Learning Report

Script:

```bash
/srv/ai-server/trading/signal_layer/scripts/shadow_online_learning_report.py
```

Inputs:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_positions.json
/srv/ai-server/trading/signal_layer/data/shadow_events.jsonl
```

Output:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_online_learning_report.json
```

Status:

- Shadow telemetry/report.
- Future research input.

#### Research Policy Effectiveness Report

Script:

```bash
/srv/ai-server/trading/signal_layer/scripts/build_research_policy_effectiveness_report.py
```

Inputs:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_positions.json
/srv/ai-server/trading/signal_layer/data/shadow_events.jsonl
/srv/ai-server/trading/signal_layer/runtime/shadow_online_learning_report.json
/srv/ai-server/trading/research_lab/reports/shadow_policy_emulation_plan.json
```

Outputs:

```bash
/srv/ai-server/trading/signal_layer/reports/research_policy_effectiveness_report.json
/srv/ai-server/trading/signal_layer/reports/research_policy_effectiveness_report.md
```

Published copy:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/research_policy_effectiveness_report.json
```

Displayed:

```text
Research Intelligence UI -> Top Positive Policies / Top Negative Fingerprints
```

Status:

- Shadow/research report.
- Not V4 execution truth.
- Useful as a contrast against V4 real execution.

#### Research Policy Promotion Queue

Script:

```bash
/srv/ai-server/trading/signal_layer/scripts/build_research_policy_promotion_queue.py
```

Inputs:

```bash
/srv/ai-server/trading/signal_layer/reports/research_policy_effectiveness_report.json
/srv/ai-server/trading/research_lab/reports/research_adaptive_policy_candidates.json
```

Outputs:

```bash
/srv/ai-server/trading/signal_layer/reports/research_policy_promotion_queue.json
/srv/ai-server/trading/signal_layer/reports/research_policy_promotion_queue.md
```

Published copy:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/research_policy_promotion_queue.json
```

Displayed:

```text
Research Intelligence UI -> Promotion / Risk Review Queue
```

Status:

- Human review queue.
- Not automatic.

### 18.6 Shadow vs V4 Comparison

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_shadow_vs_v4_comparison.py
```

Inputs:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_positions.json
/srv/ai-server/trading/signal_layer/data/shadow_events.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/order_intents.jsonl
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_closed_trades.jsonl
```

Output:

```bash
/srv/ai-server/trading/research_lab/reports/shadow_vs_v4_comparison.json
```

Published copy:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/shadow_vs_v4_comparison.json
```

Displayed:

```text
Research Intelligence UI -> Shadow vs V4
```

Purpose:

- explain where shadow and V4 agree/disagree.
- find optimistic paper assumptions.
- identify execution-specific decay.

Status:

- Comparison telemetry.
- Future audit candidate for "paper-to-real divergence".

### 18.7 Market Context Reports

#### BTC Context Summary

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_btc_features.py
```

Inputs:

```bash
/srv/ai-server/trading/data_lake/parquet/binance_um/klines
/srv/ai-server/trading/research_lab/config/symbols.txt
/srv/ai-server/trading/research_lab/config/research_config.json
```

Outputs:

```bash
/srv/ai-server/trading/research_lab/features/btc_context
/srv/ai-server/trading/research_lab/reports/btc_context_summary.csv
```

Feeds:

- `analyze_research_archive_vs_btc_context.py`
- `build_market_breadth.py`
- `enrich_main_research_context.py`
- shadow/research policy context.

Status:

- Research context.
- Existing historical dependency; do not remove.

#### BTC/ETH Market Anchor Summary

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_market_anchor_features.py
```

Inputs:

```bash
/srv/ai-server/trading/data_lake/parquet/binance_um/klines
/srv/ai-server/trading/research_lab/config/symbols.txt
/srv/ai-server/trading/research_lab/config/research_config.json
```

Outputs:

```bash
/srv/ai-server/trading/research_lab/features/market_anchor_context
/srv/ai-server/trading/research_lab/reports/market_anchor_summary.csv
/srv/ai-server/trading/research_lab/reports/market_anchor_summary.json
```

Published copy:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/market_anchor_summary.json
```

Displayed:

```text
Research Intelligence UI -> BTC / ETH Market Anchor
```

Current fields:

- `primary_market_anchor`
- `anchor_corr_abs_48`
- `anchor_context`
- `btc_corr_48`
- `eth_corr_48`
- `btc_beta_48`
- `eth_beta_48`
- `symbol_vs_btc_12`
- `symbol_vs_eth_12`

Status:

- Telemetry-only.
- Future audit/policy candidate:
  - BTC filter may be misleading for ETH-anchored symbols.
  - ETH context may better explain long/short quality.

#### Market Breadth Summary

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_market_breadth.py
```

Input:

```bash
/srv/ai-server/trading/research_lab/reports/btc_context_summary.csv
```

Outputs:

```bash
/srv/ai-server/trading/research_lab/reports/market_breadth.csv
/srv/ai-server/trading/research_lab/reports/market_breadth_summary.json
/srv/ai-server/trading/research_lab/reports/market_breadth_latest.txt
```

Feeds:

- `build_market_sentiment_advice.py`
- `build_meta_regime_forecast.py`
- research UI overlay.

Status:

- Research context.

#### Market Flow Summary

Data lake producers:

```bash
/srv/ai-server/trading/data_lake/scripts/update_market_flow_api.py
/srv/ai-server/trading/data_lake/scripts/update_open_interest_recent.py
```

Raw inputs:

```bash
/srv/ai-server/trading/data_lake/parquet/binance_um/funding
/srv/ai-server/trading/data_lake/parquet/binance_um/open_interest
```

Feature script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_market_flow_features.py
```

Flow state script:

```bash
/srv/ai-server/trading/research_lab/scripts/rebuild_flow_state_v2.py
```

Outputs:

```bash
/srv/ai-server/trading/research_lab/reports/market_flow_summary.csv
/srv/ai-server/trading/research_lab/reports/market_flow_v2_summary.csv
```

Feeds:

- signal enrichment.
- V4 room flow attach.
- policy truth.
- sentiment/research overlay.

Status:

- Research context.
- Future policy/audit candidate.

### 18.8 Sentiment / Regime / LLM Reports

#### Market Sentiment Advice

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_market_sentiment_advice.py
```

Inputs:

```bash
/srv/ai-server/trading/research_lab/reports/market_breadth_summary.json
/srv/ai-server/trading/research_lab/reports/research_ui_overlay.json
/srv/ai-server/trading/research_lab/reports/v4_research_room_summary.json
/srv/ai-server/trading/research_lab/reports/execution_policy_advice.json
```

External live input:

```text
Binance Futures public 24h ticker API
```

Output:

```bash
/srv/ai-server/trading/research_lab/reports/market_sentiment_advice.json
```

Published copy:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/market_sentiment_advice.json
```

Displayed:

- Research Intelligence UI.
- V4 UI.
- Hub compact sentiment section.

Status:

- Telemetry-only.
- Future policy candidate for risk multiplier by side:
  - if market is broadly short/bearish, long risk can be reduced.
  - if market is broadly long/bullish, short risk can be reduced.

Current rule:

- Does not auto-change margin, leverage, side or engine controls.

#### Research UI Overlay

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_research_ui_overlay.py
```

Likely inputs:

```bash
/srv/ai-server/trading/research_lab/reports/market_breadth_summary.json
/srv/ai-server/trading/research_lab/reports/meta_regime_forecast.json
/srv/ai-server/trading/research_lab/reports/regime_instability_monitor.json
/srv/ai-server/trading/research_lab/reports/edge_early_warning_summary.json
/srv/ai-server/trading/research_lab/reports/drift_retraining_monitor.json
```

Outputs:

```bash
/srv/ai-server/trading/research_lab/reports/research_ui_overlay.json
/srv/ai-server/trading/signal_layer/runtime/research_ui_overlay.json
```

Displayed:

- Hub compact research market report.
- Research Intelligence.

Status:

- Market/regime telemetry.

#### LLM Context Pack

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_llm_context_pack.py
```

Inputs include:

```bash
/srv/ai-server/trading/research_lab/reports/research_cycle_summary.json
/srv/ai-server/trading/research_lab/reports/market_breadth_summary.json
/srv/ai-server/trading/research_lab/reports/counterfactual_btc_context_filters.csv
/srv/ai-server/trading/research_lab/reports/counterfactual_flow_filters.csv
/srv/ai-server/trading/research_lab/reports/v4_research_room_summary.json
/srv/ai-server/trading/research_lab/reports/v4_policy_truth_report.json
/srv/ai-server/trading/research_lab/reports/execution_policy_advice.json
```

Output:

```bash
/srv/ai-server/trading/research_lab/reports/llm_context_pack.json
```

Status:

- LLM input pack.
- Not an execution dependency.

#### LLM Evidence Pack

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_llm_evidence_pack.py
```

Inputs include:

```bash
/srv/ai-server/trading/research_lab/reports/llm_context_pack.json
/srv/ai-server/trading/research_lab/reports/v4_research_room_summary.json
/srv/ai-server/trading/research_lab/reports/market_breadth_summary.json
/srv/ai-server/trading/research_lab/reports/execution_policy_advice.json
```

Output:

```bash
/srv/ai-server/trading/research_lab/reports/llm_evidence_pack.json
```

Status:

- LLM/reporting input.

#### LLM Research Report

Script:

```bash
/srv/ai-server/trading/research_lab/scripts/build_llm_research_report.py
```

Inputs:

```bash
/srv/ai-server/trading/research_lab/reports/llm_context_pack.json
/srv/ai-server/trading/research_lab/reports/llm_evidence_pack.json
```

Outputs:

```bash
/srv/ai-server/trading/research_lab/reports/llm_research_report_latest.md
/srv/ai-server/trading/research_lab/reports/llm_research_report_latest.txt
/srv/ai-server/trading/signal_layer/runtime/llm_research_report_latest.md
/srv/ai-server/trading/signal_layer/runtime/llm_research_report_latest.txt
```

Displayed:

- Hub compact research section.
- Previously shadow UI, now removed from shadow UI to reduce clutter.

Status:

- Narrative/report only.
- Future human decision support.

### 18.9 Dashboard Publisher Dependencies

Publisher:

```bash
/srv/ai-server/trading/signal_layer/scripts/publish_research_dashboard_json.py
```

Source -> destination map:

```text
signal_layer/reports/research_intelligence_bundle.json
  -> signal_layer/dashboard/reports/research_intelligence_bundle.json

signal_layer/reports/research_policy_effectiveness_report.json
  -> signal_layer/dashboard/reports/research_policy_effectiveness_report.json

signal_layer/reports/research_policy_promotion_queue.json
  -> signal_layer/dashboard/reports/research_policy_promotion_queue.json

signal_layer/runtime/research_ui_overlay.json
  -> signal_layer/dashboard/runtime/research_ui_overlay.json

research_lab/reports/v4_research_room_summary.json
  -> signal_layer/dashboard/reports/v4_research_room_summary.json

research_lab/reports/shadow_vs_v4_comparison.json
  -> signal_layer/dashboard/reports/shadow_vs_v4_comparison.json

research_lab/reports/v4_policy_truth_report.json
  -> signal_layer/dashboard/reports/v4_policy_truth_report.json

research_lab/reports/market_anchor_summary.json
  -> signal_layer/dashboard/reports/market_anchor_summary.json

research_lab/rooms/v4_execution/v4_price_context_attach_report.json
  -> signal_layer/dashboard/reports/v4_price_context_attach_report.json

research_lab/rooms/v4_execution/v4_market_flow_attach_report.json
  -> signal_layer/dashboard/reports/v4_market_flow_attach_report.json

execution_layer_v4/runtime/latest_execution_quality_summary.json
  -> signal_layer/dashboard/reports/execution_quality_summary.json
```

Manifest:

```bash
/srv/ai-server/trading/signal_layer/dashboard/reports/research_dashboard_publish_manifest.json
```

Status:

- This is the bridge from research/runtime files into browser-readable dashboard files.

### 18.10 Telemetry-Only Today, Future Audit Tomorrow

These are currently telemetry-only and should not be treated as active gates:

1. Execution Quality Telemetry

```bash
/srv/ai-server/trading/execution_layer_v4/runtime/execution_quality_events.jsonl
/srv/ai-server/trading/execution_layer_v4/runtime/latest_execution_quality_summary.json
```

Future audit:

- slippage audit.
- latency audit.
- protection delay audit.
- entry-candle timing audit.

2. Market Sentiment Advice

```bash
/srv/ai-server/trading/research_lab/reports/market_sentiment_advice.json
```

Future policy:

- side-based risk multipliers.
- no immediate hard block unless proven.

3. BTC/ETH Market Anchor

```bash
/srv/ai-server/trading/research_lab/reports/market_anchor_summary.json
```

Future audit:

- compare V4 wins/losses by `primary_market_anchor`.
- detect where BTC-only filters misread ETH-driven symbols.

4. Execution Policy Advice

```bash
/srv/ai-server/trading/research_lab/reports/execution_policy_advice.json
```

Future policy:

- admin-visible recommended engine/side risk reduction.
- maybe later controlled automation.

5. Shadow vs V4 Comparison

```bash
/srv/ai-server/trading/research_lab/reports/shadow_vs_v4_comparison.json
```

Future audit:

- paper-to-real divergence.
- shadow optimism detector.
- execution quality drift detector.

6. Price Context Attach

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_price_context_attach_report.json
```

Future audit:

- candle phase.
- entry location.
- post-entry excursion.

7. Market Flow Attach

```bash
/srv/ai-server/trading/research_lab/rooms/v4_execution/v4_market_flow_attach_report.json
```

Future audit:

- flow-regime risk by engine/side.
- OI/funding crowding risk.

### 18.11 Do Not Confuse These Three Truth Levels

1. Signal truth

```bash
signal_layer/data/decisions.jsonl
signal_layer/runtime/tradeable_plans.json
signal_layer/runtime/shadow_only_plans.json
```

Meaning:

- what the strategy/policy layer said.

2. Exchange execution truth

```bash
execution_layer_v4/runtime/order_intents.jsonl
execution_layer_v4/runtime/recent_fills.json
execution_layer_v4/runtime/closed_trades.jsonl
execution_layer_v4/runtime/positions_state.json
```

Meaning:

- what V4 tried and what Binance/demo actually did.

3. Research truth

```bash
research_lab/rooms/v4_execution/*.jsonl
research_lab/reports/*.json
signal_layer/dashboard/reports/*.json
```

Meaning:

- derived reports and analysis.
- useful for decisions, but not the raw operational truth.

When debugging, always start from the lowest truth level that matches the question.

---

## 19. Shadow Architecture Deep Dive

This section explains the original shadow system in enough detail that another session can reason about it without touching V4.

### 19.1 What Shadow Is

Shadow is a paper/simulation layer inside `signal_layer`.

It does not send exchange orders. It:

- reads accepted plan files.
- opens simulated positions.
- watches collector prices.
- marks TP1 / TP2 / stop / BE / profit-lock outcomes.
- writes state, event and summary files.
- feeds dashboards and research.

Main root:

```bash
/srv/ai-server/trading/signal_layer
```

Main wrapper script:

```bash
/srv/ai-server/trading/signal_layer/scripts/run_shadow_tracker.py
```

Actual engine:

```bash
/srv/ai-server/trading/signal_layer/services/shadow_tracker.py
```

Main service:

```bash
signal-shadow-tracker.service
```

Dashboard service:

```bash
signal-shadow-dashboard.service
```

Dashboard:

```text
http://192.168.8.61:8721/dashboard/shadow_tracker.html
```

### 19.2 Shadow Services

#### signal-shadow-tracker.service

Systemd definition:

```ini
[Service]
Type=simple
User=ollama
WorkingDirectory=/srv/ai-server/trading/signal_layer
ExecStart=/srv/ai-server/trading/signal_layer/.venv/bin/python scripts/run_shadow_tracker.py --collector-url http://127.0.0.1:8000 --interval 10
Restart=always
RestartSec=3
```

Meaning:

- runs forever.
- every 10 seconds reads plans/state/prices and updates shadow lifecycle.
- uses collector API at `http://127.0.0.1:8000`.

#### signal-shadow-dashboard.service

Systemd definition:

```ini
[Service]
Type=simple
User=ollama
WorkingDirectory=/srv/ai-server/trading/signal_layer/dashboard
ExecStart=/usr/bin/python3 /srv/ai-server/trading/signal_layer/dashboard/admin_dashboard_server.py
Restart=always
RestartSec=3
```

Meaning:

- serves shadow dashboard and dashboard JSON endpoints.

### 19.3 Shadow Wrapper Script

File:

```bash
/srv/ai-server/trading/signal_layer/scripts/run_shadow_tracker.py
```

Default arguments:

```text
--collector-url http://127.0.0.1:8000
--plans runtime/tradeable_plans.json
--state runtime/shadow_positions.json
--events data/shadow_events.jsonl
--summary runtime/shadow_summary.json
--closed-history data/closed_positions_history.jsonl
--interval 10
```

What it does:

```python
tracker = ShadowTracker(ShadowConfig(...))
summary = tracker.run_once()
```

So the wrapper is thin. The real rules are in:

```bash
services/shadow_tracker.py
```

### 19.4 Shadow Input Files

Primary plan input:

```bash
/srv/ai-server/trading/signal_layer/runtime/tradeable_plans.json
```

This file is produced by the signal cycle:

```bash
/usr/local/bin/signal_layer_cycle.sh
  -> scripts/run_trade_policy.py
  -> scripts/enrich_main_research_context.py
  -> scripts/apply_main_research_policy_emulation.py
  -> scripts/sanitize_tradeable_plans.py
  -> scripts/enrich_continuation_score.py
  -> scripts/apply_main_continuation_policy_emulation.py
```

Shadow-only plan input:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_only_plans.json
```

This contains plans that are useful for observation but not main tradeable output.

Append-only plan history:

```bash
/srv/ai-server/trading/signal_layer/data/tradeable_plans.jsonl
/srv/ai-server/trading/signal_layer/data/shadow_only_plans.jsonl
```

Collector price input:

```text
http://127.0.0.1:8000
```

Research context fallback inputs used by shadow tracker:

```bash
/srv/ai-server/trading/research_lab/reports/market_flow_v2_summary.csv
/srv/ai-server/trading/research_lab/reports/btc_context_summary.csv
```

### 19.5 Shadow Output Files

Main state:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_positions.json
```

Main summary:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_summary.json
```

Event stream:

```bash
/srv/ai-server/trading/signal_layer/data/shadow_events.jsonl
```

Closed history:

```bash
/srv/ai-server/trading/signal_layer/data/closed_positions_history.jsonl
```

Dashboard reads:

```bash
/srv/ai-server/trading/signal_layer/runtime/shadow_summary.json
/srv/ai-server/trading/signal_layer/runtime/shadow_positions.json
/srv/ai-server/trading/signal_layer/data/shadow_events.jsonl
```

At handoff time example shadow summary:

```text
total: 114
active_count: 12
closed_count: 102
by_status:
  stopped: 63
  stopped_after_tp1: 23
  tp2_hit: 16
  active: 10
  break_even: 2
by_outcome:
  lost: 38
  won_profit_lock_stop: 25
  won_tp1_be_stop: 23
  won_tp2: 16
```

These numbers are moving while the service runs.

### 19.6 Shadow Position Identity

Shadow position id:

```text
symbol|engine|side|entry|source_signal_created_at
```

Built in:

```python
ShadowTracker._plan_id()
```

Example:

```text
PLAYUSDT|intraday_short_15m|short|0.08051196428571429|2026-05-30T18:30:11.147194+00:00
```

Shadow also stores deterministic source hash:

```text
source_plan_hash
```

Built from:

- symbol
- engine
- timeframe
- side
- entry
- stop
- tp1
- tp2
- rr1
- rr2
- source signal created_at
- sanitizer version
- quality gate version

Purpose:

- compare shadow positions with V4 execution candidates/trades.
- avoid relying only on symbol/time.

### 19.7 Shadow Opening Flow

Inside:

```bash
services/shadow_tracker.py
```

Method:

```python
ShadowTracker.run_once()
```

Opening flow:

1. Load plans from `runtime/tradeable_plans.json`.
2. Load existing state from `runtime/shadow_positions.json`.
3. Cancel duplicate active positions if configured.
4. Build active symbol set.
5. For each plan:
   - check symbol/side.
   - skip if one active position already exists for same symbol.
   - run opening guards.
   - skip if same plan id already exists.
   - require fresh collector price.
   - require plan passes tracker-specific rules.
   - require current price is not already beyond stop / too adverse.
   - create new shadow position.
   - append `opened` event.

New position creation:

```python
_new_position()
```

Event:

```text
opened
```

### 19.8 Shadow Opening Guards

Configured in `ShadowConfig`:

```python
max_price_age_seconds = 15.0
max_collector_latency_ms = 1500.0
max_price_cache_age_ms = 120000.0
one_active_position_per_symbol = True
cancel_existing_duplicates = True
enable_opening_guards = True
same_entry_duplicate_cooldown_min = 1440.0
loss_symbol_cooldown_min = 180.0
loss_engine_side_cooldown_min = 360.0
duplicate_entry_tolerance_pct = 0.03
max_stop_distance_5m_pct = 1.50
max_stop_distance_15m_pct = 2.50
max_stop_distance_4h_pct = 4.00
```

Important behavior:

- shadow prevents multiple active positions for the same symbol.
- shadow skips duplicate same symbol/engine/side/entry within 1440 minutes.
- after losses it adds cooldown.
- it blocks absurd stop distances.
- it refuses stale collector prices for new opens.
- it refuses opening if current price is already too adverse relative to plan.

This explains why shadow can show a plan differently than V4 candidate list if:

- plan appears in shadow-only.
- current price failed opening guard.
- duplicate active symbol exists.
- cooldown is active.
- collector price stale.

### 19.9 Main Shadow vs Experimental Shadow Rules

The same `ShadowTracker` class is reused for:

1. Main shadow.
2. Experimental shadow.
3. Experimental relaxed TP1 shadow.

It detects experimental mode from paths:

```python
_is_experimental_tracker()
```

Main tracker rules:

- main tracker only opens core engines:

```text
intraday_long_15m
intraday_short_15m
swing_long_4h
swing_short_4h
```

- requires `quality_gate_version`.
- blocks `shadow_only`, `sanitized_from_tradeable`, policy blocked plans unless relaxed mode.

Experimental tracker rules:

- only opens pro scalp engines:

```text
pro_scalp_long_5m
pro_scalp_short_5m
```

- requires:
  - `experimental_filter_policy`
  - `quality_gate_version`
  - `tradeable` not false.

Relaxed experimental shadow:

- can intentionally track rejected/sanitized plans for telemetry research if `relaxed_shadow_tradeable` is set.
- this is for research only.

### 19.10 Shadow Position State Fields

When a position opens, shadow freezes many fields so later research can analyze "what was known at entry".

Core fields:

- `symbol`
- `engine`
- `timeframe`
- `side`
- `status`
- `opened_at`
- `updated_at`
- `entry`
- `stop`
- `initial_stop`
- `tp1`
- `tp2`
- `rr1`
- `rr2`
- `score`
- `confidence`
- `risk_level`

Risk/exit fields:

- `partial_tp1_pct`
- `partial_tp2_pct`
- `break_even_after_tp1`
- `break_even_stop`
- `trailing_enabled`
- `trailing_after`
- `trailing_atr_mult`
- `trailing_mode`
- `trailing_swing_lookback`
- `max_hold_minutes`

Quality/research fields:

- `quality_score`
- `quality_reasons`
- `quality_gate_version`
- `continuation_score`
- `continuation_state`
- `continuation_quality`
- `continuation_risk_score`
- `weak_acceptance_score`
- `weak_acceptance_level`
- `continuation_behavior_label`
- `sanitizer_version`
- `research_context`
- `context_meta`
- `main_research_policy_emulation`
- `main_continuation_policy_emulation`
- `experimental_research_policy_emulation`
- `experimental_continuation_policy_emulation`

Telemetry fields:

- `collector_latency_ms`
- `event_age_ms`
- `cache_age_ms`
- `latency_quality`
- `max_favorable_R`
- `max_adverse_R`
- `time_to_max_favorable_min`

Important:

- These entry-time features are frozen for ML/research safety.
- Do not overwrite old entry features while updating positions.

### 19.11 Shadow Update Flow

Method:

```python
_update_position()
```

Runs for every non-closed position.

Flow:

1. Pull latest tick from collector.
2. Update:
   - `last_price`
   - `last_price_at`
   - `updated_at`
   - `unrealized_pct`
   - excursion metrics
   - latency metrics
3. If price stale, mark stale and stop lifecycle decision for that tick.
4. If position is old and no TP1 reached, may expire.
5. Apply hard profit lock.
6. If TP1 already hit, apply smart profit lock and pro trailing.
7. Check TP2.
8. Check TP1.
9. Check stop.
10. If TP1 is active and no final close, status becomes `break_even` or `tp1_hit`.

### 19.12 Shadow Lifecycle Statuses

Important statuses:

- `active`
  - newly opened, no TP1/TP2/stop yet.

- `tp1_hit`
  - TP1 touched.
  - partial TP1 is considered realized.

- `break_even`
  - TP1 hit and break-even stop armed.

- `tp2_hit`
  - TP2 hit.
  - final winner.

- `stopped`
  - stopped before TP1.
  - can be loss, break-even, or profit-lock win depending stop vs entry.

- `stopped_after_tp1`
  - stopped after TP1.
  - usually `won_tp1_be_stop`.

- `expired`
  - timed out before TP1.

- `cancelled`
  - duplicate active symbol cancelled.

### 19.13 Shadow Outcomes

Important outcomes:

- `lost`
  - stopped at negative stop before TP1.

- `won_tp2`
  - TP2 hit.

- `won_tp1_be_stop`
  - TP1 hit, then stopped after TP1/BE.

- `won_profit_lock_stop`
  - stop was moved to positive side and later hit.

- `break_even_stop`
  - stopped exactly at break-even.

- `expired_no_tp1`
  - aged out before TP1.

- `duplicate_cancelled`
  - duplicate active symbol position was cancelled.

Dashboard display normalizes these into human-readable labels.

### 19.14 Shadow TP1 / TP2 Logic

For long:

- TP1 hit if `price >= tp1`
- TP2 hit if `price >= tp2`
- stop hit if `price <= stop`

For short:

- TP1 hit if `price <= tp1`
- TP2 hit if `price <= tp2`
- stop hit if `price >= stop`

TP2 check happens before TP1 check in update flow. If TP2 is reached:

```text
status = tp2_hit
outcome = won_tp2
realized_pct_est = partial TP1 PnL + partial TP2 PnL
event = tp2_hit
```

If TP1 is reached first:

```text
tp1_hit = true
status = tp1_hit
break_even_armed = break_even_after_tp1
stop moves at least to break_even_stop
realized_pct_est = partial TP1 estimate
event = tp1_hit
```

### 19.15 Shadow Break-Even Logic

On TP1:

- if `break_even_after_tp1` is true, stop is moved to `break_even_stop`.
- default `break_even_stop` is entry.

Stop loosening protection:

- long: stop can only move upward.
- short: stop can only move downward.

This matters because hard/smart profit lock may have already placed a better stop than BE.

### 19.16 Shadow Profit Lock Logic

Shadow has two profit-lock concepts:

1. Hard profit lock before TP1 and after TP1.
2. Smart profit lock after TP1.

Config:

```python
enable_smart_profit_lock = True
min_profit_lock_pct_after_tp1 = 0.25
profit_lock_fraction_after_tp1 = 0.35
max_profit_lock_pct_after_tp1 = 3.00
min_profit_lock_improvement_pct = 0.05

enable_hard_profit_lock_before_tp1 = True
hard_profit_lock_start_pct = 1.0
hard_profit_lock_mid_pct = 2.0
hard_profit_lock_high_pct = 4.0
hard_profit_lock_fraction_start = 0.12
hard_profit_lock_fraction_mid = 0.30
hard_profit_lock_fraction_high = 0.45
hard_profit_lock_min_locked_pct = 0.05
hard_profit_lock_max_locked_pct = 5.00
hard_profit_lock_min_improvement_pct = 0.03
```

Important implementation note:

- The comments in current `shadow_tracker.py` say hard profit lock is now R-based.
- Intended thresholds:
  - 15m:
    - below `+0.80R`: no stop move
    - `>= +0.80R`: small positive lock
    - `>= +1.20R`: `+0.40R` lock
    - `>= +1.80R`: `+0.80R` lock
  - 4h:
    - below `+1.00R`: no stop move
    - `>= +1.00R`: small positive lock
    - `>= +1.50R`: `+0.50R` lock
    - `>= +2.20R`: `+1.00R` lock

Stop never loosens:

- long: stop only moves up.
- short: stop only moves down.

Events:

- `hard_profit_lock_update`
- `smart_profit_lock_update`
- `trailing_stop_update`

Outcome:

- If stop is hit before TP1 but stop has moved positive, outcome becomes:

```text
won_profit_lock_stop
```

This is why profit lock must be preserved when comparing shadow and V4.

### 19.17 Shadow Pro Trailing

Config:

```python
enable_pro_trailing = True
swing_buffer_atr_mult = 0.15
min_trailing_improvement_atr_mult = 0.05
```

Purpose:

- after TP1, stop can trail using recent swing high/low structure.
- it is combined with smart profit lock.
- smart lock can move stop immediately; pro trailing follows structure.

Event:

```text
trailing_stop_update
```

### 19.18 Shadow Stale Price Protection

Config:

```python
max_price_cache_age_ms = 120000.0
```

If price is stale:

- position is not lifecycle-closed on stale data.
- fields set:
  - `price_stale`
  - `stale_reason`
  - `stale_cache_age_ms`
  - `stale_marked_at`

Event:

```text
price_stale_skip
```

Purpose:

- avoid TP/SL/profit-lock decisions from stale cached collector data.

### 19.19 Shadow Closed History

Closed history file:

```bash
/srv/ai-server/trading/signal_layer/data/closed_positions_history.jsonl
```

Functions:

```python
_append_closed_history_rows()
_recent_closed_with_history()
```

Closed history key:

```python
id or position_id or symbol|engine|side|entry|opened_at|time|updated_at
```

Closed position detection:

Events:

- `stopped`
- `tp2_hit`
- `expired`

Statuses:

- `stopped`
- `stopped_after_tp1`
- `tp2_hit`
- `expired`
- `break_even`
- `cancelled`

Outcomes:

- `lost`
- `won_tp2`
- `won_tp1_be_stop`
- `won_profit_lock_stop`
- `expired_no_tp1`
- `break_even_stop`

Dashboard recent closed uses merged:

- closed history rows.
- current closed positions.

Limit:

```text
750 recent closed
```

### 19.20 Shadow Summary

Built by:

```python
_build_summary()
```

Output:

```bash
runtime/shadow_summary.json
```

Fields:

- `updated_at`
- `total`
- `active_count`
- `closed_count`
- `by_status`
- `by_engine`
- `by_outcome`
- `by_latency_quality`
- `latency`
- `active`
- `recent_closed`

Position enrichment for summary:

```python
_enrich_position_for_summary()
```

Adds:

- `locked_pct`
- `locked_positive`
- `locked_source = stop_vs_entry`

Meaning of locked percentage:

- positive: stop is beyond entry in profit.
- negative: stop still leaves loss if hit.

### 19.21 Shadow Events

Event file:

```bash
data/shadow_events.jsonl
```

Open/update events:

- `opened`
- `tp1_hit`
- `tp2_hit`
- `stopped`
- `expired`
- `hard_profit_lock_update`
- `smart_profit_lock_update`
- `trailing_stop_update`
- `price_stale_skip`
- `duplicate_cancelled`

Skip events:

- `duplicate_active_symbol`
- `opening_guard_skip`
- `freshness_guard_skip`
- `tracker_plan_guard_skip`
- `opening_price_guard_skip`

Each event usually includes:

- `time`
- `symbol`
- `engine`
- `side`
- `status`
- `outcome`
- `entry`
- `last_price`
- `stop`
- `tp1`
- `tp2`
- `realized_pct_est`
- `risk_pct`
- `tp1_r`
- `tp2_r`
- continuation metadata
- collector latency/cache age

These events feed research and are useful for debugging shadow behavior.

### 19.22 Shadow Dashboard Architecture

Dashboard server:

```bash
/srv/ai-server/trading/signal_layer/dashboard/admin_dashboard_server.py
```

Dashboard HTML:

```bash
/srv/ai-server/trading/signal_layer/dashboard/shadow_tracker.html
```

Key dashboard reads:

```bash
/runtime/shadow_summary.json
/dashboard/main_summary.json
/experimental_relaxed_tp1_shadow_summary.json
/dashboard/experimental_relaxed_tp1_shadow_summary.json
```

Dashboard computes/normalizes:

- TP1 touched.
- TP2 hit.
- BE stop.
- true stop/lost.
- profit lock stop display.
- locked `% / R`.
- per-engine totals:
  - total
  - TP1
  - TP2
  - stop
  - BE stop
  - expired
  - expectancy

Important UI detail:

- Shadow dashboard display is a view. It should not be treated as the raw truth.
- Raw truth is `shadow_positions.json` and `shadow_events.jsonl`.

### 19.23 Shadow Research Context

Shadow positions carry a frozen `research_context`.

Method:

```python
_shadow_research_context()
```

It preserves plan-level `research_context` and fills missing fields from:

```bash
/srv/ai-server/trading/research_lab/reports/market_flow_v2_summary.csv
/srv/ai-server/trading/research_lab/reports/btc_context_summary.csv
```

Fields can include:

- `btc_context`
- `relative_strength_score`
- `corr_bucket`
- `flow_state_v2`
- `funding_z_63`
- `oi_pct_4`
- `oi_z_48`
- global overlay snapshot

Current important limitation:

- historical shadow context is BTC based.
- new BTC/ETH market anchor is now available in research, but not yet deeply integrated into old shadow frozen context.

Future work:

- attach `primary_market_anchor`, `eth_context`, `eth_corr_48` to shadow entry context for new positions.
- keep it telemetry-only until proven.

### 19.24 Shadow And V4 Independence

Shadow does not write V4 files.

Shadow writes:

```bash
signal_layer/runtime/shadow_positions.json
signal_layer/runtime/shadow_summary.json
signal_layer/data/shadow_events.jsonl
signal_layer/data/closed_positions_history.jsonl
```

V4 writes:

```bash
execution_layer_v4/runtime/order_intents.jsonl
execution_layer_v4/runtime/positions_state.json
execution_layer_v4/runtime/recent_fills.json
execution_layer_v4/runtime/closed_trades.jsonl
```

Shared upstream:

- both originate from signal layer outputs.
- both may refer to same `source_plan_hash`.

Shared downstream:

- research compares them.

Important:

- Clearing shadow dashboard/history should not directly mutate V4 runtime files.
- But it can affect comparison reports if research consumes shadow files afterward.

### 19.25 Experimental Shadow Architecture

Experimental service:

```bash
signal-experimental-cycle.service
```

It invokes `run_shadow_tracker.py` twice with alternate paths:

Experimental main:

```bash
--plans runtime/experimental_plans.json
--state runtime/experimental_positions.json
--events data/experimental_events.jsonl
--summary runtime/experimental_summary.json
--closed-history data/experimental_closed_positions_history.jsonl
```

Experimental relaxed TP1 shadow:

```bash
--plans runtime/experimental_relaxed_tp1_shadow_plans.json
--state runtime/experimental_relaxed_tp1_shadow_positions.json
--events data/experimental_relaxed_tp1_shadow_events.jsonl
--summary runtime/experimental_relaxed_tp1_shadow_summary.json
--closed-history data/experimental_relaxed_tp1_shadow_closed_positions_history.jsonl
```

At handoff time example:

Experimental summary:

```text
total: 63
active_count: 0
closed_count: 63
engine: pro_scalp_long_5m
```

Experimental relaxed TP1:

```text
total: 618
active_count: 1
closed_count: 617
engines: pro_scalp_long_5m, pro_scalp_short_5m
```

Purpose:

- research/pro-scaler telemetry.
- not the active V4 exchange execution source.

### 19.26 Shadow Reset / Cleanup Safety

If manually cleaning shadow:

Files that affect shadow:

```bash
runtime/shadow_positions.json
runtime/shadow_summary.json
data/shadow_events.jsonl
data/closed_positions_history.jsonl
```

Files that affect experimental shadow:

```bash
runtime/experimental_positions.json
runtime/experimental_summary.json
data/experimental_events.jsonl
data/experimental_closed_positions_history.jsonl
runtime/experimental_relaxed_tp1_shadow_positions.json
runtime/experimental_relaxed_tp1_shadow_summary.json
data/experimental_relaxed_tp1_shadow_events.jsonl
data/experimental_relaxed_tp1_shadow_closed_positions_history.jsonl
```

Before cleanup:

```bash
systemctl stop signal-shadow-tracker.service
cp runtime/shadow_positions.json runtime/shadow_positions.json.bak_manual_$(date -u +%Y%m%d_%H%M%S)
cp runtime/shadow_summary.json runtime/shadow_summary.json.bak_manual_$(date -u +%Y%m%d_%H%M%S)
cp data/shadow_events.jsonl data/shadow_events.jsonl.bak_manual_$(date -u +%Y%m%d_%H%M%S)
systemctl start signal-shadow-tracker.service
```

Do not reset V4 files when resetting shadow.

### 19.27 Shadow Debug Checklist

If shadow did not open a plan:

1. Did plan exist?

```bash
jq . /srv/ai-server/trading/signal_layer/runtime/tradeable_plans.json
```

2. Was it moved to shadow-only?

```bash
jq . /srv/ai-server/trading/signal_layer/runtime/shadow_only_plans.json
```

3. Did shadow skip it?

```bash
tail -200 /srv/ai-server/trading/signal_layer/data/shadow_events.jsonl
```

Look for:

- `duplicate_active_symbol`
- `opening_guard_skip`
- `freshness_guard_skip`
- `tracker_plan_guard_skip`
- `opening_price_guard_skip`

4. Was collector stale?

```bash
systemctl status crypto-ws-collector.service
journalctl -u crypto-ws-collector.service -n 100
```

5. Did dashboard simply hide/filter it?

```bash
jq '.active_count,.closed_count,.by_status,.by_outcome' /srv/ai-server/trading/signal_layer/runtime/shadow_summary.json
```

### 19.28 Shadow To Research Dependency

Shadow feeds these research/reporting layers:

- `shadow_online_learning_report.py`
- `build_research_policy_effectiveness_report.py`
- `build_research_policy_promotion_queue.py`
- `build_shadow_vs_v4_comparison.py`
- `build_ml_shadow_dataset.py`
- `build_policy_counterfactual_impact_report.py`
- LLM evidence/context indirectly.

Main inputs:

```bash
runtime/shadow_positions.json
runtime/shadow_summary.json
data/shadow_events.jsonl
data/closed_positions_history.jsonl
```

Main outputs:

```bash
runtime/shadow_online_learning_report.json
reports/research_policy_effectiveness_report.json
reports/research_policy_promotion_queue.json
reports/ml_dataset_shadow_closed_trades.jsonl
reports/ml_dataset_shadow_closed_trades.csv
reports/policy_counterfactual_impact_report.json
```

Future plan:

- keep shadow as simulation room.
- keep V4 as real exchange room.
- compare both rooms with common source hashes, engine/timeframe/side, market anchor, flow and execution quality.
