# Hyperliquid Missing-Block Recovery Probe Plan V1

Date: 2026-08-27  
Status: `FROZEN_BEFORE_PROBE`  
Authority: `RESEARCH_ONLY_SOURCE_RECOVERY`  
Runtime authority: `NONE`

## Question

Can Hyperliquid's official explorer `blockDetails` plus `txDetails` responses
reconstruct the missing `node_fills_by_block` envelopes for heights
`676713999` and `676714000` without obtaining the official S3 object?

## Frozen probe

- Query block `676713999` once.
- Select one successful maker-only (`Alo`) order and one successful immediate
  or cancel (`Ioc`) order.
- Query `txDetails` for only those two hashes.
- Persist no transaction action body, user address or raw response.
- Persist only response key sets and boolean presence of `response`, `fills`
  and `events` fields.

Reconstruction requires an authoritative fill result containing the executed
account, coin, price, size, side, event time, order/trade identity and any
liquidation object. Submitted order actions alone are insufficient because
they do not prove execution, partial fill, counterparty or liquidation state.

If both representative transaction classes lack fill-result fields, the probe
must return `INSUFFICIENT_FOR_FILL_ENVELOPE_RECONSTRUCTION`. It cannot infer
fills from successful submission or synthesize empty envelopes.

The next source target, only if this probe fails, is the single official object
`s3://hl-mainnet-node-data/node_fills_by_block/hourly/20250727/11.lz4`.
Requester-pays acquisition requires separate operator approval because the
server currently has no AWS identity and the transfer can create a charge.

Signature: HYPERLIQUID_MISSING_BLOCK_RECOVERY_PROBE_PLAN_V1_FROZEN
