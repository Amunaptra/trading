# B3 Range Shock Reversion V0 — Development Result V1

Date: 2026-08-22  
Hypothesis: `HYP-RSR-0001-V0`  
Decision: **B3_RANGE_DEVELOPMENT_FAIL**

## Protocol integrity

- Frozen spec payload:
  `4da5f53e87c55c568896284b4e2a20dfa04ecb142c8884592392a888f0091c00`.
- Only sealed Development `[2025-02-01, 2025-12-26)` was read.
- Validation/Holdout read flags are both `false`.
- Primary is `RSR_CONTEXT_PRIMARY`; `RSR_RAW_DIAGNOSTIC` cannot issue a
  decision or replace it.
- Report payload SHA-256:
  `96655cdf3eeaf29062a54760468231dc99296630c189860c172c726ed7bfe70c`.
- Report file SHA-256:
  `0e97a8c4d3bdde1858a0d7c133d797bb7b186802f68f1a703655b6d0c5747ec5`.
- Payload recomputation passed; local and live simple-indicator suites passed
  `86/86`.

## Primary result

`B3-RANGE` generated 288 events and 288 completed campaigns. All ten symbols
had at least five campaigns, so the capacity gate passed.

| Cohort | N | Gross mean | BASE mean | STRESS mean | LEGACY26 |
|---|---:|---:|---:|---:|---:|
| ALL | 288 | +6.1455 bp | -11.6304 bp | -19.9776 bp | -19.8545 bp |
| LONG | 148 | +38.5191 bp | +20.5661 bp | +12.3044 bp | +12.5191 bp |
| SHORT | 140 | -28.0780 bp | -45.6667 bp | -54.1044 bp | -54.0780 bp |

The 10,000-resample, seven-calendar-day whole-portfolio BASE bootstrap 90%
interval was `[-50.0232, +23.8229] bp`; its lower bound failed. Maximum
positive-symbol contribution was `50.054%`, above the frozen `35%` gate.
Only ADA and BNB had positive aggregate BASE contribution.

Exit counts: 139 protective stops, 75 targets, 72 time exits and two explicit
forced-end closes. Canonical `shock.state` overlapped 195 of 288 primary
events; it remained telemetry and was not used as a veto.

## Diagnostic result

`B3-RAW` observed 1,243 events and completed 1,198 campaigns. It produced
`-19.5489 bp` gross, `-37.3415 bp` BASE and `-45.7242 bp` STRESS expectancy.
The ADX context condition improved the combined result materially, but the
primary still did not clear costs or uncertainty gates.

## Gate decision

Passed: minimum campaign count, six-symbol coverage and positive combined
gross expectancy.

Failed: BASE `>=+5 bp`, STRESS `>=0`, LEGACY26 `>=0`, bootstrap lower bound
`>0`, and symbol concentration `<=35%`.

The positive LONG decomposition does not authorize post-outcome SHORT removal.
Long-only would be a newly discovered hypothesis and cannot rescue or retune
this frozen B3 specification. Validation and Holdout remain closed.

## Registry closure

The canonical current status is `DEVELOPMENT_FAIL_RETIRED`. The sealed B3 JSON
continues to show its historical pre-outcome status by design and is not
rewritten after measurement. `spec_registry.json` records the append-only
transition from preregistration through measurement to retirement.

Any LONG-only descendant must carry a new hypothesis identity, disclose its
post-hoc B3 Development origin and use untouched data for its first
confirmatory decision. It cannot inherit a B3 pass because no B3 pass exists.

Machine report:
`research_lab/reports/simple_indicator_b3_development_v1_20260822.json`.
