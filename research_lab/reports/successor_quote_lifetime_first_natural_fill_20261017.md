# First natural post-repair fill: AGTUSDT

Follow-up to successor_quote_lifetime_root_fix_20261017.md; its earlier zero-owner
observation remains correct for its timestamp. Subsequent read-only verification
found one natural owner a42421aab970801f2c687961d29c90c16c4eea2998d8c7fe67105f419ebfd4d1.
Recorded state FILLED, original quote clock retained, no persisted claim token.
Recorded exchange verification contains both NEW reduceOnly SELL legs, quantity1266:
STOP_MARKET algo1000000244123809 trigger0.0736 and TAKE_PROFIT_MARKET
algo1000000244123815 trigger0.086689. No recorded protection failure/emergency exit.

Evidence: data_lake/research/successor_claim_quote_age_20261017_v1/
first_natural_fill_protection.json. This reads the recorded exchange-verification
result, not a new signed exchange query. No new order, feed or runtime mutation.
The first natural fill/protection path is now observed; continued exchange state,
economic effectiveness and resolution of losing entries are NOT established.
