# Post-clock epoch cash and evaluation scope — 2026-10-17

## Scope and conclusion

Remain in the existing single-leg perpetual architecture. No spot/dated-futures
expansion, financial threshold change, eligibility rewrite, or new exit policy.
This is evidence/accounting and UI repair, NOT an economically qualified source
replacement. Stop-loss root-remedy objective remains OPEN.

## Frozen evidence

Packet: `data_lake/research/successor_post_clock_epoch_20261017_v1/`.
`capture_v1.json` SHA256
`0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3`;
captured 18:53:37.232812 UTC. Epoch consumer start 1792235805417 ms.
All eight owners in the captured post-final-repair epoch were CLOSED; ownership,
entry cash, conserved exit quantity, reduce-only owned closing client identities,
and recorded initial stop/target were independently reconciled.

| Scope | Count | Gross USDT | Fees USDT | Net USDT |
|---|---:|---:|---:|---:|
| All eight epoch owners | 8 | 0.27712000 | 0.77565764 | -0.49853764 |
| Clean diagnostic | 7 | -2.18805000 | 0.69496043 | -2.88301043 |
| Excluded DUSK | 1 | 2.46517000 | 0.08069721 | 2.38447279 |

Funding is excluded from these identities. Four stops, two profit-lock closes,
two targets. DUSK retains its `VERIFY_CONSERVED_OWNED_EXITS` ReadTimeout incident
and remains ineligible. The incident lacks sufficient contemporaneous evidence
to claim harmlessness; a winning close does not clear it retroactively.

All four stop owners had recorded sampled peak below 0.465R. This is NOT full
tick MFE. Claim quote ages were 327–1816ms. The second CYS profit-lock winner's
exchange entry was 2095ms after quote observation; this does not demonstrate a
violation of the LOCAL final-admission lifetime contract. Actual final local POST
timestamps were not archived. Do not introduce an exchange-arrival rejection
gate based on this winner, or claim that clock repair solved economic losses.

## Whole current evaluation visibility

`canonical_scope_v1.json` SHA256
`83629f87d97f6dc5d0bbfcf7420d665d83ff16543eba529e8e0c2385cd1fc0e1`.
Its underlying canonical model SHA256 is
`9301dff711e7664d98536480c4b4513abb5edc6190d8b5bc5d1eb6013fbacec9`.
Do not confuse the enclosing capture hash with its input model hash.

620 same-current-cohort closes: gross -22.41355969, fees 53.66458922,
net -76.07814891 USDT. Clean 586: net -86.29000144. Excluded 34:
net +10.21185253. All are negative/positive cash as recorded, not relabelled.
The aggregate source-cash number is not a pure strategy expectancy estimate;
the clean sample is not the entire source's closed-position cash.

## Minimal UI changes

Preserve the clean default and all canonical eligibility/financial values.
Label it explicitly; expose source cash separately and provide a bounded
evaluation-excluded view (128-row maximum, currently 34). Fix archive metadata
to count other lineages, not excluded current rows. Existing archive remains.

Gunicorn logs independently show workers blocked in socket `sendall`, followed
by 90-second worker timeout; health requests then queue. The core frontend had
unbounded overlapping 2-second snapshot fetches. Add shared in-flight request,
an 8-second abort covering body read, and refresh overlap suppression; subsequent
polls recover after error. This limits NEW clients' queued work, not an assertion
that the underlying network or existing client backlog is repaired. Existing
pages must load the new versioned asset. No timeout/worker-count inflation.
The first post-HUP HTTP health GET timed out, although Docker's later health
probe passed. Therefore a second, backend-side read-only socket deadline is
required: eight seconds for GET/HEAD response I/O using the installed Gunicorn
`gunicorn.socket` WSGI handle. Admin POST socket behavior is unchanged. This
targets the observed blocking `sendall` boundary, not trading signal selection.

## Verification / deployment status

Local: 28 Python regressions PASS, JavaScript syntax PASS, behavioral request
sharing/deadline/abort/HTTP recovery/overlap/body-read checks PASS. Frozen
620/586/34 projection and preserved net amounts PASS.
Initial NAS stage: 26 tests and full frozen cash parity PASS. Final backend
deadline rollout: 28 tests, installed Gunicorn socket contract and full cash
parity PASS. Live 19:20:18 UTC health 0.143s, snapshot 0.437s / 3,835,080 bytes;
620/586/34 counts and net projections verified, new HTML/JS assets served.
First UI backup: `backups/successor_ui_scopes_20261017T191700Z`;
final backup: `backups/successor_ui_scopes_20261017T192017Z`; receipt in cold packet's
`installed.json`, live HTTP result in `live_http.json`. Initial timed-out probe
retained under `rollout_v1`, never overwritten. No container/App restart;
Gunicorn HUP only. A successful later probe is not continuous availability proof.
Financial code/policy and Collector remain outside this change. No positive
economic cure is established. Repeated POST/GET recovery and completed source
cash are not a substitute for a qualified single-leg entry mechanism.
