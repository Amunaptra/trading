# Paired initial-protection versus actual closure payoff — declared comparison

Use all 100 original natural trades from the existing immutable Demo MARK
collection, not a selected set of profitable exits. Join the published initial
path V2 and original emitted protection geometry by exact candidate/symbol/side.
Verify both path source hashes against the exact Demo and geometry bytes.
Keep all five missing protection owners and all unresolved/ambiguous paths.

Use the already-declared 120-minute horizon FROM ENTRY only. Do not choose a
different horizon, profit-lock trigger, risk, target, or profitable slice after
seeing the aggregate. This asks about unchanged original protection, not a new
entry/exit strategy or a faithful simulation of removing profit lock.

For resolved original stop/target touches, compute ideal barrier payoff using
the actual fill and ORIGINAL unrounded initial risk. Compare with recorded
actual GROSS exit payoff on the same risk basis. Report original target price
reward, not an automatic 2R assumption; original stop rounding retained.
Open gaps through a touched barrier, entry/horizon partial touches, dual touches,
missing owners, no touch and censoring receive no hypothetical fill/payoff.
Never replace missing results by zero, stop, or target. Show paired resolved
sums separately from the full denominator, actual outcomes and all unknowns.

Separate actual stop, profit-lock and TP groups; explicitly retain winning paths
that profit lock protected from later stops AND paths that it cut before targets.
Partition by side and symbol. Actual fees/net remain separate; counterfactual
fee/funding/slippage/latency fills and portfolio constraints are not modeled.
Barriers are ideal MARK-touch returns, not executable exchange fills. Selection
is outcome-independent; grouping by actual outcome is attribution, not a gate.

No new market request, threshold search, service/config/financial change or
profit-lock disable. Already-inspected data is diagnostic, not holdout. The goal
remains active until a root remedy is independently demonstrated and verified.
