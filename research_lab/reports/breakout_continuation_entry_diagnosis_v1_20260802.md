# Breakout Continuation Entry Diagnosis V1

Date: 2026-08-02
Authority: exploratory diagnosis only
Stamp: EXPLORATORY_NOT_EXECUTION_AUTHORITY

## Purpose

Determine whether the 745-trade negative continuation result is caused by a
specific entry subgroup that can be removed, or whether the mechanism itself
fails outside its early historical window.

## Contract

- Train: `[2026-05-04, 2026-06-01)`
- Validation: `[2026-06-01, 2026-07-01)`
- Audit: `[2026-07-01, 2026-07-25)`
- Frozen registry/settings/universe and exact replay event lineage were reused.
- 745/745 continuation events matched their original deterministic plan IDs.
- Feature bins were fixed from market structure and economics; no
  outcome-trained threshold search was performed.
- A mechanism requires validation and audit `n>=30`, gross expectancy above
  zero and net expectancy above zero in both windows.

## Overall Drift

Train, n=316:

- Gross expectancy: +0.1209 USDT
- Net expectancy: -0.2538 USDT
- Median MFE: 0.9782R
- Initial-stop rate: 51.6%

Validation, n=265:

- Gross expectancy: -0.3562 USDT
- Net expectancy: -0.7119 USDT
- Median MFE: 0.5756R
- Initial-stop rate: 61.1%

Audit, n=164:

- Gross expectancy: -0.2760 USDT
- Net expectancy: -0.6654 USDT
- Median MFE: 0.7360R
- Initial-stop rate: 59.1%

The mechanism changed from weak gross-positive/net-negative in train to
gross-negative in both later windows. The deterioration happens before fees:
entries increasingly fail to reach 1R and hit the initial stop.

## Pre-registered Mechanisms

All five checks failed validation/audit stability:

- Compact + high participation: validation gross/net `-0.3406/-0.7222`, audit
  `-0.2581/-0.6754` USDT.
- Strong + compact breakout: validation `-0.4132/-0.7817`, audit
  `-0.1386/-0.5282` USDT.
- Liquid + compact breakout: validation `-0.3112/-0.7198`, audit
  `-0.3753/-0.8096` USDT.
- Low-risk + strong breakout: validation `-0.2971/-0.7026`, audit
  `-0.0959/-0.5309` USDT.
- BTC-aligned: validation `-0.5722/-0.9489`, audit `-0.1199/-0.5143` USDT.

## Axis Findings

- Long and short are both gross-negative in validation and audit.
- Every breakout-body bucket is gross-negative in validation and audit.
- Every breakout-volume bucket with useful capacity is gross-negative in both
  later windows.
- Every liquidity bucket is net-negative; liquidity filtering does not repair
  expectancy.
- BTC alignment makes validation worse, not better.
- The only superficially positive audit bin is entry extension `>=1 ATR`:
  audit `n=10`, net `+0.0741`; validation `n=14`, net `-0.1681`. It fails both
  capacity and stability and represents late chase risk.
- Train-only positive bins reverse later. They are regime-specific history,
  not reusable entry edge.

## Root Cause And Decision

The dominant failure is **entry-direction persistence decay**, not a single
bad threshold, fee load, TP placement, stop width, side, session, volume or
liquidity subgroup. After the breakout is accepted, later-period price paths
do not continue far enough before revisiting the initial stop.

Verdict: `NO_STABLE_POSITIVE_ENTRY_MECHANISM_FOUND`.

Do not retune or filter continuation V1 into another moving target. Preserve
its observation stream, disable new execution authority, and move replacement
work to a distinct failed-acceptance/range-reversal contract. Existing open
positions remain owned and protected by V4 lifecycle state.

