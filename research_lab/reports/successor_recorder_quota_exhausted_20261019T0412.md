# 2026-10-19 04:12 UTC: recorder quota exhausted; trading remains active

## Fresh read-only evidence

TrueNAS192.168.100.197, manager actual successor_demo_consumer_v2 PID1326408,
epoch1792359975687. Consumer ACTIVE_DEMO/orders_enabled=true, state age669ms.
Canonical JSONL/DuckDB parity949/949, all payload/count/outcome/net checks true.
73CLOSED/2FILLED/8EXPIRED_UNSENT/1TERMINAL_ZERO_FILL/1ACCOUNT_RESET_UNRESOLVED.
Prior71closed retained by reference; no old archive/index/source replay.

Two genuinely new canonical closes, both natural protected long profit-lock:
USELESSUSDT net+2.02946400, FARTCOINUSDT net+2.07645530. Combined gross4.30713000,
fees.20121070, net+4.10591930 excluding funding. Exact owned exit quantities,
original brackets and fees checked by the existing cold analyzer. No new stop.
Wins, open owners, reset-UNKNOWN and previous ARC incident remain preserved.
These two wins are not evidence of a policy cure or overall economic success.

## Actionable change: evidence recording no longer progresses

At04:12:19UTC recorder error is ValueError:evidence_quota_exhausted_no_deletion.
last_write_ms1792381854828 = 2026-10-19T03:50:54.828Z (last successful worker
write, not a proof of the exact first rejected record/fully durable final tick).
writer_alive=true, watched_symbols0, queue_depth43, quota_dropped636,
writer_errors642, written3,430,733. Counts are captured at this observation only.
The former4 unexplained errors are not retroactively explained by this quota.

Metadata-only observation:131journal files,2,147,483,375bytes, cap2,147,483,648,
273bytes remaining; free filesystem9,125,630,967,808bytes. Root cause of this
current recording failure is the configured2GiB aggregate evidence cap, NOT
physical disk exhaustion, Binance availability or an inference from the UI.

Installed/pinned writer checks total_size+record_bytes before write and raises
this exact quota error. Catch clears ONLY evidence watches, retains trading
quote feed, publishes failure and retries after2seconds. Thus repeated quota
attempts inflate writer_errors; they are not642 distinct exchange failures.
No new recorder network calls exist; existing consumer remains demonstrably
ACTIVE_DEMO. This proves state/process continuity, not all future order outcomes.

Price-path coverage after the last successful write is UNKNOWN/MISSING, not
zero volatility, zero MFE or a negative alternative-exit result. Canonical cash
closure recording still advances and is a separate source of truth. Never infer
complete tick coverage even before this failure. Do not silently discard this
gap or backfill it with Public Last/approximate Mark as if it were Demo ticks.

## Proposed correction, NOT authorized or installed

Evidence-only capacity/retention repair is needed: preserve existing raw files
and their hashes; size an adequate bounded recording allowance against observed
ingestion and the sealed reporting window, then explicitly record any new writer
epoch/gap. If compression/archive is chosen, verify restore/hash equality before
moving authoritative evidence and account for active-writer/aggregate-size races.
No silent deletion, restart, auto-pruning, new network subscription or financial
gate is permitted. Current code hard-caps total_bytes at2GiB in its constructor,
so changing the JSON value alone cannot fix it; that would be rejected. A narrow
recorder code/config change needs explicit human authority and its own backup,
offline quota/recovery tests and observed protected rollout. Earlier proposed
last-error/recovery-history metadata fix is also still unapproved.

No production patch applied; no quota increase, order/config/runtime change,
entry pause, restart or Binance request. Existing quota-preservation regression
reproduces refusal without deleting a sentinel in a local temporary fixture.
Full existing recorder suite locally:12passed/1skipped (Linux-only worker test
not executed on Windows); these tests are not a deployed repair/economic proof.

## Next delta, immutable receipts

data_lake/research/successor_risk_exit_math_20261019_v1/
heartbeat_20261019T0412_v1.json SHA256
1b397740e6f9c3054c7fdc66baf60fcfab02f14c6f9225bc1f2da63c806e3a8d.
NAS /tmp/successor_post_clock_epoch_20261017/samefilename.
Parent heartbeat_20261019T0312_v1 SHA
bbc119ddb2c2dd9b5eef5e9cfcc1107902f4a810d673e26900513f56a8986657.
Analysis heartbeat_20261019T0412_analysis_v1.json includes both wins and exact
finalization/cash identities. No source-price archive read was needed this turn.
Original seal18-25OctUTC/report26OctUTC unchanged. Main goal remains unfinished.
