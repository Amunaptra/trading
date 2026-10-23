# Compression Reclaim V1 Exploratory Replay

Date: 2026-08-02

Status: `REJECTED_BEFORE_RUNTIME_BUILD`

Stamp: `NOT_PROMOTION_ELIGIBLE`

## Question

Can a 15m compression breakout followed by a bounded 5m retest/reclaim add
frequency without repeating the retired 15m impulse entry?

## Frozen Exploratory Rule

- Prior 12 closed 15m bars form a range no wider than 3.0 ATR.
- Breakout body is at least 0.60 ATR, quote-volume ratio is at least 1.25,
  close location is at least 0.70, and extension is no more than 1.50 ATR.
- Direction must agree with the last closed 1h EMA20/EMA50 trend state.
- A 5m retest/reclaim must occur within 12 bars; entry is the next 5m open
  with 0.13% adverse entry treatment.
- Risk must be 0.20%-2.50%; outcome horizon is 96 closed 5m bars.
- Same-bar ambiguity is stop-first. Round-trip cost is 0.26%.
- Same-symbol entries are thinned to fixed 24h non-overlap.
- Target variants 1.0R, 1.5R, and 2.0R are reported without choosing the
  best result after seeing outcomes.

## Result

| Window | Target | n | Gross exp. | Net exp. | PF | Median MFE / MAE |
|---|---:|---:|---:|---:|---:|---:|
| Train | 1.0R | 796 | -0.0994% | -0.3594% | 0.466 | 0.668R / -1.030R |
| Validation | 1.0R | 309 | -0.0715% | -0.3315% | 0.441 | 0.574R / -1.040R |
| Audit | 1.0R | 243 | -0.1042% | -0.3642% | 0.351 | 0.499R / -1.042R |
| Validation | 1.5R | 309 | -0.0860% | -0.3460% | 0.505 | 0.574R / -1.076R |
| Audit | 1.5R | 243 | -0.0634% | -0.3234% | 0.479 | 0.499R / -1.074R |
| Validation | 2.0R | 309 | -0.0864% | -0.3464% | 0.541 | 0.574R / -1.097R |
| Audit | 2.0R | 243 | -0.0575% | -0.3175% | 0.528 | 0.499R / -1.088R |

The gross result is negative in train, validation, and audit. The setup is
therefore not merely killed by fees; its post-entry direction is adverse.
Changing TP placement cannot repair this entry mechanism.

## OI Alternative Applicability Check

The only archived Alpha Discovery row with positive economic metrics was
`positioning_confirmation::1h`: n=200, 38 independent UTC days, net
expectancy +0.01617% per 1 USDT notional, PF 1.600. It was not a passing
hypothesis: its cluster CI lower bound was -0.001916%, mean IC was -0.01581,
and Gate A failed.

More importantly, that result used a broad point-in-time data-lake universe
and cross-sectional top-1 ranking. Applying the same feature contract to the
current dynamic Collector cohort produced 81 selected symbols, 77 symbols
with 2160-bar membership, but zero defined cross-sectional positioning scores
after OI/funding continuity and as-of requirements. Converting the rule to a
per-symbol threshold would create a different, untested strategy.

## Decision

Do not add a fourth execution engine from either candidate. Keep the current
three-engine runtime unchanged. Any future OI engine first requires a stable
PIT research universe and a fresh 15m OI/funding publication contract, then a
new replay under that exact runtime universe.

## Limitations

- Compression replay uses the current `last_good_universe` membership and is
  therefore subject to survivorship bias. This does not rescue the candidate:
  gross expectancy is negative in every split and target variant.
- The replay models fixed-R exits, not the live ATR/MFE trail. Median MFE is
  below 0.7R while median MAE is beyond -1R, so trail activation cannot repair
  the dominant pre-activation loss path.

Artifacts:

- `research_lab/scripts/evaluate_compression_reclaim_v1.py`
- `research_lab/reports/compression_reclaim_v1_exploratory_20260802.json`

Signed: OpenAI Codex
