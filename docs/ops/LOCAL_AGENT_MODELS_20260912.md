# Local agent model pilot — 2026-09-12

Operator requested sequential use of new local models via OpenCode on AI host
192.168.8.61. This is not Trading deployment authority; Trading stays .197.

## Verified setup

- Windows OpenCode 1.17.15 connects to .61 Ollama /v1 through isolated
  `D:/gravity/model-agent-eval/opencode.json`.
- Only provider `local61` is enabled in that evaluation directory. No global
  OpenCode provider configuration was modified. Share is disabled; read/glob/
  grep allowed, other agent tools denied. Production files are not supplied.
- RTX 5070 Ti 16303 MiB; server OLLAMA_KEEP_ALIVE=10m. No server settings or
  models changed. Each completed test model explicitly unloaded before next.
- These runs have no paid model API calls; local hardware/electricity and
  supervising Codex usage are not literally cost-free.

## Small smoke test, not a general capability certification

All six read the same file using OpenCode's read tool and returned a Python
function fixing candle selection. Six checks: empty input, receipt cutoff,
tie break, event cutoff, symbol filtering, inclusive bounds. Every check also
verifies input immutability. Strict JSON/code syntax is required; no silent
repair of model output. Generated AST is restricted before local execution.

| Model | Seconds | Behavioral checks | Interpretation |
|---|---:|---:|---|
| nemotron3-nano-4b:agent | 13.91 | Not runnable | Double-escaped newlines; found defects but needs output repair |
| qwen3-14b:agent | 32.49 | 6/6 | Candidate for small pure-code tasks |
| gpt-oss-20b:agent | 25.00 | 6/6 | First supervised review worker |
| qwen3-coder-30b:agent-q3 | 22.79 | 5/6 | Incorrect receipt tie-break |
| qwen3-coder-30b:agent-iq4 | 25.93 | 6/6 | Secondary worker; observed CPU offload |
| devstral-small-2-24b:agent | 32.37 | 6/6 | Secondary worker pending broader tasks |

Times include OpenCode startup/model work, not standardized throughput.
Nano's scored run was warm; the earlier exploratory run is not scored. These
are single trials with different cache/loading conditions, not a speed ranking.
Q3 observed 50% CPU/50% GPU and IQ4 53% CPU/47% GPU at 8192 context; GPT-OSS
observed 100% GPU. Larger models are not necessarily preferable on this host.

## Operational use

Use one worker at a time. Explicit absolute paths and bounded prompts; start
with read-only review or proposed code, then supervisor tests before applying.
No independent deploy, exchange access, risk changes, SSH or service restart.
Do not unload another user's actively used model. Current runners are serial
within a run, not a host-wide lock; do not launch concurrent runners.

Evidence and reproducible harness live in `D:/gravity/model-agent-eval/`:
`run_eval.py`, `case.txt`, per-model JSONL, `results.json`, `score.py`,
`scores.json`. `run_review.py` requests a real, read-only CPC review from
GPT-OSS using copies of two UNDEPLOYED drafts. Findings need supervisor checks.

Provider wiring reference: https://opencode.ai/docs/providers

## Real review follow-up

GPT-OSS's first two-file review entered repeated automatic compaction at 8K
context and lost the objective. The supervisor stopped only that test process.
No finding accepted from it. Original trace preserved in cpc_review_gpt_oss.jsonl.
For bounded tasks, evaluation config now disables auto compaction, and the task
was narrowed to a single function's input validation (bounded line reads).

Second trace cpc_review_gpt_oss_bounded.jsonl completed. It identified an actual
None-input crash, verified by supervisor: draft.get raises AttributeError.
However, the model misidentified the exact statement, incorrectly generalized
to inner plan (already guarded), and proposed pytest.raises(ValueError) despite
the function's REJECTED-result convention. Accept the core counterexample only;
discard the proposed test oracle. This is useful supervised assistance, NOT
independent engineering authority. Full regression suite remains pending.
All evaluation models were explicitly unloaded at completion; ollama ps empty.

## Pending Trading work at interruption

`cpc_demo_geometry.py` is a newly written, untested local draft. It is NOT
deployed or bound to V4. `cpc_execution_contract.py` local draft hash was
extended to bind full geometry/risk contents; regression tests still pending.
Live OI freshness remains a separate unresolved issue: observed sweep 539661ms,
47 symbols older than 660000ms at one snapshot, zero fetch errors. No freshness
limit relaxed. V4 two-target assumptions must not change frozen CPC single2R.
