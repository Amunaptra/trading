# ADR-045 — Promotion metadata gap remains fail-closed

Date: 2026-08-13
Status: ACCEPTED; metadata acquisition required

## Evidence

The immutable Pilot dataset contains 990 files, 131,784 OHLCV rows, 97 common
days from 2026-02-11 through 2026-05-18, seven funding files per Pilot symbol,
and zero OHLCV quality failures.

A local source audit found 16 partition files containing BTC/ETH/SOL symbol
settings events. All begin after the dataset cutoff and contain operational
margin/leverage state, not historical listing, contract status, exchange
filters or fee revisions.

## Decision

Promotion remains `NOT_PROMOTION_ELIGIBLE`. Post-cutoff operational events may
not be backdated or used as point-in-time metadata. The following remain
unresolved:

- listing/delisting history;
- contract-status revisions;
- tick-size, lot-size and minimum-notional revisions;
- maker/taker fee-schedule revisions.

The next Phase-12 task is a separate, source-provenance-preserving metadata
acquisition plan. Operator-owned promotion thresholds remain unfrozen and are
not changed by this audit.

## Boundaries and rollback

The audit is read-only and does not modify collector, runtime decisions, V4,
exchange, strategy, risk or capital. Rollback removes only the audit module,
test and generated research snapshot.
