# B1 Development Run: BLOCKED_DATA_NOT_LOCAL

Status: `BLOCKED_DATA_NOT_LOCAL`. No outcome has been computed or read.

## What happened

After sealing the B1 spec
(`docs/arch/simple_indicator_benchmark_lab/B1EmaCross21x55SpecV1.json`,
`spec_payload_sha256=8b3d374984c26a93f1b3148f7bea0f8bd8dc7f5e99e7e8d66e8e1fc835f5c5dd`),
running the Development-only report was attempted:

```
python -m research_lab.validation_harness.simple_indicator_benchmark_lab.run_development \
  --root . \
  --spec docs/arch/simple_indicator_benchmark_lab/B1EmaCross21x55SpecV1.json \
  --output tmp/b1_development_report_dryrun.json
```

`verify_spec_seal` passed (the sealed file matches both its own recorded
hash and a fresh rebuild from current `spec_b1.py` code). The run then
failed inside `historical_dataset.load_monthly_1h`:

```
RuntimeError: no monthly 1h archives for ADAUSDT
```

This worktree has no `data_lake/` directory at all — the canonical
Binance USD-M monthly archives that back this lab (and `alpha_program_v1`)
live on the project's live server, not in this local checkout. No report
file was written.

## Disposition

This is a data-availability blocker, not a specification or engine defect:
27 unit/golden tests in
`research_lab/validation_harness/simple_indicator_benchmark_lab/tests/`
exercise every rule in the frozen spec (causal crossover + next-open entry,
long/short symmetry, partial TP fractions, TP1-then-break-even, the
ADVERSE_FIRST same-bar rule, forced end-of-data close, no-overlap, TREND
regime filtering via the unmodified `MarketContextV0`, no-lookahead,
cost views, break-even cost, Development-only fail-closed access, and spec
hash verification) using synthetic fixtures, all passing.

No Development, Validation or Holdout outcome for B1 has been observed.
When the monthly archives are available under `data_lake/raw/binance_um/monthly/`
in the run environment, `run_development.py` can be re-run as-is with no
code change required.
