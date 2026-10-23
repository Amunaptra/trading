# A Mark transport diagnostic V2 — 2026-10-17

The V1 CLI process is TERMINAL, exit1, no bars; preserve its artifact. CLI
stderr reports request failure after three internal retries, not the underlying
HTTP status or resolver cause. This does not show a trading-service outage.

Explicit new transport-only diagnostic: one anonymous requests.Session GET in
the EXISTING NAS manager image, using its existing bounded DemoDNSAdapter.
Same exact hostname, TLS hostname verification, endpoint, symbol AUSDT, interval,
limit and frozen entry/exit minute bounds as V1. No alternate IP/domain, profile,
credential, timestamp expansion, new service/container or global resolver patch.
Session trust_env=False; no supplied authentication headers, no HTTP outer
retry, stop on429/418 or any failure. Record HTTP status and DNS adapter metrics;
transport exceptions remain UNKNOWN. This is one explicit follow-up after a
confirmed terminal process, not an invisible retry or a restarted live job.

V1's no-refetch rule remains true for V1. This different transport run is V2,
with separate output and provenance, justified only by the declared protection
ambiguity; no market parameter/policy or desired result is changed. All V1
single-case, candle-order and non-PnL limits continue to apply.
