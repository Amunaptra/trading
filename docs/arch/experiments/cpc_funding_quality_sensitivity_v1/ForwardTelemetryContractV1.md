# CPC Funding NO_VARIATION Forward Telemetry Contract V1

## Purpose and authority

This projector measures how often `funding_z30` is unavailable because the
valid funding window has no variation. It is observational only:

- `runtime_authority=NONE`
- `execution_authority=NONE`
- `eligible_for_execution=false`

It must not create candidates, decisions, intents, reservations, orders, or
eligibility overrides. Phase 1 has no UI or execution consumer.

## Source and classification

The only input is the atomically published
`research_lab/runtime/cpc_feature_snapshot.json` with schema
`CPCFeatureSnapshotV1`. The source is read once per invocation and its SHA-256
is retained in the observation.

- finite numeric `funding_z30`: `DEFINED`
- null value, valid funding provenance, dependency count 21..31, age <= 9h:
  `NO_VARIATION_PROVEN`
- funding age > 9h: `STALE`
- every other null or incomplete provenance case: `UNRESOLVED_NULL`

`NO_VARIATION_PROVEN` is not converted to a trading pass in this phase.

## Later Demo decision (2026-09-24)

This V1 telemetry phase completed and remains a non-authoritative research
record. It was not wired into execution. A later operator-authorized Demo-only
decision is recorded in
`docs/arch/pilot_runtime_v0/ADR-057-funding-no-variation-demo-normalization.md`.
The live producer independently derives explicit funding quality from raw
settlements; no runtime component consumes this telemetry output. Legacy rows
without the explicit producer state retain the classification rules above.

## Outputs and bounds

The process may write only:

- `research_lab/runtime/cpc_funding_no_variation_telemetry.json`
- `research_lab/runtime/cpc_funding_telemetry_status.json`
- `data_lake/research/cpc_funding_no_variation_forward/ledger.json`

Writes use temporary file, `fsync`, and atomic replace. The universe is capped
at 1024 symbols. The ledger keeps at most 744 sealed hourly observations plus
the current hour. Reprocessing the same snapshot is idempotent. The latest
projection is always repaired before ledger deduplication is accepted, so an
interrupted multi-file write recovers on the next invocation.

## Isolation and failure behavior

The projector is a separate one-shot process and is not imported by the CPC
snapshot service, decision engines, V4, or Collector. Its default state is
disabled unless `--enabled` is passed. A projector failure changes only its own
status to `DEGRADED`; core CPC health and artifacts remain authoritative and
unchanged.

TrueNAS runs it every five minutes through cron job id `3` by executing a new
process inside the existing `ix-trading-cpc-snapshot-1` container. No container
restart or Custom App recreation is required.

## Verification and rollback

Before activation, the isolated live-snapshot canary must pass unit tests and
show byte-identical hashes for the CPC feature, decision, candidate-pool and
monitoring artifacts. After activation, verify telemetry health, absence of
execution consumers, and unchanged CPC/V4/Collector container identities.

Rollback is limited to disabling/deleting TrueNAS cron job id `3`, archiving or
removing the three telemetry outputs, and removing the two projector modules.
No CPC, V4, or Collector restart is required.
