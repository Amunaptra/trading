# Source-scope review and Classic access result — 17 October 2026

## Decision: no additional funding test or source promotion

This read-only review did not discover a deployed financial defect or establish
a new positive economic source. It does not repair the existing stop losses.
No new replay, parameter search, service, admission condition or order change.

### Funding was not omitted from the old directional test

funding_extreme_mean_reversion_v1/run_validation.py imports the existing
trend_continuation_pullback_v1/cost_model.py. That model explicitly accumulates
funding cash as -position_sign * funding_rate * position_notional and adds the
signed cashflow to directional PnL minus entry/exit fees. Its mark approximation
and coverage limits are not final settlement-accounting proof, but there is no
supported missing-funding-income explanation here. Do not launch the same test
under a coupon-harvest name. A different funding-time policy is NOT thereby
falsified, specified or economically qualified.

Binance describes funding as a transfer based on position notional and rate,
with settlement timing uncertainty and a displayed estimate; settled historical
rates must not silently become entry-time known forecasts.
[Official funding explanation](https://www.binance.com/en/support/faq/detail/360033525031).

The primary high-frequency study in Victor von Wachter's thesis, chapter F,
appendix C (PDF pages216–219), studies hedged spot/perpetual exposure around
funding. It reports price adjustment offsetting part of the transfer and costs
reducing the residual. This is not evidence that removing the hedge creates a
qualified single-leg strategy, nor a result for this project's market/timeframe.
[Primary thesis](https://di.ku.dk/english/research/phd/phd-theses/2023/Car_Victor_PhD_Thesis.pdf).
No inverse/dated/spot execution was introduced; single-leg scope preserved.

### Capacity failure is not negative expectancy

Existing RangeReversionV0DevelopmentResultV1.md retains its original16 primary
episodes, positive reported base/stress means, concentration caveat and frozen
capacity failure. Reading the raw report confirms primary entry dates range
April16–December11,2025; the first displayed JSON examples are not the whole
chronological population. No December-only data fault was found from them.
No rule, retirement status,400episode criterion, holdout or dataset changed.
This review is NOT new Range validation or authority to restart that engine.

## Classic workflow: sent, but no usable answer

Used Chrome extension connected to Brave Work, not another browser or OS UI.
Old Classic tab initially failed its focus command; documented fresh-tab recovery
loaded the existing conversation. It visibly showed 'This response couldn’t load'.
A generic hypothetical question was sent in that conversation, then one clean
conversation was tried to distinguish a history-loading problem. The clean
conversation also finished with 'This response couldn’t load'. No further retry.

New conversation: https://chatgpt.com/c/6ad2b4c5-e4e4-83ed-967e-21f6cdbd920b
Original conversation: https://chatgpt.com/c/6acbdead-869c-83eb-9e23-18bf6d0546f9
Only anonymous methodological rules were transmitted, not account data, actual
PnL/counts, logs, telemetry, files or keys. No Classic opinion, approval or audit
was obtained. The response is terminal unavailable, NOT an active generation
that justifies continued waiting. Do not resend the same message automatically.
Evidence: evidence/classic_response_unavailable_20261017_detail.png (local).

## Remaining root requirement

Known implementation/semantic defects and economic source qualification remain
different requirements. Existing negative diagnostics cannot be promoted into
a profitable replacement; a hypothetical Classic opinion could not do that
either. Do not count more identical loss cohorts or this literature review as
a financial repair. Original goal remains incomplete. This local review made
no NAS/V4/Collector/runtime/config/risk/financial change and needs no live rollback.
