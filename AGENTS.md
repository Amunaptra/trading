# Project Operating Standard

## Start here: current deployment (2026-09-10)

Read `docs/ops/CURRENT_PROJECT_HANDOFF.md` and `OPERATIONS_RULES.md` before
operational work. Trading runs on TrueNAS `192.168.100.197`, SSH user
`Selcuk` (sudo), host root `/mnt/SlotEng/Project/trading`, Custom App `trading`.
Old `.142` Trading containers are stopped with restart disabled; retained for rollback.
Containers mount that root at `/srv/ai-server/trading`; this container path
does not identify the former `.61` server. `192.168.8.61` retains AI/Nomic work,
not trading deployment authority. Refresh runtime evidence before changes.
Update the handoff when deployment, data ownership or the next phase changes.

This workspace is a production-grade trading infrastructure project. Treat every change as part of a live, stateful system.

Use the project prompt pack in `system_prompts/` as the working standard for architecture, database design, coding, and trading analysis:

- `system_prompts/dbarchprompt.md`
- `system_prompts/planlama-tasarim.md`
- `system_prompts/coder-promt.md`
- `system_prompts/trader-prompt.md`

## Core Rules

- Observe the current system before changing it.
- Identify data flow, control flow, source of truth, hot path, cold path, and ownership.
- Prefer incremental migration over rewrite.
- Keep live trading stable while improving architecture.
- Separate event logs, snapshots, cache, reports, and data lake history.
- Do not let large historical JSONL files become live decision inputs.
- Every architecture change needs rollback, verification, observability, and failure-mode thinking.
- Avoid unnecessary gates, audits, and guards that make execution brittle; add only controls that directly improve safety, correctness, or evidence quality.
- For trading decisions, reason in expectancy, slippage, latency, drawdown, MFE/MAE, regime, liquidity, and risk-adjusted return.
- For code, prefer maintainable, typed where useful, idempotent, instrumented, config-driven implementation.

## Expected Work Pattern

1. Understand current architecture.
2. Map dependencies and data ownership.
3. Find the real bottleneck or root cause.
4. Propose the minimal safe change.
5. Preserve backward compatibility.
6. Implement with logs/metrics where useful.
7. Verify with concrete evidence.
8. Record changes in the project changelog.

## Current Architecture Direction

- Stabilize data partitioning before compacting live files.
- Add schema contracts to runtime files.
- Move UI toward bounded APIs/snapshots, not raw heavy file reads.
- Keep files as durable audit/data-lake storage.
- Introduce Redis Streams/event bus only as a later, proven side-channel before promoting it to live communication.
