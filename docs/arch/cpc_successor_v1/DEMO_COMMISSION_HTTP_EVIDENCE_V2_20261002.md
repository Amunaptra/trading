# V2 Demo commission HTTP evidence — 2026-10-02

## Outcome and boundary

The old ETH Short and NEAR Long HTTP400 responses did not retain their exchange
error bodies. Their historical causes remain UNKNOWN; they must not be relabeled
as timestamp, signature, symbol or credential failures. Fresh explicit ETH/NEAR
read pairs both succeeded on 2026-10-02 at 12:27 UTC. This proves current transport
availability, not the cause of the old intermittent failures or strategy profit.

Before this change the enabled generation had 1872 evaluated closed bars,
10 structural windows queued, 7 current-market evaluations: 6 joined observations
(Long3/Short3), 1 cost rejection, 2 HTTP400 failures, 1 original-close expiry.
Repeated observations are not independent trades. The pilot is only 12 symbols.

## Minimal change and data ownership

Public depth/BBO + exact signed Demo commission GET -> bounded transport result
-> asynchronous market scheduler -> own cold audit and bounded hot status.
The same V4 credential owner and GET-only Demo endpoint allowlist are retained.
The Binance CLI is installed locally, but no new CLI credential profile was
created: reproducing the defective pilot transport requires its existing narrow
reader, not a different client's success or a credential migration.

HTTP error bodies are now bounded to 4096 bytes, then discarded. Only a bounded
negative integer exchange code, HTTP status, source label, elapsed milliseconds,
body parse state and numeric observed host weight can survive. Raw messages,
signed URLs, signatures, credentials and arbitrary headers are never persisted.
Malformed/oversized bodies have null exchange_code, not a guessed cause.
Both host failures survive pair aggregation (at most two). Scheduler status and
cold MARKET_JOB_RESULT carry market_read_failures, including failed-read weights.
Observed failed-read pressure uses the existing conservative ceiling/backoff;
it is not a new trading gate or a claim about Demo's true account rate limit.

No retry added; no extra background API requests, signal thresholds, TTL15s,
recvWindow5000ms, timeout4s, barriers, universe, V4 source/settings, Collector,
orders, risk allocation or resource bounds changed. runtime_authority and
execution_authority remain NONE, eligible_for_execution=false, exchange_writes=0.

## Verification

- 195 tests passed locally and in the existing capture container. Added five
  regressions cover numeric-code sanitation/bounds, dual-host propagation,
  failed host weight and audit/status exposure. Existing authority/TTL tests pass.
- Explicit manual ETH and NEAR read pairs: one Public depth + one Demo fee GET
  each; both READ_PAIR_VERIFIED, zero writes. These are NOT natural signals.
- ETH read duration4973ms; NEAR5044ms. This is whole-pair elapsed time, not proof
  of clock drift. Host NTPSynchronized=yes alone also does not diagnose HTTP400.
- Source backup and hash-guarded install before loading new modules. Only
  ix-trading-entry-v2-feed-1 restarted, with no queued/inflight jobs and outside
  the closed-bar admission window; no image pull or app configuration update.
- Preserve pre-restart generation separately; restarting resets hot counters,
  not cold history. Bootstrap never becomes a current accepted entry.

Backup: backups/entry_market_http_evidence_v2_20261002T122615Z/
Proof: research_lab/reports/cpc_successor_market_http_evidence_v2_live_20261002.json
Manual artifacts: research_lab/runtime/entry_v2_pilot/
cpc_successor_market_transport_probe_v2_{eth,near}_20261002T1227.json

## Rollback and remaining work

Stop ONLY the pilot via sudo midclt call app.stop trading-entry-v2. Restore the
four transport/scheduler/probe/test files from before.tar, retaining newer docs
and cold history; start ONLY trading-entry-v2. Do not roll back V4/Collector or
erase any generation. Check source hashes, health and actual12/12 closed receipts.

If another HTTP400 occurs, use the saved exchange_code for a minimal targeted
repair. Do not retry stale historical candidates, invent the lost old error, or
change recvWindow/signal gates without evidence. Larger-universe coverage,
barrier policy relevance and V4 admission remain separate pending phases.

Binance's primary error documentation distinguishes numeric exchange codes from
HTTP status: https://developers.binance.com/en/docs/products/derivatives-trading-portfolio-margin/error-code
That page is used only for the error payload convention, not Futures rate limits.
