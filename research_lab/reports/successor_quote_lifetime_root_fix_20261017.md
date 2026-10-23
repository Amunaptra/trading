# Quote lifetime survives binding and claim — live execution repair

## Finding in actual recorded owners

The frozen357 closures retain exact owner/binding/claim data. Indexed original
attempt lookup recovers357 quote traces:339 WebSocket exchange clocks and18
legacy REST clocks whose price age remains UNKNOWN. In ALL339 known cases,
quote_observed_at_ms + quote_age_at_prepare_ms equals the original binding's
prepared_at_ms exactly. Owner/trade identities and both stored clock differences
were independently rebuilt against the pinned snapshot.

23/339 already exceed the existing2000ms quote-age ceiling at recorded claim
start; maximum2896ms. All339 bindings appear less than2000ms old (maximum1239ms).
The old dispatcher checked the age of the NEW BINDING, not the original quote.
This discarded price lifetime after it had been validated upstream.

| Outcome among these23 | Count |
| --- | ---: |
| Stop | 13 |
| Profit lock | 7 |
| TP | 3 |

These include ten winners. This is not an outcome-selected rule, not evidence
that excluding23 would produce a profitable strategy, and not a forecast of
forward PnL. The actual POST invocation clock is not archived in this historical
packet; recorded claim-age violations do not establish each stop's cause.
The18 legacy REST cases are not silently counted as fresh or stale.

Example reproduced before patch: a quote aged1900ms is put into a new binding;
200ms later the old binding-age check sees200ms and permits it, although price
age is2100ms. The revised chain retains the original observation/expiry instead.

## Root repair and ownership

See docs/arch/cpc_successor_v1/QuoteLifetimeOwnershipContractV1.md.

- `successor_demo_binding_v2.py` retains immutable `quote_clock` evidence and
  its original valid-until boundary in the binding hash. Binding preparation
  remains a separate clock. Existing source expiry and all financial geometry
  remain unchanged.
- `successor_dispatch_v2.py` uses that original lifetime before claim and at
  the final local POST admission, after the last ledger-lock wait. It does not
  renew time by constructing a binding or committing a reservation.
- `successor_reservations_v2.py` distinguishes a live caller's known no-POST
  expiry from a genuinely ambiguous send. Known unsent expiry retains the
  candidate tombstone as EXPIRED_UNSENT and releases capacity; a fresh sibling
  can continue. No actual order or account position is fabricated.

After a durable first claim, only an ephemeral capability issued by that same
ledger instance can witness known-unsent expiry. It is not persisted. A reopened
process cannot infer "no POST" from an old timestamp, even with a copied token.
The capability is revoked immediately before gateway invocation; network
ambiguity/restart therefore retains conservative SUBMITTING/UNKNOWN recovery.
Normal-path database commit count and exchange-request count are not increased.

A final contention test also reproduced expiry while waiting for the last local
ledger lock. Time is now checked INSIDE that boundary, after waiting, rather than
before it. The existing maximum2000ms and original15sec signal deadline are
preserved; this is not a new cutoff or a source-quality/side rejection rule.

Existing positive fills, including old bindings without the new quote field,
still recover/protect. No existing closed record or financial ledger was reset.
New source signal decisions are still made by the same nativec9 source.

## Verification and rollout chronology

Intermediate revision backup:successor_quote_lifetime_20261017T105137Z.
The negative reopen test then showed the no-POST helper needed a live-instance
witness, not just claim timestamps. Witness revision backup:
successor_quote_lifetime_witness_20261017T105921Z. The final contention test moved
the final clock read after the last local lock. FINAL backup:

    /mnt/SlotEng/Project/trading/backups/successor_quote_lifetime_boundary_20261017T111644Z

Every runtime rollout checked preimage/stage hashes under the SAME manager-
container V4 write lock, signed Demo positions/openOrders/openAlgoOrders and
read-only reservation inventory. All were flat at the maintenance boundary.
Activation was NEVER changed; no order was forced. Only the exact singleton
consumer child was renewed. No Collector/App/container or other-project restart.

Final source SHA256:

- binding:1a62403a1305a457410c5877b43c74f1f6671a44f07357ff560a33a4a644f176
- reservations:25a4610a07f6bf6d018d9727b8309cc76c79c418a731a61d28dd9db9c465be15
- dispatch:fe2cb84bd79b4fcb53ebf3d50ee20b84a1994e3053c8f897893c990808efb960

Final NAS existing-successor suite with staged changes:351 tests PASS,0skips.
Installed-code targeted suite:83 tests PASS,0skips, including the six actual
subprocess-death side/phase scenarios. These use disposable SQLite and a
DISK-FAKE exchange, not the live consumer or real exchange crash injection.
Windows existing-successor suite:377invocations,371PASS/6optional skips.
The NAS and Windows test inventories are not identical; counts are not asserted
to represent the same list or377NAS passes. No test result is an economic seal.

One initial installed targeted command failed because the three process-death
tests existed locally but were not on NAS. That failed log is retained, not
counted as passing. The missing test module was published with hash
0f1a20b180ae40e5a18a84c92788ab3eeed5b8baf38654d3cd8c1ac32ee7ff4e,
without a service restart; the complete installed targeted suite was rerun.

Live verification at1792235963898:one exact consumerPID1099594, started
1792235805417, status age481ms, ACTIVE_DEMO/orders_enabled=true.16/16quote
connections,448/456fresh at that instant, no active reservations. Final clock
boundary and live-claim capability are present in installed code; all source
hashes match the tested stage. No natural post-final-repair owner was present
at that observation; natural submit/fill/protection acceptance remains to be
observed, not claimed from fake exchange tests or an empty account.

Unchanged throughout:sourcec9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224;
settingsa5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690;
activation450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a.
The prior REST-clock repair's gateway1f89/quotes71cc versions are retained.

## Evidence and reproducibility

Cold packet:data_lake/research/successor_claim_quote_age_20261017_v1.

- capture.json:4f170e0ba6a6364bb4b4c2750e7285b9f7569a9b0297d313a0666977a229b4e7
- frozen_closures_snapshot.json:d33b51ae7bf2976a26a5459883125b459f68d4ba803725e0b95d5b8ba02fd15f
- analysis_v1.json independently recomputes all original clock equations and
  retains UNKNOWNs; no counterfactual trade PnL.
- live_verification.json is the earlier witness-version observation;
  live_verification_v2.json is the FINAL boundary-version observation.
- installed_targeted_tests.log retains the missing-module failure;
  v2 records the earlier81-pass run; v3 records the final83-pass run.
- code/ retains capture/analysis/staging/deploy/verification tools;
  installed_code/ retains the final modified modules/tests.

Capture and analysis used357 indexed reads and the existing frozen snapshot,
not a global historical-file rescan. Three flat maintenance preflights used
3signed Demo GETs each (9total); no exchange writes or new market subscription.
All live status verification was read-only/no API. No MAINNET access.

Reproduction (new output path required):

    python3 <pack>/code/analyze_successor_claim_quote_age_20261017.py --capture <pack>/capture.json --snapshot <pack>/frozen_closures_snapshot.json --output /tmp/quote_age_reproduced.json
    python3 -m unittest execution_layer_v4.tests.test_successor_quote_lifetime execution_layer_v4.tests.test_successor_process_crash_v2

## Rollback and remaining risk

Use the same manager-container V4 lock and fresh flat exchange/owner boundary.
The final backup restores the immediate pre-boundary revision; the first
T105137Z backup retains the complete pre-lifetime source. Restore consumers
(dispatch/ledger) before the binding provider, using exact backup/current hashes,
then renew only the exact consumer and verify status/policy. Never restore the
live SQLite ledger or financial history. Preserve/archive newly added tests
rather than pretending old code passes new regression requirements. Rolling
back returns the corresponding known clock/protocol defect; it is emergency
operational recovery, not a demonstrated economic improvement.

The freshness guarantee is at final LOCAL admission, not remote server arrival
or guaranteed IOC fill price. Network/scheduling/exchange/market risk remains.
The raw age evidence includes winners and losers; it does not establish that
these13stops—or all183stops in the357delta—were caused by the clock defect.
The broader source/economic root-remedy goal remains OPEN. No source threshold,
direction veto, trade-size change or profitable replacement has been promoted.
