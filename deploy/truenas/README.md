# TrueNAS trading runtime

This deployment keeps the project dataset at `/mnt/SENG/trading` and mounts it
inside every container at the historical `/srv/ai-server/trading` path.  Nomic,
project-memory, Forge and the LLM room remain on `192.168.8.61`.

Cutover order:

1. Validate the image and Compose model without starting exchange writers.
2. Prove the demo exchange has no open positions or orders.
3. Stop only the `.61` trading writers and timers.
4. Apply and verify the final delta.
5. Start Collector first and prove `/health` plus fresh quotes/bars.
6. Start V4 UI and maintenance loops, then prove exchange/runtime parity.
7. Keep `.61` trading writers disabled to preserve single-writer ownership.

`runtime-health-telegram` checks Collector, V4 lifecycle/exchange reads and the
basis-capture status every 30 seconds. It sends an alert only after three
consecutive failures, reminds once per hour while degraded, and sends a recovery
message when health returns. It reuses `grid_lab/config/telegram.json`; secrets
are not duplicated into Compose.

Rollback stops the TrueNAS Compose project, restores the pre-delta ZFS snapshot,
and restarts the previously captured `.61` unit set.
