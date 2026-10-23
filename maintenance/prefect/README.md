# Prefect Migration Skeleton

This directory is intentionally limited to bounded batch orchestration experiments.

Live trading runtime remains on `systemd`. Prefect is scoped only to cold or warm one-shot jobs after parity is proven.

## Wave policy

- `wave_0_hot_path_stabilization`
  - collector, signal layer, and V4 execution remain on `systemd`
  - this is not a Prefect migration wave
  - scope is state ownership, overlap control, stale-read handling, protection invariants, and hot-chain observability
- `wave_1_safe_cold_path`
  - `jsonl_partition_mirror`
  - `duckdb_parquet_smoke`
- `wave_2_warm_review`
  - `experimental_cycle`
  - `llm_lab_cycle`
  - `system_health_audit`

## Guardrails

- No hot trading path units move here.
- No path-triggered units move here.
- No long-running daemons move here.
- The first skeleton defaults to `dry_run`.
- Commands are wrappers around existing owned scripts; there is no parallel live scheduler cutover here.

## Verification

1. Build the manifest:
   - `python maintenance/prefect/flows/bounded_batch_control_plane.py --wave wave_1_safe_cold_path --write-manifest`
   - `python maintenance/prefect/flows/bounded_batch_control_plane.py --wave wave_2_warm_review --write-manifest`
   - `python maintenance/prefect/flows/bounded_batch_control_plane.py --wave wave_2_warm_review --write-manifest --respect-audit`
2. Inspect dry-run execution:
   - `python maintenance/prefect/flows/bounded_batch_control_plane.py --wave wave_1_safe_cold_path --dry-run`
   - `python maintenance/prefect/flows/bounded_batch_control_plane.py --wave wave_2_warm_review --dry-run`
   - `python maintenance/prefect/flows/bounded_batch_control_plane.py --wave wave_2_warm_review --dry-run --respect-audit`

`--respect-audit` is the safe default for Wave 2 promotion work: only parity-approved jobs remain in the manifest.

## Dedicated shadow deployment

For the first real warm-path promotion candidate, use the dedicated `system_health_audit` flow:

1. Build the deployment contract:
   - `python maintenance/prefect/build_system_health_audit_deployment.py`
2. Render the flow in dry-run:
   - `python maintenance/prefect/flows/system_health_audit_flow.py --dry-run`
3. Execute one bounded shadow run:
   - `python maintenance/prefect/flows/system_health_audit_flow.py --run`

This remains `systemd`-owned in production. The Prefect side is only a shadow/manual control plane until explicit cutover criteria are met.

## Wave 2 shadow wrappers

`experimental_cycle` and `llm_lab_cycle` use dedicated wrapper flows before any orchestrator dry-run:

- `python maintenance/prefect/flows/experimental_cycle_shadow_flow.py --dry-run`
- `python maintenance/prefect/flows/llm_lab_cycle_shadow_flow.py --dry-run`

The wrappers default to dry-run. A real `--run` uses a non-blocking `fcntl` lock under `maintenance/prefect/runtime/locks/` and exits without work if another owner is active. Live ownership remains with `systemd`.

For a controlled one-shot maintenance window, use:

- dry-run:
  - `python maintenance/prefect/run_wave2_shadow_maintenance.py --job experimental_cycle`
  - `python maintenance/prefect/run_wave2_shadow_maintenance.py --job llm_lab_cycle`
- execute:
  - `python maintenance/prefect/run_wave2_shadow_maintenance.py --job experimental_cycle --execute`
  - `python maintenance/prefect/run_wave2_shadow_maintenance.py --job llm_lab_cycle --execute`

The execute path stops the live timer, waits for the service to become inactive, runs the wrapper once, restarts the live timer, and writes `maintenance/prefect/runtime/wave2_shadow_maintenance_result.json`.

## Local shadow stack

If Prefect is installed into `maintenance/prefect/.venv`, the smallest deployment-grade stack is:

1. Build the stack contract:
   - `python maintenance/prefect/build_shadow_stack_contract.py`
2. Build the deployment contract:
   - `python maintenance/prefect/build_system_health_audit_deployment.py`
3. Start local API:
   - `PREFECT_API_URL=http://127.0.0.1:4200/api maintenance/prefect/.venv/bin/prefect server start --host 127.0.0.1 --port 4200 --no-services --no-ui --background`
4. Create the process work pool:
   - `PREFECT_API_URL=http://127.0.0.1:4200/api maintenance/prefect/.venv/bin/prefect work-pool create system-health-shadow-process --type process --overwrite`
5. Apply the deployment:
   - `PREFECT_API_URL=http://127.0.0.1:4200/api maintenance/prefect/.venv/bin/python maintenance/prefect/apply_system_health_audit_shadow_deployment.py`
6. Start a worker:
   - `PREFECT_API_URL=http://127.0.0.1:4200/api maintenance/prefect/.venv/bin/prefect worker start --pool system-health-shadow-process --type process --limit 1`
7. Trigger one manual shadow run:
   - `PREFECT_API_URL=http://127.0.0.1:4200/api maintenance/prefect/.venv/bin/prefect deployment run system-health-audit-shadow/manual-shadow --param dry_run=false --watch`

Only after manifest parity, runtime parity, and observability parity are proven should an actual Prefect deployment be considered.
