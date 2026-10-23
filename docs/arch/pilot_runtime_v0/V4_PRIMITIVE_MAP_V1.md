# V4 Primitive Map V1

This map records the function-level boundary observed in the existing V4
implementation. It is an extraction plan, not permission to refactor or deploy
the live runtime.

## Reuse behind a new bridge

| Capability | Existing source | Boundary decision |
|---|---|---|
| Signed exchange transport | `execution_layer_v4/src/binance_client.py:BinanceClient` | Wrap behind `ExchangeGateway`; never expose credentials to alpha |
| Private read retry | `BinanceClient.signed_get` | Reuse behavior; surface retry evidence |
| Position truth | `BinanceClient.position_risk` | Reuse as reconciliation input |
| Open entry lookup | `BinanceClient.open_orders` | Extend bridge with exact client-ID lookup |
| Open protection lookup | `BinanceClient.open_algo_orders` | Reuse; normal/algo variants must be reconciled |
| Entry submit | `BinanceClient.submit_order` | Reuse only after new durable write-ahead boundary |
| Protection submit | `BinanceClient.submit_algo_order` | Reuse with proven Demo 403 fallback behavior |
| Protection cancel | `BinanceClient.cancel_algo_order` | Reuse for verified replace-then-cancel repair |
| Margin/leverage | `set_margin_type`, `set_leverage` | Reuse after final account/risk guard |
| Algo payload mapping | `protect_position_once.algo_request` | Extracted with parity test |
| Standard conditional mapping | `protect_position_once.standard_conditional_request` | Extracted with parity test |
| IOC ACK classification | `submit_entry_once.classify_ioc_submit_response` | Extract pure classification; remove legacy intent dependency |
| IOC exchange reconcile | `submit_entry_once.reconcile_ioc_submit_outcome` | Rebuild behind gateway protocol; no sleeps/policy in alpha |
| Stop coverage check | `protect_position_once.stop_qty_covers_position` | Reuse semantics in protection audit |
| Stop repair | `protect_position_once.submit_protection` repair branch | Preserve replace-before-cancel behavior; isolate from legacy plans |
| Lifecycle reconcile | `lifecycle_reconcile_once.py` | Reuse exchange-truth semantics via new journal identities |
| Profit-lock/trailing | `profit_lock_mirror_once.py` | Preserve mechanics; pin exit version per open position |

## Do not reuse as integration boundaries

- `submit_entry_once.build_intent`
- `submit_entry_once.main`
- legacy live-lane, LLM authority, Chronos, sentiment or shadow overlays
- post-ACK `order_intents.jsonl` as write-ahead storage
- report/UI files as execution truth

## Required parity suites before a real bridge

1. Algo-order and standard conditional payload equivalence.
2. Submit-error classification equivalence for known Binance codes.
3. IOC zero/partial/full-fill classification equivalence.
4. Position/open-order reconciliation fixtures.
5. Protection coverage and stop-quality fixtures.
6. Demo `/algoOrder` 403 fallback fixture.
7. New-stop verified before old-stop cancellation fixture.
8. Restart after submit, protection submit and protection replace crash windows.

## Known gaps blocking Demo deployment

- Existing entry intent persistence is post-side-effect.
- Existing gateway does not provide a single explicit lookup-by-client-ID
  method; callers scan open orders and may miss terminal orders.
- Protection can exist in algo or standard conditional endpoints; the bridge
  must query both.
- Partial-fill growth requires verified stop quantity repair. The local pilot
  skeleton currently detects `UNDER_PROTECTED` but intentionally does not yet
  replace a real exchange order.
- A single writer/service ownership boundary for the new adapter is not yet
  deployed.

