# Claude Review Request: DataCoverageRepairV1

Status: awaiting response from active Claude session

Session id: `d479a830-7bd6-4f9a-80cb-246e0b999f3d`

Review these files read-only:

- `DataCoverageRepairContractV1.yaml`
- `DataCoverageRepairCardV1.yaml`
- `BackfillSymbolSetV1.json`
- `DataCoverageRepairPlanV1.md`
- `PostRunReviewV1.md`

Assume Codex is wrong. Try to break the decision before implementation.

Check:

1. Demo-only source authority and production fallback prohibition.
2. REST kline and funding pagination boundaries.
3. Lookahead and point-in-time semantics.
4. Existing-row conflict tolerance and overwrite prohibition.
5. Raw response provenance and idempotent resume.
6. Overlay/merged-snapshot isolation from collector and Chronos.
7. Coverage acceptance thresholds.
8. Whether the repair changes the frozen economic hypothesis.

Output:

- Blocking findings only.
- `PASS_PRE_BUILD` or `FAIL_PRE_BUILD`.
- No file, runtime, service, config, V4, Shadow, or collector changes.

