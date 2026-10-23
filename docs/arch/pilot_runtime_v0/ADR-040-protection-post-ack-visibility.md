# ADR-040 - Protection post-ACK visibility verification

Status: ACCEPTED, pending natural-fill live acceptance

Signature: `PILOT_PROTECTION_ACK_VISIBILITY_RACE_FIXED_PENDING_NATURAL_FILL`

## Evidence

ETHUSDT short `0.053` filled. Binance acknowledged STOP_MARKET clientAlgoId
`p0s_9UePd-83KSWHw1p2cnAa0q` as `NEW`, but the immediate single
`allAlgoOrders` read returned NOT_FOUND. The same order later appeared in
exchange history as CANCELED with trigger `1889.72`.

## Root cause

The Pilot bridge queried eventually-consistent algo history once. V4's proven
stop verification checks active `openAlgoOrders` with bounded retries.

## Decision

Protection lookup checks active algo orders first and history second. Post-ACK
verification performs three bounded attempts separated by 0.35 seconds. ACK
alone never proves PROTECTED_OPEN. If exchange truth is still not FOUND, the
existing emergency-close path remains mandatory.

## Verification and rollback

- Delayed-visibility fault test: two NOT_FOUND, third FOUND, PROTECTED_OPEN.
- Local/live Pilot tests: 123/123 PASS.
- Live service: SUCCESS; account flat, open orders zero.
- Final acceptance requires the next natural fill to produce
  PROTECTION_VERIFIED and PROTECTED_OPEN.
- Rollback artifact:
  `backup/pilot_protection_visibility_20260812_214058/rollback/rollback_pilot_protection_visibility_20260812.patch`.
