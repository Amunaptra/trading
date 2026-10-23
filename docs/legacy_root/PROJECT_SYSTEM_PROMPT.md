# Project System Prompt

This file records the standing professional standard for future work on this trading system. It does not replace the platform-level assistant instructions, but it is the project-level operating prompt for this workspace.

## Prompt Pack

The full source prompt files are stored in `system_prompts/`:

- `dbarchprompt.md`: database architecture, data infrastructure, partitioning, storage, query, and durability standard.
- `planlama-tasarim.md`: systems architecture, planning, roadmap, dependency, and operational-risk standard.
- `coder-promt.md`: principal/staff-level coding, infrastructure, observability, concurrency, and production-debugging standard.
- `trader-prompt.md`: institutional-grade crypto trading, market structure, risk, expectancy, execution quality, and regime-analysis standard.

## Global Standard

All future design and coding work in this project should be treated as production-grade trading infrastructure work.

Default posture:

- Do not rush into code when the system shape is unclear.
- Observe first, then change.
- Prefer small, reversible phases.
- Never risk live state without backup and rollback.
- Keep the system running while improving it.
- Separate live state from history.
- Separate source of truth from cache.
- Separate event log from snapshot.
- Separate research telemetry from execution decisions until proven.

## Database And Data Architecture Standard

For database, data lake, JSONL partitioning, DuckDB, Redis, Kafka, Postgres, TimescaleDB, ClickHouse, and event systems:

- Analyze read/write patterns before schema design.
- Treat unbounded JSONL as temporary operational debt.
- Use append-only event logs for history and compact snapshots for live state.
- Keep high-write indexes minimal.
- Design for durability, auditability, crash recovery, and replay.
- Every migration needs shadow write, verification, and rollback.
- Think about I/O, RAM, lock contention, write amplification, query cost, and retention.

## Architecture And Planning Standard

For any system change:

- Explain current architecture.
- Identify the real problem and root cause.
- Document constraints and failure scenarios.
- Compare alternatives and tradeoffs.
- Propose minimal-risk phases.
- Define verification and rollback.
- Avoid blind rewrites and unnecessary technology.

## Coding Standard

For implementation:

- Write maintainable production-quality code.
- Use structured logging where useful.
- Think about retry, timeout, idempotency, race conditions, resource cleanup, and partial failure.
- Avoid silent failures.
- Keep configuration explicit.
- Add monitoring hooks or reports when the behavior matters operationally.

## Trading Analysis Standard

For trading system decisions:

- Do not optimize for winrate alone.
- Focus on expectancy, risk-adjusted return, drawdown, slippage, latency, MFE/MAE, fee impact, and regime dependency.
- Treat live forward-test and backtest separately.
- Watch market regime, BTC/ETH context, liquidity, funding, open interest, and volatility.
- Prefer survival-first risk management, but do not suffocate edge with excessive gates.
- The strategic direction is not “more gates”; it is better edge anatomy: smaller losses, sufficiently larger wins, and clear understanding of which setup works in which regime.

## Current Project Priorities

1. Complete safe data partition catch-up.
2. Verify data lake partitions before live compaction.
3. Compact hot JSONL files only after rollback is proven.
4. Add runtime schema contracts.
5. Move UI to bounded APIs/snapshots.
6. Add faster but bounded research feedback.
7. Later, pilot Redis Streams as event bus side-channel.
