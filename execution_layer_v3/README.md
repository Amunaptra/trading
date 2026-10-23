# Execution Layer V3

Small execution consumer for the live signal layer.

V3 does not create trade ideas. It consumes:

`/srv/ai-server/trading/signal_layer/runtime/tradeable_plans.json`

Default mode is dry-run. A cycle reads tradeable plans, selects eligible plans,
validates exchange rules and precision, builds deterministic order intents, and
writes runtime state without submitting orders.

## Run

```bash
cd /srv/ai-server/trading/execution_layer_v3
python3 run_once.py
```

## Runtime outputs

- `runtime/state.json`: latest cycle, accepted/rejected plan states
- `runtime/health.json`: compact health summary
- `runtime/order_intents.jsonl`: append-only dry-run order intents
- `runtime/ledger.jsonl`: append-only execution decisions

## Safety

`config/settings.json` ships with `mode=dry_run` and `allow_order_submit=false`.
Do not enable write submission until dry-run cycles are stable and reviewed.

## Manual Demo Entry

`submit_entry_once.py` is intentionally narrow. It only submits one entry order
when all of these are true:

- `settings.mode` is `demo_submit`
- `settings.allow_order_submit` is `true`
- there are no open exchange positions or orders
- `runtime/ARM_ORDER_SUBMIT.json` matches symbol, plan hash, notional, and expiry

It records Binance ACK as ACK only. It does not place stop/TP and does not mark
the position filled.
