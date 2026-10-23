# Actual exit versus same-time Demo MARK envelope

Retain all 100 original natural observations and all missing owners. Use existing
immutable Demo MARK bars and stored-owner quantity-weighted exit prices, joined
by candidate/symbol/side/outcome. Inspect the one bar encompassing actual exit
time; report interval width. Do not use later extrema or a favorable chosen bar.

Report actual exit within / adversely outside / favorably outside that MARK
OHLC envelope, along with distance normalized by original fill-to-raw-stop risk.
All outcomes, sides and symbols stay present. These are ex-post price-basis
facts, NOT synchronized contract quotes or order-book snapshots. A fill outside
the whole MARK envelope cannot be a price on that observed MARK path, but this
does not identify execution latency, Demo venue defects or an order-code bug.
No financial rule or target/stop basis is changed by this diagnostic.

No additional API request, threshold, fitted slice or policy promotion. Retain
unknowns and verify source hashes. Expected next evidence, if a gap is material:
exact TP/SL trigger workingType and exit ownership/order clocks; do not disable
profit lock or swap protection order types on this envelope result alone.
