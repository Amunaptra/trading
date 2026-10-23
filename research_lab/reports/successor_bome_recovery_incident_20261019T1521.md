# BOME open-unprotected recovery incident — 2026-10-19 15:22 UTC

IMPORTANT: new entries automatically PAUSED by existing safety logic. No operator
pause, code/config/order change or new Binance request by this audit.

## Verified current evidence

Bounded delta capture15:22:08.073UTC, SHA
462136e286a96703ea5e31618eba626a30d7eaae378c041dfac8b3dd9b9a7550,
previous14:15capture6ae667f677d1a29509ba4e02ec4f56f3947673bdb10f79c6e307973121406446.
Zero new CLOSED or stop results;82closed retained by reference,1FILLED,
8expired,1zero-fill,1account-resetUNKNOWN. Canonical958/958paritytrue.

ConsumerPID1375297/epoch1792386988798 unchanged, status241msfresh,
ENTRY_PAUSED_RECOVERY_REQUIRED/ordersfalse. Active BOME owner
95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00,
recovery stage RESOLVE_CLAIMED_EMERGENCY_EXIT/reason emergency_exit_already_claimed.

Original long entry227296804 BUY162919 at.0006123,12:15:08.007UTC,
99.7553037USDT, isolated20x. Frozen sourceplan
e69a4d562059c6d70d099a5558f6328b9f2d73b7e81439269a5beb47b7b2b1f1,
stop.0006068/target.0006236000000000001. Original recorded stop1000000246666931
and TP1000000246666938 were NEW/verified after entry. Original quote deadline
12:15:09.243UTC, entry764msold/1236msbeforedeadline. Not an unprotected initial
entry claim: original protection was recorded, but current protection is missing.

Fresh existing exchange snapshots15:23:09–15:23:11UTC have read_complete=true,
position/open-order/open-algo reads200/ok. BOME still162919 units, Mark.00060490,
unrealized-1.20560060; **no open stop, only original TP1000000246666938**.
Lifecycle OPEN_UNPROTECTED/missing_stop_order agrees. Its current_stop.0006068
is the remembered planned level, NOT proof that a live stop exists.

Existing profit-lock manager's cached15:22:53UTC attempt found live position,
Mark.00060499 below original stop. Its reduceOnly MARKET and fallback LIMIT
both received400/-2022 ReduceOnly Order is rejected; post-submit read still open.
These were existing daemon actions, NOT new requests made by this audit.
Owner retains protection_not_exchange_verified STOP_MARKET/-2021, then a consumed
emergency_exit_attempted claim. That -2021 is a later protection-verification
incident, not proof original accepted stop was invalid.

Exact original stop's later Algo/child terminal state, actual emergency POST
response and reason for current ReduceOnly rejection remain UNKNOWN. Do NOT
assume manual cancellation, TP reservation conflict, no-fill, or exchange fault.
No realized close or strategy loss may be manufactured from this open incident.

## Reproduced SOFTWARE evidence defect (not a complete cause diagnosis)

Installed gatewaySHA17ef11eb578f2ca767c09ac6a7f26c11e21f1e45612b3d95508e1148b5f1b671.
emergency_close ignores submit_order's response. Exact NOT_FOUND after a
definitive rejected POST returns only verified=false, same as unknown transport;
ledger retains only emergency_exit_attempted=true. Dispatcher cannot recover
the original response from that payload. Its consumed claim prevents another
POST, correctly avoiding duplicates for genuine unknown ACKs, but lacks retained
evidence to distinguish definitive rejection from that unknown condition.

Diagnostic test test_emergency_rejection_evidence_20261019.py reproduced this
for BUY and SELL, with injected-2022 response and NOT_FOUND lookups: exactlyone
POST, both recovery results verifiedfalse, no rejection details in result.
ONE diagnostic test PASS on actual manager image/networkdenied. Passing here
means defect reproduced, NOT fixed. Production gateway bytes unchanged.
Actual BOME emergency POST's precise reply is not inferred from this fixture;
the cached profit-lock rejection is separate direct evidence.

## Scoped proposed remediation — NOT performed; requires explicit authority

1. Fresh authenticated exact BOME position/account mode/open orders; exact original
   stopAlgo1000000246666931 -> actual child and deterministic sv2exit_227296804
   lookup. Establish terminal rejection/pending/fill identity, quantity and any
   competing owned close order before deciding cancellation or closing action.
2. Use existing V4 owner/shared lock and verified reduceOnly recovery, no reduceOnly
   removal, no blind retry, no resetting consumed claims or ledger history. Do not
   re-enable entries until flat+cleanup or fresh verified SL/TP acceptance.
3. Separately persist emergency request/claim clocks, exact transport response,
   definitive-vs-unknown classification and reconciliation proof in existing
   reservation. Keep unknown ACK no-resubmit behavior and incident attribution.
   Add rejection/timeout/restart/stop-race fixtures before scoped deployment.
4. TP price-control candidate remains NOTlive; do not combine cutover with this
   safety incident or silently rewrite the original18–25Octsealedstudy.

Cold supplemental cached snapshot evidence:
/tmp/successor_post_clock_epoch_20261017/bome_recovery_20261019T1521_v1.json,
SHA8d05d43ae13c082c173398c60e9dd7a4f4ce3aac08323341e498c44162e229fc.
Local copies and zero-close review in data_lake/research/successor_risk_exit_math_20261019_v1/.
Sequential cached reads are not a new atomic authenticated exchange snapshot.

Recorder fifth known SQLitebusy gap recovered/queue0/noactivegap; no causal link
to disappearing stop or rejected exits proved. No old archive/index/source scan.
Goal unfinished; reporting26OctUTC/fullsealedperiod and openUNKNOWN constraints kept.
