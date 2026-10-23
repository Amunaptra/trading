# ADR-002 — Separate measurement admission from sealed trade eligibility

Date: 2026-10-01. Status: implementation authorized by operator request for a
solution; MEASUREMENT ONLY. No new strategy, gate relaxation or V4 promotion.

## Problem and change

The structure sweep discarded every rejected row, then the capture worker
measured only rows passing every unvalidated gate. A zero shortlist therefore
prevented the very forward comparison needed to falsify these gates.

Keep original eligibility and first-failure counters unchanged. Compute all
measurable failure reasons and per-side confidence/extension/room correlation
on complete, aligned, finite structure rows (not pooled opposite-side rows).
These correlations are diagnostics, not proof of causality or profitability.

Within the EXISTING maximum 12-row measurement budget, strict eligible rows
retain priority. Spare capacity samples rejected controls, stratified by first
failure and side. Within each stratum, SHA256 of decision/symbol/side supplies
deterministic rotating order; no score, outcome, parameter search or optimized
subset is used. Incomplete, opposite-direction, invalid and sub-liquidity rows
are not controls. An empty shortlist is not renamed into eligible candidates.

`measurement_watchlist` feeds the existing closed-5m / book / actual Demo-fee /
MARK_PRICE measurement path. Every frozen snapshot retains `measurement_cohort`
and original `selection_rejection_reasons` in its immutable identity. Controls
are `REJECTED_CONTROL`, never signals, and cannot be pooled with
`STRICT_ELIGIBLE` evidence in promotion reports. No order submission API added.
The original decision evaluator and thresholds remain unchanged.

Every sweep persists ALL measured rows plus frozen thresholds, decision and
receipt clocks as atomic gzip partitions under
`data_lake/cpc_successor/selection_audit/YYYY-MM-DD/`. The bounded UI snapshot
retains only diagnostics, a maximum 12-row watchlist and the audit SHA/path.
Neither selector nor UI reads cold audit history. No extra universe/Binance scan.
Controls use the existing bounded capture requests; zero prior admissions does
not mean this change makes zero measurement requests.

## Scope and verification

No Collector, V4 protections, trading app configuration, original falsifiability
card or execution authority edits. Only isolated `trading-successor` app gets
the exact audit-directory writable mount; project root remains read-only.
UI explicitly separates infrastructure health, selection state, controls and
strict candidates. Existing V4 closures/archived CPC records are untouched.

Tests cover unchanged strict selection, all-gate visibility, the USUSDT-style
confidence/extension conflict, deterministic controls, shared budget, invalid
exclusions, explicit capture opt-in, immutable cohort identity and cold archives.
Live completion requires a natural sweep, archive hash, actual capture and
unchanged protected container start times. Hypothetical outcomes are not trades.

## Rollback

Backup `backups/successor_selection_controls_20261001T165639Z/source.tar`
and `app-config.json`. Restore only listed source files and original isolated
successor app config using TrueNAS `app.update`; SIGHUP only the UI workers.
Retain audit partitions, snapshots and outcomes. Never reset any ledger, enable
V7, restart main trading/Collector or silently pool controls into baseline.

## Separate follow-up authorization (prototype only)

The operator subsequently approved preparation/testing of the regime-context,
closed-5m V2 entry contract. See `ENTRY_WINDOW_V2_CONTRACT.md` and its separate
V2 card. That prototype remains inert; it is not a V1 runtime modification or
V4 execution seal. USUSDT first-pattern replay is earlier but still room-blocked.

## Remaining live architectural decision (NOT implemented)

This fixes measurement starvation, not early-entry eligibility. To remove the
late-confirmation/early-extension conflict, a separately revised, explicitly
sealed entry contract must specify how a transition regime is admitted, how
closed-5m evidence confirms a breakout/retest, and which structural stop/target
geometry is valid. The existing 1h/4h gate cannot honestly be called fixed by
sampling its rejected rows. No threshold relaxation or promotion is authorized
by this ADR; FalsifiabilityCardV1 and ADR-001 remain binding.
