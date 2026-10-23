# V4 Binance Gateway

Purpose:
- Centralize all Binance Futures API access for execution_layer_v4.
- Separate read, symbol-settings, entry-submit, protection, lifecycle, and cleanup responsibilities.
- Prevent unsafe submit when exchange settings do not match V4 target settings.

Phase 1 scope:
- Read-only gateway skeleton.
- No exchange write.
- No order submit.
- No leverage/margin change.
- No V4 core-state write.

Hard rules:
- Entry submit must never happen unless symbol settings are verified READY.
- UI target leverage/margin must match Binance actual leverage/margin before entry.
- Demo degraded/unverified submit bypass is not allowed.
- Fastline may reduce latency but must not bypass safety gates.
