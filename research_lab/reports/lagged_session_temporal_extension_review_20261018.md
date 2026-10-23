# Same-session temporal extension: earlier positive sign did not persist

## Decision

Keep the existing single-leg perpetual scope. Do NOT promote this source or try
to rescue it with a fitted stop, changed hour, reversed direction or ETH-only
selection. The fixed temporal extension is negative in BOTH assets before costs,
and negative after every frozen friction scenario. This is evidence against
robustness of this exact candidate, not proof all session strategies are invalid.
The existing engine's economic source/root-remedy goal remains OPEN.

## Predeclared measurement

`docs/arch/strategy_acquisition_v1/LaggedSessionTemporalExtensionV1.md` specified
the window BEFORE source outcomes were read: May1–19,2026, expiry no later than
May20 00UTC.76 scheduled slots retained;74 observed (37 per asset),2 outside
the allowed exit window. Same source policies,12hour expiry and5/10/20bp
per-side costs as the March–April screen. No search/grid or live changes.
This is another slice inside old directional TRAIN, not untouched historical
data or independent strategy selection. Locked Audit was not evaluated.

## Outcome

Mean signed price-only return per entry notional: BTC -0.131808%,
ETH -0.208776%. Mean net percentage per measured interval:

| Cost per side | BTC lower–upper | ETH lower–upper |
| --- | --- | --- |
| 5 bp | -0.234604% to -0.233182% | -0.309322% |
| 10 bp | -0.334601% to -0.333178% | -0.409229% |
| 20 bp | -0.534594% to -0.533172% | -0.609043% |

At5bp/side BTC14/37 and ETH13/37 intervals are definitely positive. Funding
ownership at exact entry/expiry clocks remains bounded; settlement price uses
trade-hour OPEN as an explicit Mark proxy. No account ROI/compounding/fill claim.
Earlier positive March–April means must not be presented without this failure.

## Adverse-path diagnostic, not a stop policy

Maximum observed adverse PUBLIC TRADE hourly range versus entry:
BTC day2.800749%, BTC night2.340724%; ETH day3.161455%, ETH night4.424438%.
All74 observed paths were measured, not only winners. These extremes are not
Mark liquidation events, tick MFE/MAE, first-hit order or executable stop prices.
They demonstrate why positive endpoint averages alone cannot qualify a protected
leveraged strategy. They are NOT used to fit an SL threshold or select leverage.

## Evidence / resource scope

Eight existing official monthly ZIPs; six checksum links reused only after
byte rehash, two May kline checksums fetched from the official CDN. No ZIP
download or trading API/Collector call. Compressed input155514bytes,
uncompressed366745bytes; all fixed clock/duplicate/OHLC/funding checks passed.
24 local/24 NAS tests; independent Decimal50 directions/cash calculation for
all74 observations; separate raw ZIP min/max recomputation for all74 paths.
All76 identities retained. Financial code/settings/activation/evaluation pins
unchanged. No service restart, strategy installation or order mutation.

Packet: `data_lake/research/lagged_session_extension_20261018_v1/`.
`manifest_v1.json` records exact file hashes and2acquisition GETs;
`extension_v1.json` retains all outcomes/path evidence;
`verification_v1.json` links immutable output and raw-file proof.
Extension SHA256: `4afdbdd61fd65f84d986473ebb455c7a431c83ed36872744b769777f97a0fb90`.

## Consequence for the original task

This is NOT the repair of the current engine's stopped trades. It eliminates an
apparently promising replacement from immediate promotion. Current execution
clock/protection repairs and the current signal's unproved economic edge remain
separate facts. Do not describe the remaining work as merely waiting for trades
or choosing a better stop for this already inspected cohort.
