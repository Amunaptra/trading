# Authorized BOME recovery and causal findings — 2026-10-19 16:03 UTC

Result: **NOT recovered**. Original stop is stuck TRIGGERING, cancellation and
reduceOnly close rejected by Demo. Do not claim flatness, cleanup, a closed trade,
successful deployment, or higher profitability. New-entry pause remains justified.

User authorized exact BOME authenticated queries/safe recovery and cause analysis.
No strategy gates/risk thresholds/TP policy/activation config/production financial
source changes, restart, claim reset, history deletion or non-reduceOnly close.

## Verified chain, not a guessed slippage diagnosis

Candidate95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00;
entry227296804 BUY162919 at.0006123; original stop1000000246666931,
clientv4stop_BOMEUSDT_e69a4d562059, trigger.0006068/MARK_PRICE/reduceOnly.
Source plan e69a4d562059c6d70d099a5558f6328b9f2d73b7e81439269a5beb47b7b2b1f1.

1. Original stop accepted NEW at12:15:09.324UTC (actual full response retained).
2. At15:02:09.073UTC its Algo changed to TRIGGERING. Exact subsequent authenticated
   queries agree on that timestamp/state, actualOrderId empty, actualPrice0.
   It is absent from openAlgoOrders but is NOT canceled or proved executed.
3. At15:02:19.463UTC V4 attempted to POST the same original stop again; Demo
   rejected-2021 Order would immediately trigger.
4. At15:02:21.217UTC the automatic emergency close sv2exit_227296804 was POSTed,
   reduceOnly SELL162919 MARKET, rejected400/-2022. Exact later order lookup-2013.
5. Existing PL manager's own subsequent reduceOnly MARKET and LIMIT closes also
   received-2022. Original position remained open.

Original emergency rejection is now recovered from the GENERIC write-event log.
Correction/precision to earlier evidence-gap wording: the response was missing
from the reservation/recovery result, NOT destroyed from every audit source.
A single bounded4MiB tail was read once from5,287,051byte event log, offset1,092,747,
SHAf46039685ce16b5dec8690ee5c5df26c6e4de3eeb0f6ffa27a53bc1024912fe9;
only5exact-identity events retained. No index/archive/full-history scan.

## Two reproduced software defects, separate from Demo's pending trigger

- ensure_protection uses open-list absence to POST STOP_MARKET without exact
  original Algo lookup. A TRIGGERING stop leaves that list, so recovery wrongly
  treats an existing nonterminal stop as missing. The LIMIT TP path already has
  an exact lookup; this original market-stop path does not.
- emergency_close discards its POST response in its return result. The existing
  reservation retains only emergency_exit_attempted=true and verifiedfalse.
  A definitive rejection and unknown/lost ACK are not distinguished by the
  recovery owner. Original generic log retains the reply, but the hot path must
  not need historical JSONL scans to reconstruct this distinction.

Diagnostic tests test_emergency_rejection_evidence_20261019.py:2PASS local and
actual manager image; network denied. Passing means both defects reproduced,
NOT fixed. GatewaySHA17ef11eb578f2ca767c09ac6a7f26c11e21f1e45612b3d95508e1148b5f1b671
and dispatcherSHAfe2cb84bd79b4fcb53ebf3d50ee20b84a1994e3053c8f897893c990808efb960 unchanged.

These defects explain duplicate stop placement and unresolved recovery handling;
they do NOT prove why Demo's original stop never produced a child or why its
matching engine rejects every close. Internal quantity-reservation/TP conflict is
a hypothesis, not a verified root cause. No book/slippage conclusion follows.

## Authorized recovery attempts and current truth

Exact reads at15:55:37/15:58:59UTC confirmed ONE_WAY mode, long162919,
normal openOrders empty, only original TPNEW. Original stop query TRIGGERING;
direct original stop client ID and original emergency ID both order-not-found.

Inside actual manager shared V4 write lock, after SQLite evidence backup:

- Exact DELETE stop1000000246666931 at15:58:18.401UTC rejected400/-2011 Unknown
  order sent. Six bounded exact re-reads did not reach terminal. No retry DELETE.
- Separate operator-authorized, durable claimed close op_bome_pending_227296804_1
  at16:00:10.421UTC: fresh unchanged ONE_WAY identity/quantity, SELL MARKET,
  reduceOnly=true. Rejected400/-2022; exact order lookup-2013. No second POST,
  no non-reduceOnly workaround, original emergency claim never reset.
- Both original parents were preserved by our operation; no accepted exchange
  cancellation/close occurred. No financial ledger was restored or rewritten.

Final authenticated reads16:03:13UTC: still long162919, Mark.00060297,
unrealized-1.52003427 (not realized loss), old stop still TRIGGERING, operator
close-2013, normal openOrders empty. TP now1000000246873679 NEW under the same
client ID (create16:02:50.175UTC), unlike original1000000246666938.
User explicitly CONFIRMED manual order/position intervention during inspection.
Attribute this later TP change separately; do NOT attribute the earlier15:02
trigger failure to that later manual intervention or to our recovery actions.

Evidence/backup paths (TrueNAS root /mnt/SlotEng/Project/trading):

- backups/bome_authorized_read_20261019T155537Z/reads.json
- backups/bome_authorized_read_20261019T155859Z/reads.json
- backups/bome_authorized_read_20261019T160313Z/reads.json
- backups/bome_operator_recovery_20261019_v1/recovery.json (cancel response,
  original owner/config and SQLite evidence backup; ledger rollback FORBIDDEN)
- backups/bome_operator_pending_close_20261019_v1/recovery.json (single close claim/reply)
- /tmp/bome_write_tail_20261019_v1.json (bounded log extraction)
- Local cold copies: data_lake/research/successor_bome_recovery_20261019_v1/.

Namespace guard prerequisite originally hit procfs sibling-readlink permission
denial BEFORE any API. Read-only inspector then explicitly forbade all writes.
For recovery, host-root independently mapped docker-top canonical hostPID2086185
to mountnamespace4026532620; tool compared its own namespace, canonical singleton
flock device/inode/PID and exact command, then acquired existing V4 lock. No
procfs/ptrace protections or production namespace helper were changed/disabled.
CLI exists locally; deployment credentials were not exported to a separate CLI
profile. Existing Demo-only transport was used without copying secrets or creating auth.

## Next action and limits

Existing API paths cannot currently prove/cancel this original pending stop or
accept the verified reduceOnly close. Operator must test the Demo UI's close
operation / escalate the stuck Algo to Binance Demo support. Do NOT reset the
entire wallet, remove reduceOnly, retry unknown writes, fabricate terminal state,
or re-enable entries as an implied part of this authorization.

Separate minimal code repair proposal: exact original STOP Algo->child status
reconciliation before repost; explicit pending-trigger incident, durable
request/response/definitive-vs-unknown classification in existing reservation;
unknown ACK remains non-retryable. Requires scoped implementation and rejection,
restart/partial/late-stop race acceptance before production deployment. None
installed in this recovery task. TP candidate still NOTlive. Original18–25OctUTC
sealed study/report26OctUTC intact; original/open/manual incidents retained.

Official endpoint contract checked: [Binance Futures trade API](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade).
