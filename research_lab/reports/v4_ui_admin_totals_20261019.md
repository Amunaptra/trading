# UI totals and admin session repair — 19 October 2026 local

User requested admin password rejection repair and missing closing totals.
Authority TrueNAS192.168.100.197; root /mnt/SlotEng/Project/trading.

## Confirmed and unconfirmed causes

Live server already returned 12 clean epoch closes, gross2.182270,
commission1.102082, net1.080188USDT. Missing table totals were a presentation gap:
closed-page endpoint had count but no monetary aggregate; table had no total row.
Totals now computed from all FILTERED rows BEFORE pagination within the declared
bounded window, not only the current50 rows. Exact Decimal strings, missing or
nonfinite monetary values return null rather than silently zero/gross fallback.
Funding explicitly excluded; current/excluded/archive scopes remain separate.
The archive window is capped600, excluded128, prominently labelled; this is not
an unlimited all-history monetary total. Source ledger/canonical data unchanged.

Admin auth file readable under actual UI UID1000, usernameadmin, scrypt hash and
persistent sessionsecret both present. Password lastupdated2026-05-31. No hash,
secret or password printed or changed. No current password was supplied/guessed.
Existing default Flask cookie named session could collide with other services
on the same host because cookies are not port-scoped. Changed only V4 cookie to
v4_admin_session, retaining HTTPOnly/SameSiteStrict and password validation.
Username trim tolerates surrounding spaces; password remains exact. This closes
the collision failure mode, but actual user's symptom/cookie collision or wrong
password has NOT been established as the root cause. Human confirmation pending:
401wrongcredentials vs loginredirectloop question asked asynchronously. Do not
claim actual password issue fixed solely from fixture tests.

## Files, backup, verification

Changed only UI app.py/static/app.js/templates/index.html, versioned JS URL.
Publish script tools/deploy_ui_admin_totals_20261019.py pins all three preimages,
verifies timestamped backup, atomically replaces files and HUPs ONLY UI workers.
Backup /mnt/SlotEng/Project/trading/backups/v4_ui_admin_totals_20261018T210933Z.
Receipt deployment.json pins previous and installed hashes; authunchanged.
Rollback:
`sudo -n python3 /mnt/SlotEng/Project/trading/backups/v4_ui_admin_totals_20261018T210933Z/deploy_ui_admin_totals_20261019.py --rollback /mnt/SlotEng/Project/trading/backups/v4_ui_admin_totals_20261018T210933Z`

Local pytest13PASS (new4 auth/totals + boundedtransport/evaluationepoch9), JS
syntaxPASS. Actual UI image has no pytest: direct fixture functions used instead,
4staged and4installedPASS. Initial staged tests lacked unchanged admin templates,
then /tmpcopy permissions prevented read; root-only /tmp fixture corrected.
One command incorrectly continued to deployment after failed staged fixture;
installed verification then completed4PASS. Do not describe staged verification
as having passed before publish. This was test staging, not a live password fix.

Real browser via Playwright confirmed table total text12/gross2.1823/fees1.1021/
net1.0802, live mode updates and /admin redirects to login when unauthenticated.
Screenshot output/playwright/v4-admin-totals-20261019/closed-totals.png.
Actual managerPID1264621 remained running samecmdline; no strategy, risk,
credentials, reservations, DB, order, Collector, otherapps or server restart.
User must retry actual credentials to finish admin symptom verification.
