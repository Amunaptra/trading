# Price-controlled TP engineering candidate — 2026-10-19 13:16 UTC

Status: implemented and tested in isolation; NOT connected to natural orders.
User approved implementation/testing. This is not the completed financial fix,
not exchange acceptance, and not evidence of higher profits.

## Changes

- `execution_layer_v4/src/successor_tp_price_control_v1.py`: frozen original
  LIMIT-GTC TP contract, hashed immutable policy, exact original
  clientAlgoId -> actualOrderId identity, authenticated conserved exit quantity,
  original price-bound fill check and explicit timeout states.
- Default KEEP_LIMIT: preserve TP and STOP_MARKET when the target cannot fill;
  report timeout, never silently close at an unbounded market price.
- Optional explicit CANCEL_AND_HOLD_STOP: request only exact TP child cancel
  after verified protective stop; cancellation ACK does not prove cancellation.
  Remain reconciling until exact terminal child and conserved quantities are read.
- Missing/stale/future reads, foreign identities, weaker/missing/undersized stop
  cannot authorize cancellation or replacement. A restart does not renew the
  original trigger deadline. Partial TP then stop must conserve original quantity.
- Pure helper has NO exchange IO, submit path, reservation-release authority,
  daemon, or ledger. Existing V4 gateway/dispatcher/ledger retain all ownership.
  Its contract must eventually be persisted in that existing reservation; this
  integration has NOT been installed. `actions` are recommendations, not sends.

## Verification

Local and actual TrueNAS manager-image suites: **33 passed, 0 failed, 0 skipped**.
Includes new protocol tests and installed gateway/dispatcher partial-exit,
frozen-transport, duplicate-protection and emergency-close race regressions.
Fixture races are not actual Binance partial-fill/stop-race acceptance.

Command in `ix-trading-v4-manager-1`, uid1000:

```text
python /tmp/tp_price_control_v1_20261019/test_tp_price_control_in_image_20261019.py
```

Tests deny network connections/DNS and write access below production root;
only isolated /tmp fixtures/evidence are written. Staged module/test hashes:

```text
successor_tp_price_control_v1.py
d84586dc48429907bab6c08cea1aec04fbad8987aeb9e672e22a19b7cb392cb4
test_successor_tp_price_control_v1.py
f2e4663dfde0482defe67154880d5b5740ad1e62130426d25945524c1b6b05d2
```

Test harness staging issues were repaired before the final pass: Docker copy
ownership and unittest parent-module registration. Neither affected production.

Nine production source/config hashes unchanged before/after testing. Consumer
ACTIVE_DEMO, orders enabled, status age583ms, original consumer epoch unchanged
(1792386988798). No restart, entry pause, financial config/source edit, Binance
request, order, cancellation, trade-history cleanup, or live policy activation.

## Remaining acceptance, not a new approval request

The existing controlled Demo probe requires flat account and no active
reservation. A fresh consumer snapshot showed FILLED BOMEUSDT reservation
95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00.
Do not force-close it or bypass the existing isolation requirement for this test.
Snapshot is NOT a new authenticated account-flatness proof.

Next: fresh authenticated flatness under the existing V4 maintenance lock, then
isolated owned Demo probe of the exact candidate; retain market stop throughout,
prove triggered limit/nonfill cleanup, restart/read-loss behavior and partial/race
acceptance. Do not infer partial fills from order ACK or unit fixtures. Historical
Oct6 real conditional-limit/nonfill proof is described in
`docs/arch/cpc_successor_v1/SUCCESSOR_TP_EXECUTION_20261006.md`; do not redo that
capability work as if it were missing or call it current candidate acceptance.

Natural integration/cutover must freeze mode/policy per reservation and preserve
current positions' original modes, accounting/canonical closure ownership and
stop protection. Price guarantee and guaranteed immediate full closure cannot
both be promised. No unapproved MARKET fallback or fitted timeout optimization.

Original sealed study 18–25Oct UTC/report26Oct unchanged. Any engineering cohort
and subsequent policy version must be separately identified, not silently merged
with the original baseline. Goal remains unfinished.
