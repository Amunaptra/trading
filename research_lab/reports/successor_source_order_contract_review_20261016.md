# Actual63 source-to-order contract audit — 2026-10-16

## Result

All 63 original decision events were recovered and checksum verified, including
28 stops, 23 profit-lock exits and 12 targets. The independently recomputed
closed-price kernel and recorded source-to-order contract have **zero detected
deviations** in this frozen population. This is not proof of a good trading
decision or positive expectancy, and not proof that every possible software
fault has been excluded.

This completes a different question from the preceding fee-accounting review:
did an order stop out because execution used a different plan, or because the
declared price-entry rule itself produced a losing trade? In these 28 stops,
the inspected evidence supports the latter description; it does not identify
the full economic cause of the source's outcomes.

## Population and authority

- Production authority: TrueNAS192.168.100.197:/mnt/SlotEng/Project/trading.
- Same frozen snapshot as successor_admission_cost_review_20261016.md:
  2026-10-15T21:36:12.345080Z, 519 clean closures; delta versus456 is all63.
- 53 distinct source clocks, 2026-10-14T17:24:59.999Z through
  2026-10-15T21:04:59.999Z. This is not a full birth cohort or independent sample.
- Snapshot SHA256 c29ba1f106b8363659fc5152b821c512a0ada6449c7577ffa3de42525354b557.
- Cash review SHA256 16e5ee63970dd4d7ca627cd6a4a04ec95b2167061a66c03a57ce64db81bd61ff.
- Complete original-source JSON SHA256
  c23e01fb8760366ef0d655c2b99fd24271c80c75eeb95d1b6a91e13d656781db.
- Original policy SHA256 5567657975b32079730088fe1fa197fbf97dc74dbddfcf65c546d59c75a8362c.
- Auditor SHA256 68304e03d36342ffe7445f9012180616776d91c9b4c39e0e6b7866f4ff21f6e0.

## Exact checks performed

The auditor first uses existing original-archive verification (hashes, original
24 receipts, OHLC projection identity and pre-entry visibility). It independently
recomputes the frozen12-bar high/low, first closed cross, invalidating close,
current reclaim predicate, three-bar stop and fixed2R target using the declared
policy. It checks exact equality with stored native fields, rather than fitting
a better entry using later prices.

For each source it then rejoins the same candidate's canonical cash and owner,
checks signal/plan/binding identities through the existing cash verifier, fixed
initial stop and TP in V4's source plan, original submission window and entry
direction/mode. Original protective children and exact filled quantities remain
checked by the existing cash verifier. Public reference and Demo fill prices are
not required to be identical: their displacement is already separately measured.

This is NOT a reconstruction of the complete original1h/4h context inventory,
nor a tick-level exchange Mark/trigger/fill proof. Selected stored barrier or
regime fields are not independently promoted into full context validity.

## Original routes, not a proposed route filter

| Route | Stops | Profit lock | TP | Total |
|---|---:|---:|---:|---:|
| Direct closed5m breakout | 26 | 20 | 6 | 52 |
| Closed5m retest/reclaim | 2 | 3 | 6 | 11 |

The 26 direct-breakout stops complied with the price contract. This contract
recognizes a closed cross, not a demonstrated probability of continuation.
Calling implementation conformity a successful continuation forecast is the
conceptual error to avoid. Do not convert the small, post-hoc11-row retest group
into a new retest-only gate or a claim that this route is economically qualified.

## One test-harness false alarm corrected, not a live bug

Initial local audit v1 assumed every entry must have terminal status FILLED.
APR long actually filled9 of2044 IOC units (0.4390200 USDT) and the remainder
expired. The exact9-unit position had matched original protection and exits;
it closed via profit lock with recorded net+0.00486833. EXPIRED with positive
partial IOC quantity is a real partial fill, not a nonexistent/unprotected trade.

Final v2 accepts only FILLED with complete quantity, or terminal EXPIRED IOC
with strictly positive smaller quantity. Zero-fill expiry, non-IOC expiry and
inconsistent FILLED quantities remain rejected. Preserve the preliminary local
v1 as superseded evidence; do not claim a production defect was repaired.

## Retrieval and verification

The original all-span locator exceeded its2GiB read budget before scanning.
Positive time-interpolated bounded ranges recovered44 exact records from
475,348,764 body bytes. A second pass revalidated those44 pointers and read only
unresolved clock segments (805,242,788 bytes), finding the remaining19. Complete
63-source output retains exact pointers and a hash link to the partial parent.
Interpolation is never an absence or timestamp-monotonicity proof. No archive
was introduced into a live decision/UI path; no exchange request was made.

13 tests passed locally and on NAS with zero skips; final local/NAS parsed
results match completely. Tests cover original16 all-outcome price contracts,
rehashed wrong-target detection, partial-IOC semantics and prior source locator
checks. These are correctness tests, not evidence of profitability. An initial
NAS test invocation lacked the cold module path; it failed imports before any
audit. Correct stage module overlay was supplied; no live module was installed.

## Changes, rollback and remaining requirement

Cold only: extend existing source locator with frozen63 selection and resumable
positive-pointer retrieval; add a pure contract auditor and tests; update the
old stage test-runner's expected test count. Report and immutable evidence pack
plus backed-up handoff/changelog are published. Production source, settings,
consumer, Collector, services and financial authority are unchanged. Rollback
discards inert cold tools/artifacts and restores backed-up ops notes if needed.

The economic root-remedy goal is OPEN. No source replacement, short veto,
retest-only switch, fee/age threshold, stop widening or profit-lock retuning is
justified by this audit. A new claim must supply either an actual reproducible
contract violation outside the checked scope or independently distinguishing
economic evidence; repeating already negative variants is not progress.

<!-- OPS_HANDOFF_BEGIN -->
# Current trading project handoff

## 2026-10-16 — Actual63 original price/order contracts match; not alpha proof

Read successor_source_order_contract_review_20261016.md. Complete63original
events/53clocks recovered,28SL23PL12TP; independent12barcross/reclaim/3barstop/
2Rtarget exact,plusownedcash/intents/originalsubmissionwindows,0deviations.
26SLdirectbreakout/2SLreclaim;NOTposthocretest-onlyqualification. APR9/2044
terminalpartialIOCcorrectlyprotected/closed; initialauditFILLED-onlyassumption
correctedincoldv2,NOTlivebug.13tests/host/fullparsedparity. Fulloriginalhourly
contextinventoryNOTrecomputed. 44positivepointerrecords+19targetedfullspan,
1.28059GBbodyreads;all63exactpointersretained,notabsenceproof. Sourcec9/config/
V4/Collector/services/orderauthorityunchanged. EconomicrootrepairOPEN.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
# Delta after full backup 20260531_040438

## 2026-10-16 — Actual63 source/order replay; zero inspected contract deviations

Frozen63alloutcomesoriginalsourcesrecovered;44boundedpositive+19remaining,
revalidatedexactpointers/parenthash. ColdauditindependentpricekernelplusV4
intent/cash/submitidentity0errors,notfullhourlycontextorprofitabilityproof.
13testsperhost/fullparsedparity. APRpartialIOCfalsealarmcorrectedinharness,
notproduction. Tools capture_successor_joint_sources.py, audit_successor_source_order_contract.py,
tests andstageexpectedcountupdatedONLYcold. Report successor_source_order_contract_review_20261016.md.
Immutablepack/opsnotesbackup; no live source/config/Collector/service/orderwrites.
Rollbackdiscardcoldrevision/restoreopsnotes. No newroute/side/agegate;goalOPEN.
<!-- OPS_CHANGELOG_END -->
